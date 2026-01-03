"""API endpoints for RunState and Event log access."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from datetime import datetime

from app.database import get_db
from app.storage.models import Run, RunState, Event, Tripwire, Decision
from app.orchestrator.state_manager import RunStateManager
from app.orchestrator.mode_brief import ModeBriefGenerator
from app.orchestrator.voi_router import VOIRouter
from app.modes.registry import ModeRegistry

router = APIRouter()


class UpdateProblemRequest(BaseModel):
    """Request to update problem statement."""
    statement: str
    clarity_score: Optional[float] = None


class AddConstraintRequest(BaseModel):
    """Request to add a constraint."""
    statement: str
    confidence: float = 1.0


class AddQuestionRequest(BaseModel):
    """Request to add an open question."""
    question: str
    voi_score: float = 0.5
    kind: str = "unknown"
    blocking_decisions: Optional[list[str]] = None


class CreateTripwireRequest(BaseModel):
    """Request to create a tripwire."""
    decision_id: str
    condition_type: str
    condition_description: str
    threshold: dict
    monitored_insight_ids: Optional[list[str]] = None


@router.get("/{run_id}")
def get_run_state(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get the current state of a run.
    
    Returns the full RunState including:
    - Problem clarity and statement
    - Binding constraints
    - VOI-ranked open questions
    - Decision queue
    - Key findings
    - Unknown unknowns
    - Artifact staleness
    - Termination status
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    return {
        "run_id": run_id,
        "state_id": state.state_id,
        "version": state.version,
        
        # Problem understanding
        "problem": {
            "statement": state.current_problem_statement,
            "clarity_score": state.problem_clarity_score,
        },
        
        # Constraints
        "binding_constraints": state.binding_constraints,
        "binding_constraints_count": len(state.binding_constraints),
        
        # Questions
        "open_questions": state.open_questions,
        "open_questions_count": len(state.open_questions),
        
        # Decisions
        "decision_queue": state.decision_queue,
        "decision_queue_count": len(state.decision_queue),
        
        # Findings
        "key_findings": state.key_findings,
        "key_findings_count": len(state.key_findings),
        
        # Unknowns
        "unknown_unknowns": state.unknown_unknowns,
        "unaddressed_unknowns_count": len([u for u in state.unknown_unknowns if not u.get("addressed")]),
        
        # Artifacts
        "artifact_staleness": state.artifact_staleness,
        "stale_count": len([a for a, v in state.artifact_staleness.items() if v.get("stale")]),
        
        # Deliverables
        "deliverables_status": state.deliverables_status,
        
        # Termination
        "termination_ready": state.termination_ready,
        "termination_reason": state.termination_reason,
        
        # Uncertainty
        "uncertainty_log": state.uncertainty_log[-5:],  # Last 5 entries
        
        # Timestamps
        "created_at": state.created_at.isoformat(),
        "updated_at": state.updated_at.isoformat(),
    }


@router.get("/{run_id}/summary")
def get_state_summary(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Get a compact summary of run state."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    return manager.get_state_summary(state)


@router.patch("/{run_id}/problem")
def update_problem_statement(
    run_id: str,
    request: UpdateProblemRequest,
    db: Session = Depends(get_db),
):
    """Update the problem statement and clarity score."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    clarity = request.clarity_score
    if clarity is None:
        # Auto-estimate clarity
        clarity = manager._estimate_clarity(request.statement)
    
    manager.update_problem_statement(state, request.statement, clarity)
    
    return {
        "updated": True,
        "problem_statement": state.current_problem_statement[:200],
        "clarity_score": state.problem_clarity_score,
    }


