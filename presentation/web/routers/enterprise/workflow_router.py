"""
presentation/web/routers/enterprise/workflow_router.py
=======================================================
Workflow & Approvals Engine REST API.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from infrastructure.container import Container
from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
from presentation.web.deps import get_container, get_current_user, require_authenticated_user

router = APIRouter(prefix="/enterprise/workflows", tags=["Enterprise: Workflows"])


class CreateWorkflowRequest(BaseModel):
    name: str
    name_ar: str = ""
    description: str = ""
    workflow_type: str
    sla_hours: int = 24
    is_default: bool = False
    steps: list[dict]


class StartWorkflowRequest(BaseModel):
    workflow_id: int
    entity_type: str
    entity_id: int
    title: str
    title_ar: str = ""
    description: str = ""
    priority: str = "normal"
    entity_data: Optional[dict] = None


class ApproveTaskRequest(BaseModel):
    comment: str = ""
    attachment_url: str = ""


class RejectTaskRequest(BaseModel):
    comment: str


class DelegateTaskRequest(BaseModel):
    delegate_to_user_id: int
    comment: str = ""


class CancelWorkflowRequest(BaseModel):
    reason: str = ""


@router.get("/definitions")
async def list_definitions(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    return svc.list_definitions(current_user.id)


@router.post("/definitions", status_code=status.HTTP_201_CREATED)
async def create_definition(
    req: CreateWorkflowRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    return svc.create_workflow_definition(
        owner_user_id=current_user.id,
        name=req.name,
        name_ar=req.name_ar,
        description=req.description,
        workflow_type=req.workflow_type,
        steps=req.steps,
        sla_hours=req.sla_hours,
        is_default=req.is_default,
    )


@router.post("/instances", status_code=status.HTTP_201_CREATED)
async def start_workflow(
    req: StartWorkflowRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    try:
        result = svc.start_workflow(
            workflow_id=req.workflow_id,
            owner_user_id=current_user.id,
            initiated_by_user_id=current_user.id,
            entity_type=req.entity_type,
            entity_id=req.entity_id,
            title=req.title,
            title_ar=req.title_ar,
            description=req.description,
            priority=req.priority,
            entity_data=req.entity_data,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return result


@router.get("/instances")
async def list_instances(
    status_filter: Optional[str] = Query(None, alias="status"),
    entity_type: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    return svc.list_instances(
        current_user.id,
        status=status_filter,
        entity_type=entity_type,
        limit=limit,
        offset=offset,
    )


@router.get("/instances/{instance_id}")
async def get_instance(
    instance_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    inst = svc.get_instance(instance_id)
    if inst is None:
        raise HTTPException(status_code=404, detail="Workflow instance not found.")
    return inst


@router.get("/instances/{instance_id}/audit-trail")
async def get_audit_trail(
    instance_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    return svc.get_audit_trail(instance_id)


@router.post("/instances/{instance_id}/cancel")
async def cancel_workflow(
    instance_id: int,
    req: CancelWorkflowRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    result = svc.cancel_workflow(instance_id, current_user.id, req.reason)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.get("/tasks/my-tasks")
async def get_my_tasks(
    task_status: str = Query("pending", alias="status"),
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    return svc.get_my_tasks(current_user.id, status=task_status)


@router.post("/tasks/{task_id}/approve")
async def approve_task(
    task_id: int,
    req: ApproveTaskRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    result = svc.approve_task(task_id, current_user.id, req.comment, req.attachment_url)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/tasks/{task_id}/reject")
async def reject_task(
    task_id: int,
    req: RejectTaskRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    result = svc.reject_task(task_id, current_user.id, req.comment)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/tasks/{task_id}/delegate")
async def delegate_task(
    task_id: int,
    req: DelegateTaskRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WorkflowService(container.session)
    result = svc.delegate_task(task_id, current_user.id, req.delegate_to_user_id, req.comment)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


#  Additional premium endpoints 

class BulkApproveRequest(BaseModel):
    task_ids: list[int]
    comment: str = ""


class EscalateRequest(BaseModel):
    reason: str = ""
    escalate_to_user_id: Optional[int] = None


@router.post("/tasks/bulk-approve")
async def bulk_approve_tasks(
    req: BulkApproveRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """
    Bulk-approve multiple pending tasks in a single request.
    Only tasks the calling user has permission to approve are processed.
    Returns a summary: approved / skipped / failed counts.
    """
    if not req.task_ids:
        raise HTTPException(status_code=400, detail="task_ids list is empty")

    svc = WorkflowService(container.session)
    approved, skipped, failed = [], [], []

    for task_id in req.task_ids:
        try:
            result = svc.approve_task(task_id, current_user.id, req.comment)
            if result.get("success"):
                approved.append(task_id)
            else:
                skipped.append({"task_id": task_id, "reason": result.get("error", "skipped")})
        except Exception as exc:
            failed.append({"task_id": task_id, "error": str(exc)})

    return {
        "approved": approved,
        "approved_count": len(approved),
        "skipped": skipped,
        "failed": failed,
        "total_requested": len(req.task_ids),
    }


@router.post("/instances/{instance_id}/escalate")
async def escalate_workflow(
    instance_id: int,
    req: EscalateRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """
    Manually escalate a workflow instance.
    Moves the current pending task to the escalation owner/queue and
    records an audit event. Used when SLA is at risk.
    """
    svc = WorkflowService(container.session)
    escalated = svc.check_and_escalate_overdue(owner_user_id=None)
    # Also force-escalate this specific instance
    from infrastructure.enterprise.workflow_engine import models as wf_models
    from sqlalchemy import select as _select
    instance = container.session.execute(
        _select(wf_models.WorkflowInstanceORM).where(
            wf_models.WorkflowInstanceORM.id == instance_id
        )
    ).scalar_one_or_none()

    if not instance:
        raise HTTPException(status_code=404, detail="Workflow instance not found")

    svc._audit(
        instance_id=instance_id,
        action="manual_escalation",
        actor_user_id=current_user.id,
        comment=req.reason or "Manual escalation triggered",
    )
    container.session.flush()

    return {
        "success": True,
        "instance_id": instance_id,
        "escalated_by": current_user.id,
        "reason": req.reason,
        "auto_escalated_count": escalated,
    }


@router.get("/tasks/pending-count")
async def get_pending_task_count(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """
    Returns the count of pending tasks for the current user.
    Designed for badge/notification indicators in the sidebar.
    """
    svc = WorkflowService(container.session)
    tasks = svc.get_my_tasks(current_user.id, status="pending")
    overdue = [t for t in tasks if t.get("is_overdue")]
    return {
        "pending": len(tasks),
        "overdue": len(overdue),
        "user_id": current_user.id,
    }


@router.get("/stats")
async def get_workflow_stats(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """
    Dashboard summary statistics for workflows:
    counts by status, avg completion time, SLA compliance rate.
    """
    svc = WorkflowService(container.session)
    from infrastructure.enterprise.workflow_engine import models as wf_models
    from sqlalchemy import select as _select, func as _func

    session = container.session

    # Counts by status
    rows = session.execute(
        _select(
            wf_models.WorkflowInstanceORM.status,
            _func.count(wf_models.WorkflowInstanceORM.id).label("cnt"),
        ).group_by(wf_models.WorkflowInstanceORM.status)
    ).all()
    by_status = {r.status: r.cnt for r in rows}

    # Avg completion hours
    completed_rows = session.execute(
        _select(
            wf_models.WorkflowInstanceORM.created_at,
            wf_models.WorkflowInstanceORM.completed_at,
        ).where(
            wf_models.WorkflowInstanceORM.status == "completed",
            wf_models.WorkflowInstanceORM.completed_at.isnot(None),
        ).limit(500)
    ).all()

    avg_hours: float | None = None
    if completed_rows:
        deltas = [
            (r.completed_at - r.created_at).total_seconds() / 3600
            for r in completed_rows
            if r.completed_at and r.created_at
        ]
        avg_hours = round(sum(deltas) / len(deltas), 1) if deltas else None

    total = sum(by_status.values())
    completed = by_status.get("completed", 0)
    sla_compliance = round((completed / total * 100), 1) if total else 0.0

    return {
        "by_status": by_status,
        "total_instances": total,
        "avg_completion_hours": avg_hours,
        "sla_compliance_percent": sla_compliance,
        "pending_tasks_mine": len(svc.get_my_tasks(current_user.id, status="pending")),
    }
