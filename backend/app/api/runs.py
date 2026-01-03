"""API endpoints for pipeline runs."""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import json
import asyncio

from app.database import get_db
from app.storage.models import Run, Step, Artifact
from app.orchestrator.runner import PipelineRunner
from app.orchestrator.router import ModeRouter
from app.modes.intake_parser import IntakeParser, IntakeOutput
from app.orchestrator.clarifier import Clarifier, ClarifyingQuestion

router = APIRouter()


# Request/Response schemas
class CreateRunRequest(BaseModel):
    """Request to create a new pipeline run."""
    title: str = Field(..., min_length=1, max_length=256)
    context_dump: str = Field(..., min_length=50)
    objective: list[str] = Field(..., min_length=1)
    risk_profile: dict = Field(...)
    
    class Config:
        json_schema_extra = {
            "example": {
                "title": "Q1 Product Strategy",
                "context_dump": "We are a B2B SaaS startup with $500K ARR. We have 50 customers but churn is 8% monthly. Our main product is a project management tool for agencies. We're considering either doubling down on agencies or pivoting to enterprise. The team is 5 engineers and 2 sales people.",
                "objective": ["Decide", "BuildProduct"],
                "risk_profile": {
                    "stakes": ["company direction", "next 6 months runway"],
                    "failure_definition": "Picking wrong direction leads to running out of money"
                }
            }
        }


class ExecuteStepRequest(BaseModel):
    """Request to execute a single step."""
    mode_name: Optional[str] = None
    user_query: Optional[str] = None


# Intake Flow Schemas
class IntakeRequest(BaseModel):
    """Request to parse raw user input."""
    context_dump: str = Field(..., min_length=20, description="Raw user input to parse")


class ClarifyingQuestionResponse(BaseModel):
    """A clarifying question to ask the user."""
    id: str
    question: str
    priority: str
    options: Optional[List[str]] = None
    unlocks_modes: List[str] = []
    why: str = ""


class IntakeResponse(BaseModel):
    """Response from intake parsing."""
    run_id: str
    extracted: Dict[str, Any]
    questions: List[ClarifyingQuestionResponse]
    should_skip_clarification: bool = False
    skip_reason: Optional[str] = None


class ClarifyRequest(BaseModel):
    """Request to submit clarification answers."""
    answers: Dict[str, str] = Field(..., description="Map of question_id to answer")


class ClarifyResponse(BaseModel):
    """Response after submitting clarifications."""
    run_id: str
    status: str
    updated_state: Dict[str, Any]
    ready_to_execute: bool


class RunResponse(BaseModel):
    """Response with run details."""
    run_id: str
    title: str
    status: str
    current_stage: int
    objective: list[str]
    locked_constraints: list[str]
    step_count: int
    created_at: str
    
    class Config:
        from_attributes = True


class StepResponse(BaseModel):
    """Response with step details."""
    step_id: str
    mode_name: str
    stage_number: int
    status: str
    constraints_locked: list[str]
    started_at: str
    ended_at: Optional[str]
    
    class Config:
        from_attributes = True


class RunDetailResponse(BaseModel):
    """Detailed run response with steps."""
    run_id: str
    title: str
    status: str
    current_stage: int
    context_dump: str
    objective: list[str]
    risk_profile: dict
    locked_constraints: list[str]
    steps: list[StepResponse]
    created_at: str


# Endpoints
@router.post("/", response_model=RunResponse)
def create_run(
    request: CreateRunRequest,
    db: Session = Depends(get_db),
):
    """Create a new pipeline run."""
    try:
        runner = PipelineRunner(db)
        run = runner.create_run(
            title=request.title,
            context_dump=request.context_dump,
            objective=request.objective,
            risk_profile=request.risk_profile,
        )
        
        return RunResponse(
            run_id=run.run_id,
            title=run.title,
            status=run.status,
            current_stage=run.current_stage,
            objective=run.objective,
            locked_constraints=run.locked_constraints or [],
            step_count=len(run.steps),
            created_at=run.created_at.isoformat(),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=list[RunResponse])