@router.post("/{run_id}/constraints")
def add_constraint(
    run_id: str,
    request: AddConstraintRequest,
    db: Session = Depends(get_db),
):
    """Add a binding constraint."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    import uuid
    insight_id = f"I-{uuid.uuid4().hex[:12]}"
    
    manager.add_binding_constraint(
        state,
        request.statement,
        insight_id,
        request.confidence,
    )
    
    return {
        "added": True,
        "constraint": request.statement,
        "total_constraints": len(state.binding_constraints),
    }


@router.post("/{run_id}/questions")
def add_question(
    run_id: str,
    request: AddQuestionRequest,
    db: Session = Depends(get_db),
):
    """Add an open question."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    manager.add_open_question(
        state,
        request.question,
        request.voi_score,
        request.blocking_decisions,
        None,
        request.kind,
    )
    
    return {
        "added": True,
        "question": request.question,
        "voi_score": request.voi_score,
        "position": next(
            (i for i, q in enumerate(state.open_questions) if q["question"] == request.question),
            len(state.open_questions),
        ),
    }


@router.post("/{run_id}/questions/{question_index}/resolve")
def resolve_question(
    run_id: str,
    question_index: int,
    resolution: str,
    db: Session = Depends(get_db),
):
    """Resolve an open question."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    if question_index >= len(state.open_questions):
        raise HTTPException(status_code=404, detail="Question not found")
    
    question = state.open_questions[question_index]["question"]
    manager.resolve_question(state, question, resolution)
    
    return {
        "resolved": True,
        "question": question,
        "remaining_questions": len(state.open_questions),
    }


@router.get("/{run_id}/termination-check")
def check_termination(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Check if the run is ready to terminate."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    ready, reason = manager.check_termination(state, run)
    
    return {
        "run_id": run_id,
        "termination_ready": ready,
        "reason": reason,
        "state_summary": manager.get_state_summary(state),
    }


# ========== Event Log Endpoints ==========

@router.get("/{run_id}/events")
def get_events(
    run_id: str,
    event_type: Optional[str] = None,
    actor_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """
    Get the event log for a run.
    
    Full audit trail of all actions.
    """
    query = db.query(Event).filter(Event.run_id == run_id)
    
    if event_type:
        query = query.filter(Event.event_type == event_type)
    if actor_type:
        query = query.filter(Event.actor_type == actor_type)
    
    total = query.count()
    events = query.order_by(Event.timestamp.desc()).offset(offset).limit(limit).all()
    
    return {
        "run_id": run_id,
        "total": total,
        "offset": offset,
        "limit": limit,
        "events": [
            {
                "event_id": e.event_id,
                "timestamp": e.timestamp.isoformat(),
                "event_type": e.event_type,
                "actor_type": e.actor_type,
                "actor_id": e.actor_id,
                "payload": e.payload,
                "step_id": e.step_id,
                "insight_id": e.insight_id,
                "decision_id": e.decision_id,
            }
            for e in events
        ],
    }


@router.get("/{run_id}/events/timeline")
def get_event_timeline(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get a timeline view of key events.
    
    Grouped by step/phase for visualization.
    """
    events = db.query(Event).filter(
        Event.run_id == run_id
    ).order_by(Event.timestamp).all()
    
    # Group by step
    by_step = {}
    standalone = []
    
    for event in events:
        if event.step_id:
            if event.step_id not in by_step:
                by_step[event.step_id] = []
            by_step[event.step_id].append({
                "event_id": event.event_id,
                "timestamp": event.timestamp.isoformat(),
                "event_type": event.event_type,
                "actor_id": event.actor_id,
                "payload": event.payload,
            })
        else:
            standalone.append({
                "event_id": event.event_id,
                "timestamp": event.timestamp.isoformat(),
                "event_type": event.event_type,
                "actor_id": event.actor_id,
                "payload": event.payload,
            })
    
    return {
        "run_id": run_id,
        "total_events": len(events),
        "by_step": by_step,
        "standalone_events": standalone,
    }


