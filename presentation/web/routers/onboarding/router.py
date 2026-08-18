"""
presentation/web/routers/onboarding/router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 11 — Customer Activation & Onboarding API.
ADDITIVE — registered at /onboarding/* prefix.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/onboarding", tags=["Phase11-Onboarding"])


class CompleteStepRequest(BaseModel):
    step: str
    metadata: dict = {}


@router.get("/{owner_id}/progress", summary="Get onboarding progress")
async def get_progress(owner_id: int):
    from infrastructure.onboarding.checklist import OnboardingEngine
    engine = OnboardingEngine()
    return engine.get_progress(owner_id)


@router.post("/{owner_id}/complete-step", summary="Mark onboarding step complete")
async def complete_step(owner_id: int, body: CompleteStepRequest):
    from infrastructure.onboarding.checklist import OnboardingEngine, OnboardingStep
    try:
        step = OnboardingStep(body.step)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown step: {body.step}")
    engine = OnboardingEngine()
    session = engine.mark_step_complete(owner_id, step, body.metadata)
    return session.to_dict()


@router.get("/{owner_id}/checklist", summary="Get full onboarding checklist")
async def get_checklist(owner_id: int):
    from infrastructure.onboarding.checklist import OnboardingEngine, STEP_METADATA
    engine = OnboardingEngine()
    session = engine.load_or_create(owner_id)
    return {
        "owner_id": owner_id,
        "completion_score": session.completion_score,
        "is_launch_ready": session.is_launch_ready,
        "next_step": session.next_incomplete_step.value if session.next_incomplete_step else None,
        "all_steps": STEP_METADATA,
    }