def list_runs(
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """List all pipeline runs."""
    query = db.query(Run).order_by(Run.created_at.desc())
    
    if status:
        query = query.filter(Run.status == status)
    
    runs = query.offset(offset).limit(limit).all()
    
    return [
        RunResponse(
            run_id=run.run_id,
            title=run.title,
            status=run.status,
            current_stage=run.current_stage,
            objective=run.objective,
            locked_constraints=run.locked_constraints or [],
            step_count=len(run.steps),
            created_at=run.created_at.isoformat(),
        )
        for run in runs
    ]


@router.get("/{run_id}", response_model=RunDetailResponse)
def get_run(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Get detailed information about a run."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    steps = [
        StepResponse(
            step_id=step.step_id,
            mode_name=step.mode_name,
            stage_number=step.stage_number,
            status=step.status,
            constraints_locked=step.constraints_locked or [],
            started_at=step.started_at.isoformat(),
            ended_at=step.ended_at.isoformat() if step.ended_at else None,
        )
        for step in sorted(run.steps, key=lambda s: s.started_at)
    ]
    
    return RunDetailResponse(
        run_id=run.run_id,
        title=run.title,
        status=run.status,
        current_stage=run.current_stage,
        context_dump=run.context_dump,
        objective=run.objective,
        risk_profile=run.risk_profile,
        locked_constraints=run.locked_constraints or [],
        steps=steps,
        created_at=run.created_at.isoformat(),
    )


@router.post("/{run_id}/select-mode")
def select_mode(
    run_id: str,
    user_query: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Select the next mode for a run."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    runner = PipelineRunner(db)
    # select_mode now returns (mode_name, selection_details)
    mode_name, selection_details = runner.select_mode(run, user_query)
    
    # Get routing explanation
    from app.modes.base import ModeInput, ObjectiveType
    objectives = [ObjectiveType(o) if isinstance(o, str) else o for o in run.objective]
    input_data = ModeInput(
        context_dump=run.context_dump,
        objective=objectives,
        risk_profile=run.risk_profile,
        prior_constraints=run.locked_constraints or [],
        user_query=user_query,
    )
    explanation = ModeRouter.get_routing_explanation(mode_name, input_data)
    
    return {
        "selected_mode": mode_name,
        "explanation": explanation,
        "current_stage": run.current_stage,
        "voi_details": selection_details,
    }


@router.post("/{run_id}/execute", response_model=StepResponse)
def execute_step(
    run_id: str,
    request: ExecuteStepRequest,
    db: Session = Depends(get_db),
):
    """Execute a single step in the pipeline."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    if run.status == "completed":
        raise HTTPException(status_code=400, detail="Run is already completed")
    
    runner = PipelineRunner(db)
    
    # Select mode if not specified
    mode_name = request.mode_name
    if not mode_name:
        # select_mode now returns (mode_name, selection_details)
        mode_name, _ = runner.select_mode(run, request.user_query)
    
    try:
        step, output = runner.execute_step(run, mode_name, request.user_query)
        
        # Check for termination
        should_terminate, condition, explanation = runner.check_termination(run, output)
        
        # Try to advance stage
        if not should_terminate:
            runner.advance_stage(run, output)
        
        return StepResponse(
            step_id=step.step_id,
            mode_name=step.mode_name,
            stage_number=step.stage_number,
            status=step.status,
            constraints_locked=step.constraints_locked or [],
            started_at=step.started_at.isoformat(),
            ended_at=step.ended_at.isoformat() if step.ended_at else None,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{run_id}/run-full")
def run_full_pipeline(
    run_id: str,
    max_steps: int = 10,
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
):
    """Run the full pipeline (can be long-running)."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    if run.status == "completed":
        raise HTTPException(status_code=400, detail="Run is already completed")
    
    runner = PipelineRunner(db)
    
    try:
        results = runner.run_full_pipeline(run, max_steps=max_steps)
        
        return {
            "run_id": run_id,
            "status": run.status,
            "steps_executed": len(results),
            "final_stage": run.current_stage,
            "locked_constraints": run.locked_constraints or [],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{run_id}/steps/{step_id}")
def get_step_detail(
    run_id: str,
    step_id: str,
    db: Session = Depends(get_db),
):
    """Get detailed information about a step."""
    step = db.query(Step).filter(
        Step.run_id == run_id,
        Step.step_id == step_id
    ).first()
    
    if not step:
        raise HTTPException(status_code=404, detail=f"Step {step_id} not found")
    
    # Get artifacts for this step
    artifacts = db.query(Artifact).filter(Artifact.step_id == step_id).all()
    
    return {
        "step_id": step.step_id,
        "run_id": step.run_id,
        "mode_name": step.mode_name,
        "stage_number": step.stage_number,
        "status": step.status,
        "input_context": step.input_context,
        "output_data": step.output_data,
        "raw_response": step.raw_response,
        "constraints_locked": step.constraints_locked,
        "error_message": step.error_message,
        "started_at": step.started_at.isoformat(),
        "ended_at": step.ended_at.isoformat() if step.ended_at else None,
        "artifacts": [
            {
                "artifact_id": a.artifact_id,
                "type": a.artifact_type,
                "file_name": a.file_name,
                "file_path": a.file_path,
            }
            for a in artifacts
        ],
    }


@router.get("/{run_id}/artifacts")
def list_run_artifacts(
    run_id: str,
    artifact_type: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """List all artifacts for a run."""
    query = db.query(Artifact).filter(Artifact.run_id == run_id)
    
    if artifact_type:
        query = query.filter(Artifact.artifact_type == artifact_type)
    
    artifacts = query.all()
    
    return [
        {
            "artifact_id": a.artifact_id,
            "step_id": a.step_id,
            "type": a.artifact_type,
            "file_name": a.file_name,
            "file_path": a.file_path,
            "created_at": a.created_at.isoformat(),
        }
        for a in artifacts
    ]


@router.get("/{run_id}/artifacts/{artifact_id}/content")
def get_artifact_content(
    run_id: str,
    artifact_id: str,
    db: Session = Depends(get_db),
):
    """Get the content of an artifact."""
    from app.storage.artifacts import ArtifactStore
    
    artifact = db.query(Artifact).filter(
        Artifact.run_id == run_id,
        Artifact.artifact_id == artifact_id
    ).first()
    
    if not artifact:
        raise HTTPException(status_code=404, detail=f"Artifact {artifact_id} not found")
    
    store = ArtifactStore()
    
    try:
        content = store.read_artifact(run_id, artifact.file_path)
        return {
            "artifact_id": artifact_id,
            "file_name": artifact.file_name,
            "type": artifact.artifact_type,
            "content": content,
        }
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Artifact file not found")


# ============================================================================
# Intake Flow Endpoints (New simplified flow)
# ============================================================================

@router.post("/intake", response_model=IntakeResponse)
def intake_run(
    request: IntakeRequest,
    db: Session = Depends(get_db),
):
    """
    Parse raw user input and create a new run.
    
    This is the new simplified entry point:
    1. Parses the raw dump into structured components
    2. Creates a run with extracted info
    3. Generates clarifying questions
    4. Returns everything for the UI
    """
    try:
        # Parse the input
        parser = IntakeParser()
        extracted = parser.parse(request.context_dump)
        
        # Create the run with extracted info
        runner = PipelineRunner(db)
        
        # Map suggested modes to objectives
        objective_mapping = {
            "Critical MET Mode": "ResolveBlock",
            "Strategic Operator Mode": "Explore",
            "Decision Clarity Mode": "Decide",
            "Systems Architect Mode": "DesignSystem",
            "Product Strategy Mode": "BuildProduct",
            "High-Rigor Writing Mode": "WriteHighStakes",
            "High-Rigor Technical Mode": "AnalyzeTech",
            "Behavioral Economist Mode": "UnderstandBehavior",
        }
        
        # Infer objectives from suggested modes
        objectives = []
        for mode in extracted.suggested_modes[:3]:
            if mode in objective_mapping:
                obj = objective_mapping[mode]
                if obj not in objectives:
                    objectives.append(obj)
        
        if not objectives:
            objectives = ["Explore"]  # Default
        
        # Build risk profile
        risk_profile = {
            "stakes": [extracted.stakes] if extracted.stakes else ["Not specified"],
            "failure_definition": "Not specified - needs clarification" if not extracted.stakes else f"Failure means: losing {extracted.stakes}"
        }
        
        run = runner.create_run(
            title=extracted.problem_statement[:100] if extracted.problem_statement else "New Analysis",
            context_dump=request.context_dump,
            objective=objectives,
            risk_profile=risk_profile,
        )
        
        # Generate clarifying questions
        clarifier = Clarifier()
        
        # Check if we can skip clarification
        should_skip, skip_reason = clarifier.should_skip_clarification(
            extracted.problem_clarity,
            extracted.stakes,
            extracted.objectives,
            extracted.constraints,
        )
        
        questions = []
        if not should_skip:
            raw_questions = clarifier.generate_questions(
                problem_statement=extracted.problem_statement,
                problem_clarity=extracted.problem_clarity,
                objectives=extracted.objectives,
                constraints=extracted.constraints,
                stakes=extracted.stakes,
                ambiguities=extracted.ambiguities,
                suggested_modes=extracted.suggested_modes,
            )
            
            questions = [
                ClarifyingQuestionResponse(
                    id=q.id,
                    question=q.question,
                    priority=q.priority,
                    options=q.options,
                    unlocks_modes=q.unlocks_modes,
                    why=q.why,
                )
                for q in raw_questions
            ]
        
        return IntakeResponse(
            run_id=run.run_id,
            extracted={
                "problem_statement": extracted.problem_statement,
                "problem_clarity": extracted.problem_clarity,
                "objectives": extracted.objectives,
                "constraints": extracted.constraints,
                "stakes": extracted.stakes,
                "explicit_asks": extracted.explicit_asks,
                "ambiguities": extracted.ambiguities,
                "suggested_modes": extracted.suggested_modes,
                "domain": extracted.domain,
                "entities": extracted.entities,
            },
            questions=questions,
            should_skip_clarification=should_skip,
            skip_reason=skip_reason,
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{run_id}/clarify", response_model=ClarifyResponse)
def submit_clarifications(
    run_id: str,
    request: ClarifyRequest,
    db: Session = Depends(get_db),
):
    """
    Submit answers to clarifying questions.
    
    Updates the run state with additional information from user answers.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    try:
        # Update run context with clarification answers
        clarification_text = "\n\n## Clarifications from user:\n"
        for q_id, answer in request.answers.items():
            clarification_text += f"- {q_id}: {answer}\n"
        
        # Append to context dump
        run.context_dump = run.context_dump + clarification_text
        
        # Update risk profile if stakes were clarified
        for q_id, answer in request.answers.items():
            if "stakes" in q_id.lower() and answer:
                run.risk_profile = {
                    **run.risk_profile,
                    "stakes": [answer],
                    "failure_definition": f"Failure means: {answer}"
                }
            
            if "constraint" in q_id.lower() and answer:
                existing_constraints = run.locked_constraints or []
                new_constraints = [c.strip() for c in answer.split(",")]
                run.locked_constraints = list(set(existing_constraints + new_constraints))
        
        db.commit()
        
        return ClarifyResponse(
            run_id=run_id,
            status="clarified",
            updated_state={
                "context_length": len(run.context_dump),
                "constraints": run.locked_constraints or [],
                "risk_profile": run.risk_profile,
            },
            ready_to_execute=True,
        )
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{run_id}/execute-pipeline")
def execute_pipeline(
    run_id: str,
    max_steps: int = 10,
    db: Session = Depends(get_db),
):
    """
    Execute the pipeline after intake/clarification.
    
    This is similar to run-full but is the endpoint for the new flow.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    if run.status == "completed":
        raise HTTPException(status_code=400, detail="Run is already completed")
    
    runner = PipelineRunner(db)
    
    try:
        results = runner.run_full_pipeline(run, max_steps=max_steps)
        
        return {
            "run_id": run_id,
            "status": run.status,
            "steps_executed": len(results),
            "final_stage": run.current_stage,
            "locked_constraints": run.locked_constraints or [],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{run_id}/stream")
async def stream_execution(
    run_id: str,
    max_steps: int = 10,
    db: Session = Depends(get_db),
):
    """
    Stream pipeline execution via Server-Sent Events.
    
    Events:
    - intake_complete: Initial parsing done
    - mode_started: A mode has started
    - mode_complete: A mode has finished
    - insight_created: An insight was extracted
    - step_complete: A step finished
    - pipeline_complete: Pipeline finished
    - error: An error occurred
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    async def event_generator():
        try:
            runner = PipelineRunner(db)
            
            yield f"data: {json.dumps({'type': 'pipeline_started', 'run_id': run_id})}\n\n"
            
            steps_executed = 0
            
            while steps_executed < max_steps and run.status != "completed":
                # Select mode
                mode_name, voi_details = runner.select_mode(run)
                
                yield f"data: {json.dumps({'type': 'mode_started', 'mode': mode_name, 'step': steps_executed + 1, 'voi': voi_details.model_dump() if hasattr(voi_details, 'model_dump') else str(voi_details)})}\n\n"
                
                # Execute step
                try:
                    step, output = runner.execute_step(run, mode_name)
                    
                    # Extract key info from output
                    output_summary = {
                        "key_findings": output.key_findings[:3] if output.key_findings else [],
                        "constraints": output.constraints_to_lock[:3] if output.constraints_to_lock else [],
                        "insights_count": len(output.insights) if output.insights else 0,
                    }
                    
                    yield f"data: {json.dumps({'type': 'mode_complete', 'mode': mode_name, 'step_id': step.step_id, 'status': step.status, 'output_summary': output_summary})}\n\n"
                    
                    # Check termination
                    should_terminate, condition, explanation = runner.check_termination(run, output)
                    
                    if should_terminate:
                        yield f"data: {json.dumps({'type': 'termination_check', 'should_terminate': True, 'reason': explanation})}\n\n"
                        break
                    
                    # Advance stage
                    runner.advance_stage(run, output)
                    
                except Exception as e:
                    yield f"data: {json.dumps({'type': 'mode_error', 'mode': mode_name, 'error': str(e)})}\n\n"
                
                steps_executed += 1
                
                # Small delay to prevent overwhelming the client
                await asyncio.sleep(0.1)
            
            # Final status
            db.refresh(run)
            yield f"data: {json.dumps({'type': 'pipeline_complete', 'run_id': run_id, 'status': run.status, 'steps_executed': steps_executed, 'final_stage': run.current_stage})}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


# ============================================================================
# Auto-Execute with Full Orchestrator Visibility
# ============================================================================

@router.get("/{run_id}/auto-execute")
async def auto_execute_with_visibility(
    run_id: str,
    max_steps: int = 15,
    db: Session = Depends(get_db),
):
    """
    Auto-execute pipeline with full orchestrator visibility via SSE.
    
    This is the main endpoint for the Orchestrator UI. It streams:
    
    Events:
    - orchestrator_thinking: What the orchestrator is considering
    - mode_candidates: All modes ranked with VOI scores
    - mode_selected: Which mode was chosen and why
    - context_pack: What context is being passed to the mode
    - mode_executing: Mode is running
    - mode_output: Raw output from the mode
    - insights_extracted: Insights pulled from the output
    - synthesis_update: How insights are being combined
    - state_update: Current run state after each step
    - stage_transition: Moving to next stage
    - pipeline_complete: Done
    """
    from app.storage.models import RunState, Insight
    from app.orchestrator.voi_router import VOIRouter
    from app.orchestrator.mode_brief import ModeBriefGenerator
    from app.orchestrator.state_manager import RunStateManager
    from app.database import SessionLocal
    from dataclasses import asdict
    
    # Validate run exists before starting stream
    run_check = db.query(Run).filter(Run.run_id == run_id).first()
    if not run_check:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    if run_check.status == "completed":
        raise HTTPException(status_code=400, detail="Run is already completed")
    
    async def orchestrator_event_generator():
        # Create a fresh database session for the async generator
        # This is necessary because the original session may be closed
        session = SessionLocal()
        try:
            # Load run fresh in this session
            run = session.query(Run).filter(Run.run_id == run_id).first()
            if not run:
                yield f"data: {json.dumps({'type': 'fatal_error', 'message': 'Run not found'})}\n\n"
                return
            
            runner = PipelineRunner(session)
            voi_router = VOIRouter(session)
            brief_generator = ModeBriefGenerator(session)
            state_manager = RunStateManager(session)
            
            # Get or create run state
            state = state_manager.get_or_create_state(run)
            
            yield f"data: {json.dumps({'type': 'pipeline_started', 'run_id': run_id, 'objective': run.objective, 'stage': run.current_stage})}\n\n"
            
            steps_executed = 0
            all_used_modes = set()
            
            # Track accumulated insights for synthesis visibility
            accumulated_insights = []
            
            while steps_executed < max_steps and run.status != "completed":
                # =============================================
                # PHASE 1: Orchestrator Thinking
                # =============================================
                yield f"data: {json.dumps({'type': 'orchestrator_thinking', 'step': steps_executed + 1, 'message': 'Analyzing current state and selecting next mode...', 'current_stage': run.current_stage, 'used_modes': list(all_used_modes)})}\n\n"
                
                await asyncio.sleep(0.2)  # Small delay for visual effect
                
                # =============================================
                # PHASE 2: Mode Candidates with Scores
                # =============================================
                try:
                    session.refresh(state)
                    all_rankings = voi_router.get_mode_rankings(run, state, list(all_used_modes))
                    
                    candidates_data = [
                        {
                            "mode": r.mode_name,
                            "voi": round(r.voi, 3),
                            "cost": round(r.cost, 3),
                            "risk": round(r.risk, 3),
                            "final_score": round(r.final_score, 3),
                            "reasoning": r.reasoning,
                        }
                        for r in all_rankings[:8]  # Top 8 candidates
                    ]
                    
                    yield f"data: {json.dumps({'type': 'mode_candidates', 'step': steps_executed + 1, 'candidates': candidates_data, 'evaluation_criteria': {'voi_weight': 1.0, 'cost_weight': voi_router.COST_WEIGHT, 'risk_weight': voi_router.RISK_WEIGHT}})}\n\n"
                except Exception as e:
                    yield f"data: {json.dumps({'type': 'warning', 'message': f'Could not get full rankings: {str(e)}'})}\n\n"
                
                await asyncio.sleep(0.3)
                
                # =============================================
                # PHASE 3: Mode Selection
                # =============================================
                mode_name, voi_score = runner.select_mode(run)
                
                # Convert ModeScore to dict safely
                if hasattr(voi_score, '__dict__'):
                    score_dict = {
                        "mode_name": getattr(voi_score, 'mode_name', mode_name),
                        "voi": round(getattr(voi_score, 'voi', 0), 3),
                        "cost": round(getattr(voi_score, 'cost', 0), 3),
                        "risk": round(getattr(voi_score, 'risk', 0), 3),
                        "final_score": round(getattr(voi_score, 'final_score', 0), 3),
                        "reasoning": getattr(voi_score, 'reasoning', ''),
                    }
                else:
                    score_dict = {"mode_name": mode_name, "info": str(voi_score)}
                
                yield f"data: {json.dumps({'type': 'mode_selected', 'step': steps_executed + 1, 'mode': mode_name, 'selection_details': score_dict, 'decision': f'Selected {mode_name} because it has the highest VOI-adjusted score'})}\n\n"
                
                all_used_modes.add(mode_name)
                
                await asyncio.sleep(0.2)
                
                # =============================================
                # PHASE 4: Context Pack Generation
                # =============================================
                try:
                    brief = brief_generator.generate(run, state, mode_name)
                    context_pack = {
                        "mission": brief.mission if hasattr(brief, 'mission') else "",
                        "binding_constraints": brief.binding_constraints if hasattr(brief, 'binding_constraints') else [],
                        "key_findings": brief.relevant_findings if hasattr(brief, 'relevant_findings') else [],
                        "open_questions": brief.open_questions if hasattr(brief, 'open_questions') else [],
                        "forbidden_moves": brief.forbidden_moves if hasattr(brief, 'forbidden_moves') else [],
                    }
                    
                    # Summarize context pack for visibility
                    mission_text = context_pack.get("mission", "") or ""
                    context_summary = {
                        "mission": mission_text[:200] + "..." if len(mission_text) > 200 else mission_text,
                        "binding_constraints_count": len(context_pack.get("binding_constraints", [])),
                        "binding_constraints": context_pack.get("binding_constraints", [])[:5],
                        "key_findings_count": len(context_pack.get("key_findings", [])),
                        "key_findings": context_pack.get("key_findings", [])[:3],
                        "open_questions_count": len(context_pack.get("open_questions", [])),
                        "open_questions": context_pack.get("open_questions", [])[:3],
                        "forbidden_moves": context_pack.get("forbidden_moves", []),
                    }
                    
                    yield f"data: {json.dumps({'type': 'context_pack', 'step': steps_executed + 1, 'mode': mode_name, 'context': context_summary})}\n\n"
                except Exception as e:
                    yield f"data: {json.dumps({'type': 'context_pack', 'step': steps_executed + 1, 'mode': mode_name, 'context': {'error': str(e), 'fallback': 'Using default context'}})}\n\n"
                
                await asyncio.sleep(0.2)
                
                # =============================================
                # PHASE 5: Mode Execution
                # =============================================
                yield f"data: {json.dumps({'type': 'mode_executing', 'step': steps_executed + 1, 'mode': mode_name, 'message': f'Executing {mode_name}...'})}\n\n"
                
                try:
                    step, output = runner.execute_step(run, mode_name)
                    
                    # =============================================
                    # PHASE 6: Mode Output
                    # =============================================
                    # Get summary from raw response or structured output
                    summary_text = output.raw_response[:300] + "..." if len(output.raw_response) > 300 else output.raw_response
                    
                    output_summary = {
                        "status": step.status,
                        "summary": summary_text,
                        "key_findings": output.key_findings[:5] if output.key_findings else [],
                        "constraints_to_lock": output.constraints_to_lock[:5] if output.constraints_to_lock else [],
                        "decisions_made": [d[:100] if isinstance(d, str) else d for d in (output.decisions_made or [])[:3]],
                        "open_questions": output.open_questions[:5] if output.open_questions else [],
                        "recommended_next_mode": output.recommended_next_mode,
                    }
                    
                    yield f"data: {json.dumps({'type': 'mode_output', 'step': steps_executed + 1, 'mode': mode_name, 'step_id': step.step_id, 'output': output_summary})}\n\n"
                    
                    await asyncio.sleep(0.2)
                    
                    # =============================================
                    # PHASE 6.5: Orchestrator Reflection (NEW)
                    # =============================================
                    # Show the orchestrator's "thinking" about what was learned
                    session.refresh(state)
                    if state.last_reflection:
                        reflection_event = {
                            'type': 'orchestrator_reflection',
                            'step': steps_executed + 1,
                            'reflection': {
                                'key_learnings': state.last_reflection.get('key_learnings', []),
                                'questions_answered': state.last_reflection.get('questions_answered', []),
                                'new_questions': state.last_reflection.get('new_questions', []),
                                'goal_progress': state.last_reflection.get('goal_progress', 0),
                                'should_continue': state.last_reflection.get('should_continue', True),
                                'recommended_focus': state.last_reflection.get('recommended_focus', ''),
                                'reasoning': state.last_reflection.get('reasoning', ''),
                            }
                        }
                        yield f"data: {json.dumps(reflection_event)}\n\n"
                        
                        await asyncio.sleep(0.3)
                    
                    # =============================================
                    # PHASE 7: Insights Extraction
                    # =============================================
                    # Get insights created in this step
                    step_insights = session.query(Insight).filter(
                        Insight.run_id == run_id,
                        Insight.step_id == step.step_id
                    ).all()
                    
                    insights_data = [
                        {
                            "id": i.insight_id,
                            "content": i.statement[:150] + "..." if len(i.statement) > 150 else i.statement,
                            "kind": i.kind,
                            "confidence": i.confidence,
                        }
                        for i in step_insights[:10]
                    ]
                    
                    accumulated_insights.extend(insights_data)
                    
                    yield f"data: {json.dumps({'type': 'insights_extracted', 'step': steps_executed + 1, 'mode': mode_name, 'new_insights': insights_data, 'total_insights': len(accumulated_insights)})}\n\n"
                    
                    await asyncio.sleep(0.2)
                    
                    # =============================================
                    # PHASE 8: Synthesis Update
                    # =============================================
                    # Show how insights are being synthesized
                    synthesis_info = {
                        "total_findings": len(accumulated_insights),
                        "by_mode": {},
                        "locked_constraints": run.locked_constraints or [],
                        "key_themes": [],
                    }
                    
                    # Group by mode (simplified)
                    for insight in accumulated_insights:
                        mode_from = insight.get("kind", "unknown")
                        if mode_from not in synthesis_info["by_mode"]:
                            synthesis_info["by_mode"][mode_from] = 0
                        synthesis_info["by_mode"][mode_from] += 1
                    
                    yield f"data: {json.dumps({'type': 'synthesis_update', 'step': steps_executed + 1, 'synthesis': synthesis_info})}\n\n"
                    
                    await asyncio.sleep(0.2)
                    
                    # =============================================
                    # PHASE 9: State Update
                    # =============================================
                    session.refresh(state)
                    state_summary = {
                        "problem_clarity": state.problem_clarity_score,
                        "open_questions_count": len(state.open_questions or []),
                        "key_findings_count": len(state.key_findings or []),
                        "decisions_pending": len(state.decision_queue or []),
                        "constraints_locked": len(run.locked_constraints or []),
                        "unknown_unknowns_count": len(state.unknown_unknowns or []),
                    }
                    
                    yield f"data: {json.dumps({'type': 'state_update', 'step': steps_executed + 1, 'state': state_summary})}\n\n"
                    
                    # =============================================
                    # PHASE 10: Termination Check
                    # =============================================
                    should_terminate, condition, explanation = runner.check_termination(run, output)
                    
                    if should_terminate:
                        yield f"data: {json.dumps({'type': 'termination_triggered', 'reason': explanation, 'condition': condition})}\n\n"
                        run.status = "completed"
                        session.commit()
                        break
                    
                    # =============================================
                    # PHASE 11: Stage Transition
                    # =============================================
                    old_stage = run.current_stage
                    runner.advance_stage(run, output)
                    
                    if run.current_stage != old_stage:
                        from app.modes.registry import STAGE_DEFINITIONS
                        new_stage_info = STAGE_DEFINITIONS.get(run.current_stage, {})
                        yield f"data: {json.dumps({'type': 'stage_transition', 'from_stage': old_stage, 'to_stage': run.current_stage, 'new_stage_name': new_stage_info.get('name', 'Unknown'), 'available_modes': new_stage_info.get('modes', [])})}\n\n"
                    
                except Exception as e:
                    import traceback
                    yield f"data: {json.dumps({'type': 'mode_error', 'step': steps_executed + 1, 'mode': mode_name, 'error': str(e), 'traceback': traceback.format_exc()[:500]})}\n\n"
                
                steps_executed += 1
                await asyncio.sleep(0.3)
            
            # =============================================
            # FINAL: Pipeline Complete
            # =============================================
            session.refresh(run)
            
            final_summary = {
                "run_id": run_id,
                "status": run.status,
                "steps_executed": steps_executed,
                "final_stage": run.current_stage,
                "total_insights": len(accumulated_insights),
                "locked_constraints": run.locked_constraints or [],
                "modes_used": list(all_used_modes),
            }
            
            yield f"data: {json.dumps({'type': 'pipeline_complete', **final_summary})}\n\n"
            
        except Exception as e:
            import traceback
            yield f"data: {json.dumps({'type': 'fatal_error', 'message': str(e), 'traceback': traceback.format_exc()})}\n\n"
        finally:
            session.close()
    
    return StreamingResponse(
        orchestrator_event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )

