"""Pipeline Runner - Main execution engine for cognitive pipelines."""

import uuid
from datetime import datetime
from typing import Optional
import json

from sqlalchemy.orm import Session

from app.config import settings
from app.modes.base import ModeInput, ModeOutput, ObjectiveType
from app.modes.registry import ModeRegistry
from app.orchestrator.router import ModeRouter
from app.orchestrator.voi_router import VOIRouter, route_with_voi
from app.orchestrator.mode_brief import generate_mode_brief, ModeBriefGenerator
from app.orchestrator.output_validation import validate_mode_output, get_validation_summary
from app.orchestrator.policies import (
    validate_single_mode_isolation,
    check_termination_condition,
    validate_step_input,
    can_proceed_to_next_stage,
    StepConstraints,
    TerminationCondition,
)
from app.orchestrator.state_manager import RunStateManager, EventType
from app.orchestrator.reflection import get_reflection_engine, OrchestratorReflection
from app.storage.models import Run, Step, Artifact, Insight, Edge
from app.storage.artifacts import ArtifactStore
from app.insights.extractor import InsightExtractor
from app.insights.llm_extractor import LLMExtractor, ExtractionResult

# Import OpenAI client lazily to avoid issues if not configured
_openai_client = None


def get_openai_client():
    """Get or create OpenAI client."""
    global _openai_client
    if _openai_client is None:
        from openai import OpenAI
        _openai_client = OpenAI(api_key=settings.openai_api_key)
    return _openai_client