@router.get("/{run_id}/events/types")
def get_event_types(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Get count of events by type."""
    events = db.query(Event).filter(Event.run_id == run_id).all()
    
    counts = {}
    for event in events:
        counts[event.event_type] = counts.get(event.event_type, 0) + 1
    
    return {
        "run_id": run_id,
        "total": len(events),
        "by_type": counts,
    }


# ========== Tripwire Endpoints ==========

@router.get("/{run_id}/tripwires")
def list_tripwires(
    run_id: str,
    decision_id: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """List all tripwires for a run."""
    query = db.query(Tripwire).filter(Tripwire.run_id == run_id)
    
    if decision_id:
        query = query.filter(Tripwire.decision_id == decision_id)
    if status:
        query = query.filter(Tripwire.status == status)
    
    tripwires = query.all()
    
    return {
        "run_id": run_id,
        "count": len(tripwires),
        "tripwires": [
            {
                "tripwire_id": t.tripwire_id,
                "decision_id": t.decision_id,
                "condition_type": t.condition_type,
                "condition_description": t.condition_description,
                "threshold": t.threshold,
                "monitored_insight_ids": t.monitored_insight_ids,
                "status": t.status,
                "triggered_at": t.triggered_at.isoformat() if t.triggered_at else None,
                "triggered_reason": t.triggered_reason,
            }
            for t in tripwires
        ],
    }


@router.post("/{run_id}/tripwires")
def create_tripwire(
    run_id: str,
    request: CreateTripwireRequest,
    db: Session = Depends(get_db),
):
    """Create a tripwire for a decision."""
    import uuid
    
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    decision = db.query(Decision).filter(Decision.decision_id == request.decision_id).first()
    if not decision:
        raise HTTPException(status_code=404, detail=f"Decision {request.decision_id} not found")
    
    tripwire = Tripwire(
        tripwire_id=f"TW-{uuid.uuid4().hex[:12]}",
        decision_id=request.decision_id,
        run_id=run_id,
        condition_type=request.condition_type,
        condition_description=request.condition_description,
        threshold=request.threshold,
        monitored_insight_ids=request.monitored_insight_ids or [],
        status="active",
    )
    
    db.add(tripwire)
    db.commit()
    
    # Log event
    manager = RunStateManager(db)
    manager.log_event(
        run_id=run_id,
        event_type="tripwire_created",
        actor_type="user",
        actor_id="user",
        payload={
            "tripwire_id": tripwire.tripwire_id,
            "decision_id": request.decision_id,
            "condition": request.condition_description,
        },
        decision_id=request.decision_id,
    )
    
    return {
        "tripwire_id": tripwire.tripwire_id,
        "created": True,
    }


@router.post("/tripwires/{tripwire_id}/trigger")
def trigger_tripwire(
    tripwire_id: str,
    reason: str,
    db: Session = Depends(get_db),
):
    """Manually trigger a tripwire."""
    tripwire = db.query(Tripwire).filter(Tripwire.tripwire_id == tripwire_id).first()
    if not tripwire:
        raise HTTPException(status_code=404, detail=f"Tripwire {tripwire_id} not found")
    
    tripwire.status = "triggered"
    tripwire.triggered_at = datetime.utcnow()
    tripwire.triggered_reason = reason
    
    db.commit()
    
    # Log event
    manager = RunStateManager(db)
    manager.log_event(
        run_id=tripwire.run_id,
        event_type="tripwire_triggered",
        actor_type="user",
        actor_id="user",
        payload={
            "tripwire_id": tripwire_id,
            "reason": reason,
        },
        decision_id=tripwire.decision_id,
    )
    
    return {
        "tripwire_id": tripwire_id,
        "status": "triggered",
        "triggered_at": tripwire.triggered_at.isoformat(),
    }


@router.delete("/tripwires/{tripwire_id}")
def dismiss_tripwire(
    tripwire_id: str,
    db: Session = Depends(get_db),
):
    """Dismiss a tripwire."""
    tripwire = db.query(Tripwire).filter(Tripwire.tripwire_id == tripwire_id).first()
    if not tripwire:
        raise HTTPException(status_code=404, detail=f"Tripwire {tripwire_id} not found")
    
    tripwire.status = "dismissed"
    db.commit()
    
    return {"dismissed": True}


# ========== Context Pack Builder ==========

class ContextPackRequest(BaseModel):
    """Request to generate a context pack."""
    mode_name: str
    tightness: str = "normal"  # short, normal, exhaustive


@router.post("/{run_id}/context-pack")
def generate_context_pack(
    run_id: str,
    request: ContextPackRequest,
    db: Session = Depends(get_db),
):
    """
    Generate a context pack (Mode Brief) for a specific mode.
    
    This is the "orchestrator's superpower" - compiles:
    - Binding constraints
    - Key findings
    - Open questions
    - Relevant evidence snippets
    
    Into a minimal, focused context for the mode.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    mode = ModeRegistry.get_mode(request.mode_name)
    if not mode:
        raise HTTPException(status_code=404, detail=f"Mode {request.mode_name} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    generator = ModeBriefGenerator(db)
    
    try:
        brief = generator.generate(run, state, request.mode_name, request.tightness)
        formatted = generator.format_as_prompt(brief)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate context pack: {str(e)}")
    
    return {
        "run_id": run_id,
        "mode_name": request.mode_name,
        "tightness": request.tightness,
        "token_budget": brief.token_budget,
        "brief": {
            "mission": brief.mission[:500],
            "task": brief.task,
            "binding_constraints": brief.binding_constraints,
            "relevant_findings": brief.relevant_findings,
            "open_questions": brief.open_questions,
            "forbidden_moves": brief.forbidden_moves,
            "output_requirements": brief.output_requirements,
        },
        "formatted_prompt": formatted,
        "estimated_tokens": len(formatted) // 4,  # Rough estimate
    }


@router.get("/{run_id}/context-pack/preview")
def preview_context_pack(
    run_id: str,
    mode_name: str,
    tightness: str = "normal",
    db: Session = Depends(get_db),
):
    """
    Preview a context pack without generating the full prompt.
    
    Useful for UI to show what will be sent to the mode.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    mode = ModeRegistry.get_mode(mode_name)
    if not mode:
        raise HTTPException(status_code=404, detail=f"Mode {mode_name} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    generator = ModeBriefGenerator(db)
    
    try:
        brief = generator.generate(run, state, mode_name, tightness)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to preview context pack: {str(e)}")
    
    return {
        "run_id": run_id,
        "mode_name": mode_name,
        "tightness": tightness,
        "constraints_count": len(brief.binding_constraints),
        "findings_count": len(brief.relevant_findings),
        "questions_count": len(brief.open_questions),
        "forbidden_count": len(brief.forbidden_moves),
        "token_budget": brief.token_budget,
    }


# ========== VOI Mode Ranking ==========

@router.get("/{run_id}/mode-rankings")
def get_mode_rankings(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get VOI-based rankings for all available modes.
    
    Shows:
    - Value of Information (VOI) score
    - Cost estimate
    - Risk estimate
    - Final composite score
    - Reasoning for each
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    # Get modes already used
    used_modes = [step.mode_name for step in run.steps]
    
    router = VOIRouter(db)
    rankings = router.get_mode_rankings(run, state, excluded_modes=used_modes)
    
    return {
        "run_id": run_id,
        "current_stage": run.current_stage,
        "modes_used": used_modes,
        "rankings": [
            {
                "rank": i + 1,
                "mode_name": r.mode_name,
                "voi": round(r.voi, 3),
                "cost": round(r.cost, 3),
                "risk": round(r.risk, 3),
                "final_score": round(r.final_score, 3),
                "reasoning": r.reasoning,
            }
            for i, r in enumerate(rankings)
        ],
        "recommended_mode": rankings[0].mode_name if rankings else None,
    }


@router.get("/{run_id}/next-mode")
def get_recommended_next_mode(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get the VOI-recommended next mode with full explanation.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    manager = RunStateManager(db)
    state = manager.get_or_create_state(run)
    
    used_modes = [step.mode_name for step in run.steps]
    
    router = VOIRouter(db)
    mode_name, score = router.select_mode(run, state, excluded_modes=used_modes)
    
    return {
        "run_id": run_id,
        "recommended_mode": mode_name,
        "score": {
            "voi": round(score.voi, 3),
            "cost": round(score.cost, 3),
            "risk": round(score.risk, 3),
            "final": round(score.final_score, 3),
        },
        "reasoning": score.reasoning,
        "state_summary": manager.get_state_summary(state),
    }

