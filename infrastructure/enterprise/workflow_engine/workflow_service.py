"""
infrastructure/enterprise/workflow_engine/workflow_service.py
==============================================================
Workflow & Approvals Engine — configurable multi-step approval workflows.
Additive — integrates with existing contracts, expenses, maintenance.
"""
from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def _generate_ref() -> str:
    """Generate a unique workflow reference number."""
    now = datetime.now(UTC)
    return f"WF-{now.strftime('%Y%m')}-{secrets.token_hex(3).upper()}"


class WorkflowService:
    """
    Manages the full lifecycle of workflow instances:
    creation, task assignment, approvals, rejections, escalations.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Workflow Definition management
    # ------------------------------------------------------------------

    def create_workflow_definition(
        self,
        owner_user_id: int,
        name: str,
        workflow_type: str,
        steps: list[dict],
        *,
        name_ar: str = "",
        description: str = "",
        sla_hours: int = 24,
        is_default: bool = False,
        company_id: Optional[int] = None,
    ) -> dict:
        """
        Create a workflow definition with ordered steps.

        steps format:
          [{"name": "Manager Approval", "approver_role": "owner",
            "sla_hours": 24, "require_comment": False, ...}, ...]
        """
        from infrastructure.database.models.enterprise_models import (
            WorkflowDefinitionORM, WorkflowStepORM,
        )

        wf = WorkflowDefinitionORM(
            owner_user_id=owner_user_id,
            company_id=company_id,
            name=name,
            name_ar=name_ar,
            description=description,
            workflow_type=workflow_type,
            sla_hours=sla_hours,
            is_default=is_default,
        )
        self._session.add(wf)
        self._session.flush()

        for order, step_data in enumerate(steps, start=1):
            step = WorkflowStepORM(
                workflow_id=wf.id,
                step_order=order,
                step_name=step_data.get("name", f"Step {order}"),
                step_name_ar=step_data.get("name_ar", ""),
                step_type=step_data.get("step_type", "approval"),
                approver_type=step_data.get("approver_type", "role"),
                approver_role=step_data.get("approver_role", ""),
                approver_user_id=step_data.get("approver_user_id"),
                sla_hours=step_data.get("sla_hours", 24),
                escalate_after_hours=step_data.get("escalate_after_hours"),
                escalate_to_role=step_data.get("escalate_to_role", ""),
                require_comment=step_data.get("require_comment", False),
                require_attachment=step_data.get("require_attachment", False),
                allow_delegation=step_data.get("allow_delegation", True),
                parallel_group=step_data.get("parallel_group", ""),
                is_optional=step_data.get("is_optional", False),
            )
            self._session.add(step)

        self._session.flush()
        logger.info("Created workflow definition id=%s type=%s", wf.id, workflow_type)
        return {"id": wf.id, "reference": wf.name, "steps_count": len(steps)}

    def get_definition(self, workflow_id: int):
        from infrastructure.database.models.enterprise_models import WorkflowDefinitionORM
        return self._session.query(WorkflowDefinitionORM).filter_by(id=workflow_id).first()

    def get_default_workflow(self, owner_user_id: int, workflow_type: str):
        from infrastructure.database.models.enterprise_models import WorkflowDefinitionORM
        return (
            self._session.query(WorkflowDefinitionORM)
            .filter_by(owner_user_id=owner_user_id, workflow_type=workflow_type, is_default=True, is_active=True)
            .first()
        )

    def list_definitions(self, owner_user_id: int) -> list[dict]:
        from infrastructure.database.models.enterprise_models import WorkflowDefinitionORM
        defs = (
            self._session.query(WorkflowDefinitionORM)
            .filter_by(owner_user_id=owner_user_id, is_active=True)
            .order_by(WorkflowDefinitionORM.workflow_type, WorkflowDefinitionORM.name)
            .all()
        )
        return [
            {
                "id": d.id,
                "name": d.name,
                "name_ar": d.name_ar,
                "workflow_type": d.workflow_type,
                "steps_count": len(d.steps),
                "sla_hours": d.sla_hours,
                "is_default": d.is_default,
            }
            for d in defs
        ]

    # ------------------------------------------------------------------
    # Workflow Instance lifecycle
    # ------------------------------------------------------------------

    def start_workflow(
        self,
        *,
        workflow_id: int,
        owner_user_id: int,
        initiated_by_user_id: int,
        entity_type: str,
        entity_id: int,
        title: str,
        title_ar: str = "",
        description: str = "",
        priority: str = "normal",
        entity_data: Optional[dict] = None,
    ) -> dict:
        """
        Start a new workflow instance and create the first task.
        Returns {"instance_id": int, "reference_number": str, "task_id": int}
        """
        import json
        from infrastructure.database.models.enterprise_models import (
            WorkflowDefinitionORM, WorkflowInstanceORM, WorkflowTaskORM, WorkflowAuditTrailORM,
        )

        wf_def = self.get_definition(workflow_id)
        if wf_def is None or not wf_def.is_active:
            raise ValueError(f"Workflow definition {workflow_id} not found or inactive.")

        if not wf_def.steps:
            raise ValueError("Workflow has no steps configured.")

        ref = _generate_ref()
        sla_deadline = (
            datetime.now(UTC).replace(tzinfo=None)
            + timedelta(hours=wf_def.sla_hours)
        )

        instance = WorkflowInstanceORM(
            workflow_id=workflow_id,
            owner_user_id=owner_user_id,
            initiated_by_user_id=initiated_by_user_id,
            reference_number=ref,
            entity_type=entity_type,
            entity_id=entity_id,
            entity_data_json=json.dumps(entity_data or {}),
            title=title,
            title_ar=title_ar,
            description=description,
            priority=priority,
            status="in_progress",
            sla_deadline=sla_deadline,
        )
        self._session.add(instance)
        self._session.flush()

        # Create first task
        first_step = wf_def.steps[0]
        task = self._create_task(instance, first_step)

        # Update instance current step
        instance.current_step_id = first_step.id
        instance.current_step_order = first_step.step_order

        # Audit
        self._audit(
            instance_id=instance.id,
            actor_user_id=initiated_by_user_id,
            action="created",
            new_status="in_progress",
            comment=f"Workflow started: {title}",
        )

        self._session.flush()
        logger.info("Started workflow instance id=%s ref=%s", instance.id, ref)

        return {
            "instance_id": instance.id,
            "reference_number": ref,
            "task_id": task.id,
            "sla_deadline": sla_deadline.isoformat(),
        }

    def approve_task(
        self,
        task_id: int,
        approver_user_id: int,
        comment: str = "",
        attachment_url: str = "",
    ) -> dict:
        """
        Approve a workflow task. Advances to the next step or completes the workflow.
        """
        from infrastructure.database.models.enterprise_models import (
            WorkflowTaskORM, WorkflowInstanceORM, WorkflowAuditTrailORM,
        )

        task = self._session.query(WorkflowTaskORM).filter_by(id=task_id).first()
        if task is None:
            return {"success": False, "error": "Task not found."}

        if task.status not in ("pending", "in_progress"):
            return {"success": False, "error": f"Task is already {task.status}."}

        instance = self._session.query(WorkflowInstanceORM).filter_by(id=task.instance_id).first()
        step = task.step
        wf_def = instance.workflow

        # Validate approver
        if not self._can_act_on_task(task, approver_user_id):
            return {"success": False, "error": "You are not authorized to approve this task."}

        # Complete task
        task.status = "approved"
        task.decision = "approved"
        task.comment = comment
        task.attachment_url = attachment_url
        task.decided_at = datetime.now(UTC).replace(tzinfo=None)

        self._audit(
            instance_id=instance.id,
            actor_user_id=approver_user_id,
            action="step_approved",
            step_name=step.step_name,
            old_status="in_progress",
            new_status="approved",
            comment=comment,
        )

        # Advance to next step
        result = self._advance_workflow(instance, wf_def, current_step_order=step.step_order)
        self._session.flush()

        return {
            "success": True,
            "workflow_completed": result["completed"],
            "next_task_id": result.get("next_task_id"),
            "instance_status": instance.status,
        }

    def reject_task(
        self,
        task_id: int,
        rejector_user_id: int,
        comment: str = "",
    ) -> dict:
        """Reject a workflow task and terminate the workflow."""
        from infrastructure.database.models.enterprise_models import (
            WorkflowTaskORM, WorkflowInstanceORM,
        )

        task = self._session.query(WorkflowTaskORM).filter_by(id=task_id).first()
        if task is None:
            return {"success": False, "error": "Task not found."}

        if task.status not in ("pending", "in_progress"):
            return {"success": False, "error": f"Task is already {task.status}."}

        instance = self._session.query(WorkflowInstanceORM).filter_by(id=task.instance_id).first()

        if not self._can_act_on_task(task, rejector_user_id):
            return {"success": False, "error": "You are not authorized to reject this task."}

        task.status = "rejected"
        task.decision = "rejected"
        task.comment = comment
        task.decided_at = datetime.now(UTC).replace(tzinfo=None)

        instance.status = "rejected"
        instance.completed_at = datetime.now(UTC).replace(tzinfo=None)
        instance.outcome_notes = comment

        self._audit(
            instance_id=instance.id,
            actor_user_id=rejector_user_id,
            action="step_rejected",
            step_name=task.step.step_name,
            old_status="in_progress",
            new_status="rejected",
            comment=comment,
        )

        self._session.flush()
        return {"success": True, "instance_status": "rejected"}

    def delegate_task(
        self,
        task_id: int,
        delegator_user_id: int,
        delegate_to_user_id: int,
        comment: str = "",
    ) -> dict:
        """Delegate a task to another user."""
        from infrastructure.database.models.enterprise_models import WorkflowTaskORM

        task = self._session.query(WorkflowTaskORM).filter_by(id=task_id).first()
        if task is None:
            return {"success": False, "error": "Task not found."}

        if not task.step.allow_delegation:
            return {"success": False, "error": "Delegation is not allowed for this step."}

        task.delegated_to_user_id = delegate_to_user_id
        task.assigned_to_user_id = delegate_to_user_id
        task.status = "delegated"
        task.comment = comment
        task.decided_at = datetime.now(UTC).replace(tzinfo=None)

        self._audit(
            instance_id=task.instance_id,
            actor_user_id=delegator_user_id,
            action="step_delegated",
            step_name=task.step.step_name,
            comment=f"Delegated to user {delegate_to_user_id}. {comment}",
        )

        # Re-open the task for the new assignee
        new_task = WorkflowTaskORM(
            instance_id=task.instance_id,
            step_id=task.step_id,
            assigned_to_user_id=delegate_to_user_id,
            status="pending",
            due_date=task.due_date,
            sla_deadline=task.sla_deadline,
        )
        self._session.add(new_task)
        self._session.flush()
        return {"success": True, "new_task_id": new_task.id}

    def cancel_workflow(
        self,
        instance_id: int,
        user_id: int,
        reason: str = "",
    ) -> dict:
        from infrastructure.database.models.enterprise_models import WorkflowInstanceORM
        instance = self._session.query(WorkflowInstanceORM).filter_by(id=instance_id).first()
        if instance is None:
            return {"success": False, "error": "Workflow instance not found."}

        instance.status = "cancelled"
        instance.completed_at = datetime.now(UTC).replace(tzinfo=None)
        instance.outcome_notes = reason

        self._audit(
            instance_id=instance_id,
            actor_user_id=user_id,
            action="cancelled",
            old_status="in_progress",
            new_status="cancelled",
            comment=reason,
        )
        self._session.flush()
        return {"success": True}

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def get_my_tasks(self, user_id: int, status: str = "pending") -> list[dict]:
        """Get workflow tasks assigned to a user."""
        from infrastructure.database.models.enterprise_models import (
            WorkflowTaskORM, WorkflowInstanceORM,
        )
        tasks = (
            self._session.query(WorkflowTaskORM)
            .join(WorkflowInstanceORM, WorkflowTaskORM.instance_id == WorkflowInstanceORM.id)
            .filter(
                WorkflowTaskORM.assigned_to_user_id == user_id,
                WorkflowTaskORM.status == status,
            )
            .order_by(WorkflowTaskORM.due_date.asc().nullslast())
            .all()
        )
        return [self._serialize_task(t) for t in tasks]

    def get_instance(self, instance_id: int) -> Optional[dict]:
        from infrastructure.database.models.enterprise_models import WorkflowInstanceORM
        inst = self._session.query(WorkflowInstanceORM).filter_by(id=instance_id).first()
        if inst is None:
            return None
        return self._serialize_instance(inst)

    def list_instances(
        self,
        owner_user_id: int,
        status: Optional[str] = None,
        entity_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        from infrastructure.database.models.enterprise_models import WorkflowInstanceORM
        q = self._session.query(WorkflowInstanceORM).filter_by(owner_user_id=owner_user_id)
        if status:
            q = q.filter_by(status=status)
        if entity_type:
            q = q.filter_by(entity_type=entity_type)
        total = q.count()
        instances = (
            q.order_by(WorkflowInstanceORM.created_at.desc())
            .limit(limit).offset(offset).all()
        )
        return {
            "total": total,
            "instances": [self._serialize_instance(i) for i in instances],
        }

    def get_audit_trail(self, instance_id: int) -> list[dict]:
        from infrastructure.database.models.enterprise_models import WorkflowAuditTrailORM
        entries = (
            self._session.query(WorkflowAuditTrailORM)
            .filter_by(instance_id=instance_id)
            .order_by(WorkflowAuditTrailORM.created_at.asc())
            .all()
        )
        return [
            {
                "id": e.id,
                "actor_username": e.actor_username,
                "action": e.action,
                "step_name": e.step_name,
                "old_status": e.old_status,
                "new_status": e.new_status,
                "comment": e.comment,
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ]

    # ------------------------------------------------------------------
    # SLA / Escalation
    # ------------------------------------------------------------------

    def check_and_escalate_overdue(self, owner_user_id: Optional[int] = None) -> int:
        """
        Check all open instances for SLA breach and escalate overdue tasks.
        Returns number of escalations created.
        """
        from infrastructure.database.models.enterprise_models import (
            WorkflowInstanceORM, WorkflowTaskORM, WorkflowEscalationORM,
        )
        now = datetime.now(UTC).replace(tzinfo=None)
        q = self._session.query(WorkflowInstanceORM).filter(
            WorkflowInstanceORM.status.in_(["pending", "in_progress"]),
            WorkflowInstanceORM.sla_deadline < now,
            WorkflowInstanceORM.escalated.is_(False),
        )
        if owner_user_id:
            q = q.filter_by(owner_user_id=owner_user_id)

        count = 0
        for instance in q.all():
            instance.escalated = True
            instance.escalated_at = now
            # Find pending task
            pending_task = (
                self._session.query(WorkflowTaskORM)
                .filter_by(instance_id=instance.id, status="pending")
                .first()
            )
            if pending_task:
                escalation = WorkflowEscalationORM(
                    instance_id=instance.id,
                    task_id=pending_task.id,
                    reason="sla_breach",
                    notes=f"SLA deadline {instance.sla_deadline.isoformat()} breached.",
                )
                self._session.add(escalation)
                pending_task.escalated_at = now
                self._audit(
                    instance_id=instance.id,
                    actor_user_id=None,
                    action="escalated",
                    comment="SLA deadline breached — auto escalated.",
                )
                count += 1

        self._session.flush()
        return count

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _create_task(self, instance, step) -> object:
        from infrastructure.database.models.enterprise_models import WorkflowTaskORM
        sla = (
            datetime.now(UTC).replace(tzinfo=None)
            + timedelta(hours=step.sla_hours)
        )
        task = WorkflowTaskORM(
            instance_id=instance.id,
            step_id=step.id,
            assigned_to_user_id=step.approver_user_id,
            assigned_to_role=step.approver_role,
            status="pending",
            due_date=sla,
            sla_deadline=sla,
        )
        self._session.add(task)
        self._session.flush()
        return task

    def _advance_workflow(self, instance, wf_def, current_step_order: int) -> dict:
        """Move to the next step or complete the workflow."""
        next_step = next(
            (s for s in wf_def.steps if s.step_order == current_step_order + 1),
            None,
        )
        if next_step is None:
            # All steps complete
            instance.status = "approved"
            instance.completed_at = datetime.now(UTC).replace(tzinfo=None)
            self._audit(
                instance_id=instance.id,
                actor_user_id=None,
                action="completed",
                new_status="approved",
                comment="All steps approved. Workflow completed.",
            )
            return {"completed": True}

        task = self._create_task(instance, next_step)
        instance.current_step_id = next_step.id
        instance.current_step_order = next_step.step_order
        return {"completed": False, "next_task_id": task.id}

    def _can_act_on_task(self, task, user_id: int) -> bool:
        """Check if user is authorized to act on a task."""
        if task.assigned_to_user_id == user_id:
            return True
        # Role-based: check user role against step role requirement
        # For now, allow if no specific user assigned
        if task.assigned_to_user_id is None:
            return True
        return False

    def _audit(
        self,
        *,
        instance_id: int,
        actor_user_id: Optional[int],
        action: str,
        step_name: str = "",
        old_status: str = "",
        new_status: str = "",
        comment: str = "",
        ip_address: str = "",
    ) -> None:
        from infrastructure.database.models.enterprise_models import WorkflowAuditTrailORM
        entry = WorkflowAuditTrailORM(
            instance_id=instance_id,
            actor_user_id=actor_user_id,
            actor_username="system" if actor_user_id is None else f"user_{actor_user_id}",
            action=action,
            step_name=step_name,
            old_status=old_status,
            new_status=new_status,
            comment=comment,
            ip_address=ip_address,
        )
        self._session.add(entry)

    def _serialize_task(self, task) -> dict:
        return {
            "id": task.id,
            "instance_id": task.instance_id,
            "step_name": task.step.step_name if task.step else "",
            "step_name_ar": task.step.step_name_ar if task.step else "",
            "assigned_to_user_id": task.assigned_to_user_id,
            "assigned_to_role": task.assigned_to_role,
            "status": task.status,
            "decision": task.decision,
            "comment": task.comment,
            "due_date": task.due_date.isoformat() if task.due_date else None,
            "sla_deadline": task.sla_deadline.isoformat() if task.sla_deadline else None,
            "require_comment": task.step.require_comment if task.step else False,
            "require_attachment": task.step.require_attachment if task.step else False,
            "allow_delegation": task.step.allow_delegation if task.step else True,
            "created_at": task.created_at.isoformat(),
        }

    def _serialize_instance(self, inst) -> dict:
        return {
            "id": inst.id,
            "reference_number": inst.reference_number,
            "workflow_name": inst.workflow.name if inst.workflow else "",
            "workflow_type": inst.workflow.workflow_type if inst.workflow else "",
            "entity_type": inst.entity_type,
            "entity_id": inst.entity_id,
            "title": inst.title,
            "title_ar": inst.title_ar,
            "status": inst.status,
            "priority": inst.priority,
            "current_step_order": inst.current_step_order,
            "is_overdue": inst.is_overdue,
            "escalated": inst.escalated,
            "sla_deadline": inst.sla_deadline.isoformat() if inst.sla_deadline else None,
            "due_date": inst.due_date.isoformat() if inst.due_date else None,
            "created_at": inst.created_at.isoformat(),
            "completed_at": inst.completed_at.isoformat() if inst.completed_at else None,
            "outcome_notes": inst.outcome_notes,
        }