class PipelineRunner:
    """
    Main execution engine for cognitive pipelines.
    
    Handles:
    - Run creation and management
    - Mode selection and execution
    - Single-mode isolation enforcement
    - Constraint propagation between steps
    - Artifact and insight generation
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.artifact_store = ArtifactStore()
        self.insight_extractor = InsightExtractor()
        self.llm_extractor = LLMExtractor()
        self.state_manager = RunStateManager(db)
    
    def create_run(
        self,
        title: str,
        context_dump: str,
        objective: list[str],
        risk_profile: dict,
    ) -> Run:
        """
        Create a new pipeline run.
        
        Args:
            title: Short title for the run
            context_dump: Full context from user
            objective: List of objective strings
            risk_profile: Dict with stakes and failure_definition
            
        Returns:
            The created Run object
        """
        # Validate inputs
        is_valid, errors = validate_step_input(context_dump, objective, risk_profile)
        if not is_valid:
            raise ValueError(f"Invalid input: {'; '.join(errors)}")
        
        # Generate run ID
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        run_id = f"R-{timestamp}-{uuid.uuid4().hex[:8]}"
        
        # Create run
        run = Run(
            run_id=run_id,
            title=title,
            context_dump=context_dump,
            objective=objective,
            risk_profile=risk_profile,
            status="pending",
            current_stage=1,
            locked_constraints=[],
        )
        
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        
        # Initialize RunState
        state = self.state_manager.get_or_create_state(run)
        
        # Add initial objectives to decision queue if they're decision-oriented
        for obj in objective:
            if "decide" in obj.lower() or "choose" in obj.lower() or "select" in obj.lower():
                self.state_manager.add_to_decision_queue(
                    state,
                    question=obj,
                    urgency=0.7,
                    blocking=True,
                )
        
        # Log run started event
        self.state_manager.log_event(
            run_id=run_id,
            event_type=EventType.RUN_STARTED,
            actor_type="system",
            actor_id="orchestrator",
            payload={
                "title": title,
                "objectives": objective,
                "initial_clarity": state.problem_clarity_score,
            },
        )
        
        # Write initial manifest
        self.artifact_store.write_manifest(run_id, {
            "run_id": run_id,
            "title": title,
            "created_at": datetime.utcnow().isoformat(),
            "objective": objective,
            "risk_profile": risk_profile,
            "steps": [],
        })
        
        return run
    
    def select_mode(
        self,
        run: Run,
        user_query: Optional[str] = None,
        force_mode: Optional[str] = None,
        use_voi: bool = True,
    ) -> tuple[str, dict]:
        """
        Select the appropriate mode for the next step.
        
        Uses VOI-based routing by default for optimal mode selection.
        
        Args:
            run: The current run
            user_query: Optional specific query from user
            force_mode: Optional mode name to force selection
            use_voi: Whether to use VOI-based routing (default True)
            
        Returns:
            Tuple of (mode_name, selection_details)
        """
        if force_mode:
            mode = ModeRegistry.get_mode(force_mode)
            if mode:
                return force_mode, {"reason": "forced", "mode_name": force_mode}
            raise ValueError(f"Unknown mode: {force_mode}")
        
        # Get ALL modes already used in this run
        used_modes = [step.mode_name for step in run.steps]
        
        if use_voi:
            # Use VOI-based routing
            state = self.state_manager.get_or_create_state(run)
            mode_name, details = route_with_voi(
                db=self.db,
                run=run,
                state=state,
                excluded_modes=used_modes,
            )
            
            # Log selection event with reasoning
            self.state_manager.log_event(
                run_id=run.run_id,
                event_type=EventType.MODE_SELECTED,
                actor_type="system",
                actor_id="voi_router",
                payload={
                    "mode_name": mode_name,
                    "voi": details["voi"],
                    "cost": details["cost"],
                    "risk": details["risk"],
                    "final_score": details["final_score"],
                    "reasoning": details["reasoning"],
                },
            )
            
            return mode_name, details
        else:
            # Fallback to heuristic routing
            objectives = [ObjectiveType(o) if isinstance(o, str) else o for o in run.objective]
            
            input_data = ModeInput(
                context_dump=run.context_dump,
                objective=objectives,
                risk_profile=run.risk_profile,
                prior_constraints=run.locked_constraints or [],
                user_query=user_query,
            )
            
            mode_name = ModeRouter.route(
                input_data=input_data,
                current_stage=run.current_stage,
                excluded_modes=used_modes,
            )
            
            return mode_name, {"reason": "heuristic", "mode_name": mode_name}
    
    def execute_step(
        self,
        run: Run,
        mode_name: str,
        user_query: Optional[str] = None,
        context_tightness: str = "normal",
    ) -> tuple[Step, ModeOutput]:
        """
        Execute a single step in the pipeline.
        
        Uses Mode Brief for focused context and validates output actionability.
        
        Args:
            run: The current run
            mode_name: Name of the mode to execute
            user_query: Optional specific query
            context_tightness: Context level - "short", "normal", or "exhaustive"
            
        Returns:
            Tuple of (Step, ModeOutput)
        """
        # Validate single-mode isolation
        running_steps = [s for s in run.steps if s.status == "running"]
        is_valid, error = validate_single_mode_isolation(
            mode_name,
            [s.mode_name for s in running_steps]
        )
        if not is_valid:
            raise RuntimeError(error)
        
        # Get mode
        mode = ModeRegistry.get_mode(mode_name)
        if not mode:
            raise ValueError(f"Unknown mode: {mode_name}")
        
        # Create step
        step_id = f"S-{uuid.uuid4().hex[:12]}"
        step = Step(
            step_id=step_id,
            run_id=run.run_id,
            stage_number=run.current_stage,
            mode_name=mode_name,
            status="running",
            input_context={
                "context_dump": run.context_dump,
                "objective": run.objective,
                "risk_profile": run.risk_profile,
                "prior_constraints": run.locked_constraints or [],
                "user_query": user_query,
            },
        )
        
        self.db.add(step)
        run.status = "running"
        self.db.commit()
        
        # Log mode started event
        self.state_manager.log_event(
            run_id=run.run_id,
            event_type=EventType.MODE_STARTED,
            actor_type="system",
            actor_id="orchestrator",
            payload={
                "mode_name": mode_name,
                "stage": run.current_stage,
                "step_number": len(run.steps),
            },
            step_id=step_id,
        )
        
        try:
            # Build input
            objectives = [ObjectiveType(o) if isinstance(o, str) else o for o in run.objective]
            
            # Get run state for mode brief
            state = self.state_manager.get_or_create_state(run)
            
            # Generate focused Mode Brief instead of dumping all context
            mode_brief = generate_mode_brief(
                db=self.db,
                run=run,
                state=state,
                mode_name=mode_name,
                tightness=context_tightness,
            )
            
            # Build prior context from previous steps (for backward compatibility)
            prior_context = self._build_prior_context(run)
            
            input_data = ModeInput(
                context_dump=run.context_dump,
                objective=objectives,
                risk_profile=run.risk_profile,
                prior_constraints=run.locked_constraints or [],
                prior_context=prior_context,
                user_query=user_query,
            )
            
            # Build prompt with mode brief prepended
            base_prompt = mode.build_prompt(input_data)
            prompt = f"{mode_brief}\n\n---\n\n{base_prompt}"
            
            # Call LLM
            raw_response = self._call_llm(prompt, mode_name)
            
            # Parse output
            output = mode.parse_output(raw_response)
            
            # Validate output with new actionability checks
            validation_errors = mode.validate_output(output)
            is_actionable, action_errors, action_warnings = validate_mode_output(output)
            
            # Combine validation results
            all_errors = (validation_errors or []) + action_errors
            
            if all_errors:
                # Log but don't fail - output may still be useful
                print(f"Validation issues for {mode_name}: {all_errors}")
            if action_warnings:
                print(f"Validation warnings for {mode_name}: {action_warnings}")
            
            # Get validation summary for logging
            validation_summary = get_validation_summary(output)
            
            # Update step
            step.status = "completed"
            step.ended_at = datetime.utcnow()
            step.raw_response = raw_response
            step.output_data = output.structured_output
            step.constraints_locked = output.constraints_to_lock
            
            # Update run constraints
            if output.constraints_to_lock:
                run.locked_constraints = (run.locked_constraints or []) + output.constraints_to_lock
            
            # Generate artifacts
            self._generate_artifacts(run, step, mode, output)
            
            # Extract and store insights
            self._store_insights(run, step, output)
            
            # Update RunState based on output
            state = self.state_manager.get_or_create_state(run)
            self.state_manager.update_state_from_step(state, step, output.structured_output)
            
            # ORCHESTRATOR REFLECTION - Let the orchestrator think about what was learned
            reflection = self._reflect_on_step(run, state, step, output)
            
            # Update state with reflection insights
            self.state_manager.update_state_from_reflection(state, reflection, step.step_id)
            
            # Store reflection summary in step
            step.reflection_summary = reflection.reasoning if hasattr(reflection, 'reasoning') else None
            
            # Log mode completion with validation details
            self.state_manager.log_event(
                run_id=run.run_id,
                event_type=EventType.MODE_COMPLETED,
                actor_type="mode",
                actor_id=mode_name,
                payload={
                    "constraints_locked": len(output.constraints_to_lock),
                    "insights_created": len(output.insights),
                    "open_questions": len(output.open_questions),
                    "recommended_next": output.recommended_next_mode,
                    "validation": validation_summary,
                    "context_tightness": context_tightness,
                },
                step_id=step_id,
            )
            
            self.db.commit()
            
            return step, output
            
        except Exception as e:
            step.status = "failed"
            step.ended_at = datetime.utcnow()
            step.error_message = str(e)
            run.status = "failed"
            self.db.commit()
            raise
    
    def advance_stage(self, run: Run, output: ModeOutput) -> bool:
        """
        Attempt to advance to the next stage.
        
        Returns:
            True if advanced, False otherwise
        """
        can_advance, reason = can_proceed_to_next_stage(run.current_stage, output)
        
        if can_advance and run.current_stage < 5:
            run.current_stage += 1
            self.db.commit()
            return True
        
        return False
    
    def check_termination(self, run: Run, output: ModeOutput) -> tuple[bool, TerminationCondition, str]:
        """
        Check if the pipeline should terminate.
        
        Returns:
            Tuple of (should_terminate, condition, explanation)
        """
        step_count = len(run.steps)
        condition, explanation = check_termination_condition(
            output=output,
            current_stage=run.current_stage,
            step_count=step_count,
        )
        
        should_terminate = condition != TerminationCondition.NONE
        
        if should_terminate:
            run.status = "completed"
            self.db.commit()
        
        return should_terminate, condition, explanation
    
    def _should_terminate_from_reflection(self, reflection: OrchestratorReflection) -> tuple[bool, str]:
        """
        Check if pipeline should terminate based on orchestrator's reflection.
        
        The orchestrator can decide to stop early if:
        - Goal is achieved (progress >= 90%)
        - Explicitly says to stop (should_continue == False)
        - All critical questions are answered
        
        Args:
            reflection: The orchestrator's reflection
            
        Returns:
            Tuple of (should_terminate, reason)
        """
        # Check if orchestrator explicitly says to stop
        if hasattr(reflection, 'should_continue') and not reflection.should_continue:
            return True, f"Orchestrator determined goal is achieved: {reflection.reasoning}"
        
        # Check if goal progress is very high
        if hasattr(reflection, 'goal_progress') and reflection.goal_progress >= 90:
            return True, f"Goal {reflection.goal_progress}% complete - sufficient progress achieved"
        
        # If progress is high and no new questions, likely done
        if (hasattr(reflection, 'goal_progress') and reflection.goal_progress >= 75 and
            hasattr(reflection, 'new_questions') and len(reflection.new_questions) == 0):
            return True, f"Goal {reflection.goal_progress}% complete with no remaining questions"
        
        return False, ""
    
    def run_full_pipeline(
        self,
        run: Run,
        max_steps: int = 10,
        auto_advance: bool = True,
    ) -> list[tuple[Step, ModeOutput]]:
        """
        Run a full pipeline from start to completion.
        
        Args:
            run: The run to execute
            max_steps: Maximum steps to execute
            auto_advance: Whether to automatically advance stages
            
        Returns:
            List of (Step, ModeOutput) tuples for each step
        """
        from app.modes.registry import STAGE_DEFINITIONS
        
        results = []
        consecutive_fallbacks = 0
        
        for _ in range(max_steps):
            # Check if all stage modes have been used - force advance
            if auto_advance and run.current_stage < 5:
                stage_modes = set(STAGE_DEFINITIONS.get(run.current_stage, {}).get("modes", []))
                used_modes = set(step.mode_name for step in run.steps)
                unused_stage_modes = stage_modes - used_modes
                
                if not unused_stage_modes:
                    # All modes for this stage exhausted, advance
                    run.current_stage += 1
                    self.db.commit()
                    consecutive_fallbacks = 0
            
            # Select mode using VOI routing
            mode_name, selection_details = self.select_mode(run)
            
            # Check for repeated fallback to Critical MET
            if mode_name == "Critical MET Mode":
                consecutive_fallbacks += 1
                if consecutive_fallbacks >= 2:
                    # Force stage advancement instead of repeating fallback
                    if run.current_stage < 5:
                        run.current_stage += 1
                        self.db.commit()
                        consecutive_fallbacks = 0
                        mode_name = self.select_mode(run)
            else:
                consecutive_fallbacks = 0
            
            # Execute step
            step, output = self.execute_step(run, mode_name)
            results.append((step, output))
            
            # Check reflection-based termination (NEW)
            # The orchestrator may decide we've achieved the goal
            state = self.state_manager.get_or_create_state(run)
            if state.last_reflection:
                # Reconstruct reflection object from stored dict
                reflection = OrchestratorReflection(
                    key_learnings=state.last_reflection.get('key_learnings', []),
                    questions_answered=state.last_reflection.get('questions_answered', []),
                    new_questions=state.last_reflection.get('new_questions', []),
                    goal_progress=state.last_reflection.get('goal_progress', 0),
                    should_continue=state.last_reflection.get('should_continue', True),
                    recommended_focus=state.last_reflection.get('recommended_focus', ''),
                    reasoning=state.last_reflection.get('reasoning', ''),
                )
                
                should_terminate_reflection, reason = self._should_terminate_from_reflection(reflection)
                if should_terminate_reflection:
                    run.status = "completed"
                    self.db.commit()
                    print(f"Pipeline terminated by reflection: {reason}")
                    break
            
            # Check traditional termination
            should_terminate, condition, explanation = self.check_termination(run, output)
            if should_terminate:
                break
            
            # Try to advance stage based on output content
            if auto_advance:
                self.advance_stage(run, output)
        
        return results
    
    def _call_llm(self, prompt: str, mode_name: str) -> str:
        """Call the LLM with the given prompt."""
        client = get_openai_client()
        
        response = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {
                    "role": "system",
                    "content": f"You are operating as {mode_name}. Follow the instructions precisely.",
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            temperature=settings.openai_temperature,
            max_tokens=4096,
        )
        
        return response.choices[0].message.content or ""
    
    def _build_prior_context(self, run: Run) -> Optional[str]:
        """Build context summary from prior steps."""
        completed_steps = [s for s in run.steps if s.status == "completed"]
        if not completed_steps:
            return None
        
        context_parts = []
        for step in completed_steps[-3:]:  # Last 3 steps
            context_parts.append(f"## {step.mode_name} (Step {step.step_id})")
            
            if step.constraints_locked:
                context_parts.append("Constraints locked:")
                for c in step.constraints_locked:
                    context_parts.append(f"  - {c}")
            
            if step.output_data:
                # Include key sections
                for key in ["reframed_problem", "recommendation", "dominant_strategy"]:
                    if key in step.output_data:
                        context_parts.append(f"{key}: {step.output_data[key][:500]}...")
            
            context_parts.append("")
        
        return "\n".join(context_parts)
    
    def _generate_artifacts(
        self,
        run: Run,
        step: Step,
        mode,
        output: ModeOutput,
    ) -> None:
        """Generate and store artifacts for a step."""
        # Write structured output as JSON
        json_artifact = self.artifact_store.write_artifact(
            run_id=run.run_id,
            step_id=step.step_id,
            artifact_type="output_json",
            content=output.structured_output,
            file_name="output.json",
        )
        
        # Create artifact record
        artifact = Artifact(
            artifact_id=json_artifact["artifact_id"],
            run_id=run.run_id,
            step_id=step.step_id,
            artifact_type="output_json",
            file_path=json_artifact["file_path"],
            file_name=json_artifact["file_name"],
            sha256=json_artifact["sha256"],
        )
        self.db.add(artifact)
        
        # Write human-readable report
        report_artifact = self.artifact_store.write_report(
            run_id=run.run_id,
            step_id=step.step_id,
            mode_name=mode.name,
            output_data=output.structured_output,
            raw_response=output.raw_response,
        )
        
        report = Artifact(
            artifact_id=report_artifact["artifact_id"],
            run_id=run.run_id,
            step_id=step.step_id,
            artifact_type="report",
            file_path=report_artifact["file_path"],
            file_name=report_artifact["file_name"],
            sha256=report_artifact["sha256"],
        )
        self.db.add(report)
        
        # Write handoff document
        handoff_artifact = self.artifact_store.write_handoff(
            run_id=run.run_id,
            step_id=step.step_id,
            mode_name=mode.name,
            key_findings=output.key_findings,
            constraints_locked=output.constraints_to_lock,
            decisions_made=output.decisions_made,
            open_questions=output.open_questions,
            next_mode=output.recommended_next_mode,
        )
        
        handoff = Artifact(
            artifact_id=handoff_artifact["artifact_id"],
            run_id=run.run_id,
            step_id=step.step_id,
            artifact_type="handoff",
            file_path=handoff_artifact["file_path"],
            file_name=handoff_artifact["file_name"],
            sha256=handoff_artifact["sha256"],
        )
        self.db.add(handoff)
    
    def _store_insights(self, run: Run, step: Step, output: ModeOutput) -> None:
        """Extract and store insights from the output."""
        # Store explicitly extracted insights
        for insight_data in output.insights:
            insight = Insight(
                insight_id=f"I-{uuid.uuid4().hex[:12]}",
                run_id=run.run_id,
                step_id=step.step_id,
                kind=insight_data.kind.value,
                statement=insight_data.statement,
                confidence=insight_data.confidence,
                tags=insight_data.tags,
                source_section=insight_data.source_section,
            )
            self.db.add(insight)
        
        # Create edges for constraints
        for constraint in output.constraints_to_lock:
            constraint_insight = Insight(
                insight_id=f"I-{uuid.uuid4().hex[:12]}",
                run_id=run.run_id,
                step_id=step.step_id,
                kind="constraint",
                statement=constraint,
                confidence=1.0,
                tags=["locked"],
            )
            self.db.add(constraint_insight)
        
        # Also extract insights from structured output sections (regex-based)
        self._extract_insights_from_output(run, step, output.structured_output)
        
        # Use LLM extractor for richer entity/relationship extraction
        self._extract_with_llm(run, step, output)
    
    def _extract_insights_from_output(self, run: Run, step: Step, output_data: dict) -> None:
        """
        Extract insights from structured output data.
        
        Looks for common fields that contain valuable insights:
        - reframed_problem -> hypothesis
        - key_assumptions -> hypothesis  
        - risks* -> risk
        - recommendations/actions -> action
        - decisions -> decision
        - executive_synthesis -> finding
        """
        if not output_data or not isinstance(output_data, dict):
            return
        
        # Map output fields to insight kinds
        field_mappings = {
            "reframed_problem": ("hypothesis", 0.8),
            "reframed_problem_statement": ("hypothesis", 0.8),
            "key_assumptions": ("hypothesis", 0.7),
            "risks_and_fragilities": ("risk", 0.8),
            "risks": ("risk", 0.8),
            "risk_assessment": ("risk", 0.8),
            "recommended_actions": ("action", 0.7),
            "recommendations": ("action", 0.7),
            "executive_synthesis": ("finding", 0.9),
            "executive_summary": ("finding", 0.9),
            "contrarian_thesis": ("hypothesis", 0.6),
            "dominant_strategy": ("decision", 0.85),
            "chosen_path": ("decision", 0.85),
            "decision": ("decision", 0.85),
            "blind_spots": ("unknown", 0.7),
            "self_deception_patterns": ("unknown", 0.7),
            "unknown_unknowns": ("unknown", 0.7),
            "frameworks": ("finding", 0.7),
            "second-/third-order_effects": ("risk", 0.7),
        }
        
        for field, (kind, confidence) in field_mappings.items():
            if field in output_data and output_data[field]:
                content = output_data[field]
                
                # Handle different content formats
                if isinstance(content, str) and len(content) > 20:
                    # If it's a multi-line string, split into separate insights
                    lines = [l.strip() for l in content.split('\n') if l.strip() and len(l.strip()) > 20]
                    
                    if len(lines) <= 3:
                        # Store as single insight
                        insight = Insight(
                            insight_id=f"I-{uuid.uuid4().hex[:12]}",
                            run_id=run.run_id,
                            step_id=step.step_id,
                            kind=kind,
                            statement=content[:1000],  # Truncate long content
                            confidence=confidence,
                            tags=[step.mode_name.replace(" Mode", "").lower()],
                            source_section=field,
                        )
                        self.db.add(insight)
                    else:
                        # Store each line as separate insight (for bullet points)
                        for line in lines[:10]:  # Max 10 insights per field
                            # Clean up bullet points
                            clean_line = line.lstrip('- •*').strip()
                            if len(clean_line) > 20:
                                insight = Insight(
                                    insight_id=f"I-{uuid.uuid4().hex[:12]}",
                                    run_id=run.run_id,
                                    step_id=step.step_id,
                                    kind=kind,
                                    statement=clean_line[:500],
                                    confidence=confidence,
                                    tags=[step.mode_name.replace(" Mode", "").lower()],
                                    source_section=field,
                                )
                                self.db.add(insight)
                
                elif isinstance(content, list):
                    for item in content[:10]:
                        if isinstance(item, str) and len(item) > 20:
                            insight = Insight(
                                insight_id=f"I-{uuid.uuid4().hex[:12]}",
                                run_id=run.run_id,
                                step_id=step.step_id,
                                kind=kind,
                                statement=item[:500],
                                confidence=confidence,
                                tags=[step.mode_name.replace(" Mode", "").lower()],
                                source_section=field,
                            )
                            self.db.add(insight)
    
    def _extract_with_llm(self, run: Run, step: Step, output: ModeOutput) -> None:
        """
        Use LLM extractor for rich entity/relationship extraction.
        
        This extracts:
        - Entities (concepts, people, organizations, etc.)
        - Relationships between entities (depends_on, supports, contradicts, etc.)
        - Claims with supporting evidence
        """
        try:
            # Extract using LLM
            result = self.llm_extractor.extract_from_mode_output(
                structured_output=output.structured_output,
                mode_name=step.mode_name,
                raw_response=output.raw_response,
            )
            
            if not result.entities and not result.claims:
                return
            
            # Track entity name -> insight_id mapping for relationship creation
            entity_to_insight: dict[str, str] = {}
            
            # Store entities as insights
            for entity in result.entities:
                insight_id = f"I-{uuid.uuid4().hex[:12]}"
                insight = Insight(
                    insight_id=insight_id,
                    run_id=run.run_id,
                    step_id=step.step_id,
                    kind="entity",
                    statement=f"{entity.name}: {entity.description}",
                    confidence=entity.confidence,
                    tags=[entity.type.value, "llm-extracted", step.mode_name.replace(" Mode", "").lower()],
                    source_section="llm_extraction",
                )
                self.db.add(insight)
                entity_to_insight[entity.name.lower()] = insight_id
            
            # Store claims as insights
            for claim in result.claims:
                insight_id = f"I-{uuid.uuid4().hex[:12]}"
                insight = Insight(
                    insight_id=insight_id,
                    run_id=run.run_id,
                    step_id=step.step_id,
                    kind=claim.kind,
                    statement=claim.statement,
                    confidence=claim.confidence,
                    tags=["llm-extracted", step.mode_name.replace(" Mode", "").lower()],
                    source_section="llm_extraction",
                )
                self.db.add(insight)
                
                # Create edges from supporting entities to this claim
                for entity_name in claim.supporting_entities:
                    entity_key = entity_name.lower()
                    if entity_key in entity_to_insight:
                        edge = Edge(
                            edge_id=f"E-{uuid.uuid4().hex[:12]}",
                            run_id=run.run_id,
                            from_type="insight",
                            from_id=entity_to_insight[entity_key],
                            to_type="insight",
                            to_id=insight_id,
                            relation_type="supports",
                            extra_metadata={"source": "llm_extraction"},
                        )
                        self.db.add(edge)
            
            # Store relationships as edges
            for rel in result.relationships:
                source_key = rel.source_entity.lower()
                target_key = rel.target_entity.lower()
                
                # Only create edge if both entities exist
                if source_key in entity_to_insight and target_key in entity_to_insight:
                    edge = Edge(
                        edge_id=f"E-{uuid.uuid4().hex[:12]}",
                        run_id=run.run_id,
                        from_type="insight",
                        from_id=entity_to_insight[source_key],
                        to_type="insight",
                        to_id=entity_to_insight[target_key],
                        relation_type=rel.relation_type.value,
                        extra_metadata={
                            "description": rel.description,
                            "source": "llm_extraction",
                        },
                    )
                    self.db.add(edge)
            
            print(f"LLM extracted: {len(result.entities)} entities, {len(result.relationships)} relationships, {len(result.claims)} claims")
            
        except Exception as e:
            # Don't fail the pipeline if LLM extraction fails
            print(f"LLM extraction failed (non-fatal): {e}")
    
    def _reflect_on_step(
        self,
        run: Run,
        state: "RunState",
        step: Step,
        output: ModeOutput,
    ) -> OrchestratorReflection:
        """
        Have the orchestrator reflect on what was learned from this step.
        
        This is where the orchestrator "thinks" - reading the output,
        understanding what was learned, and deciding what to explore next.
        
        Args:
            run: The current run
            state: The current run state
            step: The step that just completed
            output: The mode's output
            
        Returns:
            OrchestratorReflection with insights and recommendations
        """
        # region agent log
        try:
            with open("/Users/shailesh/Fun/RAW/.cursor/debug.log", "a") as f:
                import json as _json, time as _time
                f.write(_json.dumps({
                    "sessionId": "debug-session",
                    "runId": run.run_id,
                    "hypothesisId": "H1",
                    "location": "runner.py:_reflect_on_step:start",
                    "message": "enter _reflect_on_step",
                    "data": {"step_id": step.step_id, "mode": step.mode_name},
                    "timestamp": int(_time.time() * 1000)
                }) + "\n")
        except Exception:
            pass
        # endregion
        try:
            reflection_engine = get_reflection_engine()
            steps_completed = len(run.steps)
            
            reflection = reflection_engine.reflect_on_output(
                run_state=state,
                step=step,
                output=output,
                run_objective=run.objective,
                steps_completed=steps_completed,
            )
            
            # Log reflection event
            self.state_manager.log_event(
                run_id=run.run_id,
                event_type=EventType.STATE_UPDATED,
                actor_type="system",
                actor_id="orchestrator_reflection",
                payload={
                    'key_learnings': reflection.key_learnings,
                    'questions_answered_count': len(reflection.questions_answered),
                    'new_questions_count': len(reflection.new_questions),
                    'goal_progress': reflection.goal_progress,
                    'should_continue': reflection.should_continue,
                    'recommended_focus': reflection.recommended_focus,
                    'reasoning': reflection.reasoning,
                },
                step_id=step.step_id,
            )
            
            print(f"Orchestrator reflection: {reflection.goal_progress}% progress, {len(reflection.questions_answered)} questions answered")
            
            return reflection
            
        except Exception as e:
            print(f"Reflection failed (non-fatal): {e}")
            # Return minimal reflection on error
            return OrchestratorReflection(
                key_learnings=["Error during reflection"],
                questions_answered=[],
                new_questions=[],
                goal_progress=0.0,
                should_continue=True,
                recommended_focus="Continue with next mode",
                reasoning=f"Reflection error: {str(e)}",
            )
# endregion

