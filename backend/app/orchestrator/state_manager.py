"""
RunState Manager - The brain of Insight OS.

Maintains the continuously updated state of understanding:
- Problem clarity tracking
- VOI-ranked open questions
- Decision queue management
- Artifact staleness tracking
- Full event audit trail
"""

import uuid
from datetime import datetime
from typing import Optional, Any
from sqlalchemy.orm import Session

from app.storage.models import (
    Run, Step, Insight, Decision, Artifact,
    RunState, Event, Tripwire, Edge
)


class EventType:
    """Event types for the audit log."""
    # Run lifecycle
    RUN_CREATED = "run_created"
    RUN_STARTED = "run_started"
    RUN_COMPLETED = "run_completed"
    RUN_FAILED = "run_failed"
    
    # Mode execution
    MODE_SELECTED = "mode_selected"
    MODE_STARTED = "mode_started"
    MODE_COMPLETED = "mode_completed"
    MODE_FAILED = "mode_failed"
    
    # Insights
    INSIGHT_CREATED = "insight_created"
    INSIGHT_ACCEPTED = "insight_accepted"
    INSIGHT_SUPERSEDED = "insight_superseded"
    
    # Constraints
    CONSTRAINT_LOCKED = "constraint_locked"
    CONSTRAINT_VIOLATED = "constraint_violated"
    
    # Decisions
    DECISION_CREATED = "decision_created"
    DECISION_LOCKED = "decision_locked"
    DECISION_REVISED = "decision_revised"
    
    # Questions
    QUESTION_ADDED = "question_added"
    QUESTION_RESOLVED = "question_resolved"
    QUESTION_REPRIORITIZED = "question_reprioritized"
    
    # Artifacts
    ARTIFACT_CREATED = "artifact_created"
    ARTIFACT_UPDATED = "artifact_updated"
    ARTIFACT_STALE = "artifact_stale"
    
    # State
    STATE_UPDATED = "state_updated"
    PROBLEM_CLARIFIED = "problem_clarified"
    TERMINATION_CHECK = "termination_check"
    
    # Tripwires
    TRIPWIRE_CREATED = "tripwire_created"
    TRIPWIRE_TRIGGERED = "tripwire_triggered"


class RunStateManager:
    """
    Manages the RunState for a pipeline run.
    
    Provides methods to:
    - Initialize and update state
    - Log events
    - Calculate VOI for questions
    - Track problem clarity
    - Monitor artifact staleness
    - Check termination conditions
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def get_or_create_state(self, run: Run) -> RunState:
        """Get existing state or create new one."""
        if run.state:
            return run.state
        
        state = RunState(
            state_id=f"RS-{uuid.uuid4().hex[:12]}",
            run_id=run.run_id,
            current_problem_statement=run.context_dump[:500] if run.context_dump else "",
            problem_clarity_score=0.3,  # Initial low clarity
            binding_constraints=[],
            open_questions=[],
            decision_queue=[],
            artifact_staleness={},
            deliverables_status={},
            termination_ready=False,
            uncertainty_log=[],
            key_findings=[],
            unknown_unknowns=[],
        )
        
        self.db.add(state)
        self.db.commit()
        self.db.refresh(state)
        
        # Log creation event
        self.log_event(
            run_id=run.run_id,
            event_type=EventType.RUN_CREATED,
            actor_type="system",
            actor_id="orchestrator",
            payload={"initial_clarity": 0.3},
        )
        
        return state
    
    def log_event(
        self,
        run_id: str,
        event_type: str,
        actor_type: str,
        actor_id: str,
        payload: dict = None,
        step_id: str = None,
        insight_id: str = None,
        decision_id: str = None,
        parent_event_id: str = None,
    ) -> Event:
        """Log an event to the audit trail."""
        event = Event(
            event_id=f"E-{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            timestamp=datetime.utcnow(),
            event_type=event_type,
            actor_type=actor_type,
            actor_id=actor_id,
            payload=payload or {},
            step_id=step_id,
            insight_id=insight_id,
            decision_id=decision_id,
            parent_event_id=parent_event_id,
        )
        
        self.db.add(event)
        self.db.commit()
        
        return event
    
    def update_problem_statement(
        self,
        state: RunState,
        new_statement: str,
        clarity_score: float,
        source_step_id: str = None,
    ) -> None:
        """Update the current best problem statement."""
        old_statement = state.current_problem_statement
        old_clarity = state.problem_clarity_score
        
        state.current_problem_statement = new_statement
        state.problem_clarity_score = min(1.0, max(0.0, clarity_score))
        state.version += 1
        
        self.db.commit()
        
        self.log_event(
            run_id=state.run_id,
            event_type=EventType.PROBLEM_CLARIFIED,
            actor_type="mode" if source_step_id else "system",
            actor_id=source_step_id or "orchestrator",
            payload={
                "old_statement": old_statement[:200],
                "new_statement": new_statement[:200],
                "old_clarity": old_clarity,
                "new_clarity": clarity_score,
                "clarity_delta": clarity_score - old_clarity,
            },
            step_id=source_step_id,
        )
    
    def add_binding_constraint(
        self,
        state: RunState,
        statement: str,
        source_insight_id: str,
        confidence: float = 1.0,
        step_id: str = None,
    ) -> None:
        """Add a new binding constraint."""
        constraint = {
            "statement": statement,
            "source_insight_id": source_insight_id,
            "locked_at": datetime.utcnow().isoformat(),
            "confidence": confidence,
        }
        
        # Check for duplicates
        existing = [c for c in state.binding_constraints if c["statement"] == statement]
        if existing:
            return  # Already exists
        
        state.binding_constraints = state.binding_constraints + [constraint]
        state.version += 1
        
        self.db.commit()
        
        self.log_event(
            run_id=state.run_id,
            event_type=EventType.CONSTRAINT_LOCKED,
            actor_type="mode" if step_id else "system",
            actor_id=step_id or "orchestrator",
            payload={"constraint": statement, "confidence": confidence},
            step_id=step_id,
            insight_id=source_insight_id,
        )
        
        # Mark dependent artifacts as potentially stale
        self._check_artifact_staleness(state, source_insight_id)
    
    def add_open_question(
        self,
        state: RunState,
        question: str,
        voi_score: float = 0.5,
        blocking_decisions: list[str] = None,
        source_step_id: str = None,
        kind: str = "unknown",
    ) -> None:
        """Add a new open question with VOI ranking."""
        q = {
            "question": question,
            "voi_score": min(1.0, max(0.0, voi_score)),
            "blocking_decisions": blocking_decisions or [],
            "source_step_id": source_step_id,
            "kind": kind,
            "added_at": datetime.utcnow().isoformat(),
            "resolved": False,
        }
        
        # Add and re-sort by VOI
        questions = state.open_questions + [q]
        questions.sort(key=lambda x: x["voi_score"], reverse=True)
        state.open_questions = questions
        state.version += 1
        
        self.db.commit()
        
        self.log_event(
            run_id=state.run_id,
            event_type=EventType.QUESTION_ADDED,
            actor_type="mode" if source_step_id else "system",
            actor_id=source_step_id or "orchestrator",
            payload={"question": question, "voi_score": voi_score, "kind": kind},
            step_id=source_step_id,
        )
    
    def resolve_question(
        self,
        state: RunState,
        question: str,
        resolution: str,
        resolved_by_step_id: str = None,
    ) -> None:
        """Mark a question as resolved."""
        questions = state.open_questions or []
        for q in questions:
            if isinstance(q, dict) and q.get("question") == question and not q.get("resolved"):
                q["resolved"] = True
                q["resolution"] = resolution
                q["resolved_at"] = datetime.utcnow().isoformat()
                q["resolved_by"] = resolved_by_step_id
                break
        
        # Remove resolved questions from active list
        state.open_questions = [q for q in questions if isinstance(q, dict) and not q.get("resolved")]
        state.version += 1
        
        self.db.commit()
        
        self.log_event(
            run_id=state.run_id,
            event_type=EventType.QUESTION_RESOLVED,
            actor_type="mode" if resolved_by_step_id else "system",
            actor_id=resolved_by_step_id or "orchestrator",
            payload={"question": question, "resolution": resolution[:200]},
            step_id=resolved_by_step_id,
        )
    
    def add_to_decision_queue(
        self,
        state: RunState,
        question: str,
        urgency: float = 0.5,
        options: list[str] = None,
        dependencies: list[str] = None,
        blocking: bool = False,
    ) -> None:
        """Add a decision to the queue."""
        decision = {
            "question": question,
            "urgency": min(1.0, max(0.0, urgency)),
            "options": options or [],
            "dependencies": dependencies or [],
            "blocking": blocking,
            "added_at": datetime.utcnow().isoformat(),
        }
        
        # Add and sort by urgency
        existing_queue = state.decision_queue or []
        queue = [d for d in existing_queue if isinstance(d, dict)] + [decision]
        queue.sort(key=lambda x: (x.get("blocking", False), x.get("urgency", 0.5)), reverse=True)
        state.decision_queue = queue
        state.version += 1
        
        self.db.commit()
    
    def remove_from_decision_queue(
        self,
        state: RunState,
        question: str,
        decision_id: str = None,
    ) -> None:
        """Remove a decision from the queue (when made)."""
        state.decision_queue = [
            d for d in state.decision_queue 
            if d["question"] != question
        ]
        state.version += 1
        
        self.db.commit()
        
        if decision_id:
            self.log_event(
                run_id=state.run_id,
                event_type=EventType.DECISION_LOCKED,
                actor_type="system",
                actor_id="orchestrator",
                payload={"question": question},
                decision_id=decision_id,
            )
    
    def add_key_finding(
        self,
        state: RunState,
        finding: str,
        source_step_id: str,
        confidence: float = 0.8,
    ) -> None:
        """Add a key finding to the summary."""
        f = {
            "finding": finding,
            "source_step_id": source_step_id,
            "confidence": confidence,
            "added_at": datetime.utcnow().isoformat(),
        }
        
        state.key_findings = state.key_findings + [f]
        state.version += 1
        
        self.db.commit()
    
    def flag_unknown_unknown(
        self,
        state: RunState,
        description: str,
        source_step_id: str = None,
    ) -> None:
        """Flag an unknown unknown for attention."""
        uu = {
            "description": description,
            "source_step_id": source_step_id,
            "flagged_at": datetime.utcnow().isoformat(),
            "addressed": False,
        }
        
        state.unknown_unknowns = state.unknown_unknowns + [uu]
        state.version += 1
        
        self.db.commit()
    
    def log_uncertainty_reduction(
        self,
        state: RunState,
        mode_name: str,
        uncertainty_before: float,
        uncertainty_after: float,
        step_id: str,
    ) -> None:
        """Log uncertainty reduction for VOI calculations."""
        entry = {
            "mode": mode_name,
            "step_id": step_id,
            "timestamp": datetime.utcnow().isoformat(),
            "uncertainty_before": uncertainty_before,
            "uncertainty_after": uncertainty_after,
            "delta": uncertainty_before - uncertainty_after,
        }
        
        state.uncertainty_log = state.uncertainty_log + [entry]
        state.version += 1
        
        self.db.commit()
    
    def mark_artifact_stale(
        self,
        state: RunState,
        artifact_id: str,
        reason: str,
    ) -> None:
        """Mark an artifact as stale."""
        staleness = state.artifact_staleness.copy()
        staleness[artifact_id] = {
            "stale": True,
            "reason": reason,
            "marked_at": datetime.utcnow().isoformat(),
        }
        state.artifact_staleness = staleness
        state.version += 1
        
        self.db.commit()
        
        self.log_event(
            run_id=state.run_id,
            event_type=EventType.ARTIFACT_STALE,
            actor_type="system",
            actor_id="orchestrator",
            payload={"artifact_id": artifact_id, "reason": reason},
        )
    
    def update_deliverable_status(
        self,
        state: RunState,
        deliverable_name: str,
        status: str,  # pending, draft, final
    ) -> None:
        """Update the status of a deliverable."""
        deliverables = state.deliverables_status.copy()
        deliverables[deliverable_name] = status
        state.deliverables_status = deliverables
        state.version += 1
        
        self.db.commit()
    
    def check_termination(self, state: RunState, run: Run) -> tuple[bool, str]:
        """
        Check if the run should terminate.
        
        Termination conditions:
        1. All key deliverables are "final"
        2. Decision queue is empty and no blocking questions
        3. Problem clarity is high and no unknown unknowns unaddressed
        """
        reasons = []
        
        # Check deliverables
        deliverables = state.deliverables_status
        if deliverables:
            all_final = all(s == "final" for s in deliverables.values())
            if all_final:
                reasons.append("All deliverables finalized")
        
        # Check decision queue
        if not state.decision_queue:
            open_questions = state.open_questions or []
            blocking_questions = [
                q for q in open_questions 
                if isinstance(q, dict) and q.get("blocking") and not q.get("resolved")
            ]
            if not blocking_questions:
                reasons.append("No pending decisions or blocking questions")
        
        # Check clarity and unknowns
        if (state.problem_clarity_score or 0) >= 0.8:
            unknown_unknowns = state.unknown_unknowns or []
            unaddressed_uu = [u for u in unknown_unknowns if isinstance(u, dict) and not u.get("addressed")]
            if not unaddressed_uu:
                reasons.append("High clarity, no unaddressed unknowns")
        
        # Determine termination
        should_terminate = len(reasons) >= 2  # At least 2 conditions met
        
        if should_terminate:
            state.termination_ready = True
            state.termination_reason = "; ".join(reasons)
            self.db.commit()
            
            self.log_event(
                run_id=state.run_id,
                event_type=EventType.TERMINATION_CHECK,
                actor_type="system",
                actor_id="orchestrator",
                payload={
                    "ready": True,
                    "reasons": reasons,
                },
            )
        
        return should_terminate, "; ".join(reasons) if reasons else "Not ready"
    
    def _check_artifact_staleness(
        self,
        state: RunState,
        changed_insight_id: str,
    ) -> None:
        """Check if any artifacts depend on a changed insight."""
        # Find artifacts that might depend on this insight
        artifacts = self.db.query(Artifact).filter(
            Artifact.run_id == state.run_id
        ).all()
        
        # Check edges for dependencies
        edges = self.db.query(Edge).filter(
            Edge.run_id == state.run_id,
            Edge.to_id == changed_insight_id,
        ).all()
        
        dependent_artifact_ids = set()
        for edge in edges:
            if edge.from_type == "artifact":
                dependent_artifact_ids.add(edge.from_id)
        
        for artifact_id in dependent_artifact_ids:
            self.mark_artifact_stale(
                state,
                artifact_id,
                f"Depends on changed insight {changed_insight_id}",
            )
    
    def get_state_summary(self, state: RunState) -> dict:
        """Get a summary of the current run state."""
        # Safely access state fields with defaults
        binding_constraints = state.binding_constraints or []
        open_questions = state.open_questions or []
        decision_queue = state.decision_queue or []
        key_findings = state.key_findings or []
        unknown_unknowns = state.unknown_unknowns or []
        artifact_staleness = state.artifact_staleness or {}
        problem_statement = state.current_problem_statement or ""
        
        return {
            "run_id": state.run_id,
            "problem_clarity": state.problem_clarity_score or 0.0,
            "problem_statement": problem_statement[:300] if problem_statement else "",
            "binding_constraints_count": len(binding_constraints),
            "open_questions_count": len(open_questions),
            "top_questions": [
                {"question": q.get("question", str(q)), "voi": q.get("voi_score", 0.5)}
                for q in open_questions[:3]
                if isinstance(q, dict)
            ],
            "decision_queue_count": len(decision_queue),
            "blocking_decisions": [
                d.get("question", str(d)) for d in decision_queue 
                if isinstance(d, dict) and d.get("blocking")
            ],
            "key_findings_count": len(key_findings),
            "unknown_unknowns_count": len([
                u for u in unknown_unknowns 
                if isinstance(u, dict) and not u.get("addressed")
            ]),
            "stale_artifacts_count": len([
                a for a, v in artifact_staleness.items() 
                if isinstance(v, dict) and v.get("stale")
            ]),
            "termination_ready": state.termination_ready or False,
            "termination_reason": state.termination_reason,
            "version": state.version or 1,
        }
    
    def update_state_from_step(
        self,
        state: RunState,
        step: Step,
        output_data: dict,
    ) -> None:
        """
        Update state based on a completed step's output.
        
        Extracts:
        - Constraints to lock
        - Questions to add/resolve
        - Findings to record
        - Problem statement updates
        - Decisions made
        """
        step_id = step.step_id
        
        # Ensure output_data is a dict
        if output_data is None:
            output_data = {}
        if not isinstance(output_data, dict):
            # Try to handle if it's a string (shouldn't happen but safety first)
            output_data = {}
        
        # Extract problem reframing
        if "reframed_problem" in output_data:
            new_statement = output_data["reframed_problem"]
            # Calculate clarity based on structure
            clarity = self._estimate_clarity(new_statement)
            if clarity > state.problem_clarity_score:
                self.update_problem_statement(state, new_statement, clarity, step_id)
        
        # Extract constraints
        constraints = output_data.get("constraints", [])
        for c in constraints:
            if isinstance(c, str):
                # Create an insight for this constraint
                insight_id = f"I-{uuid.uuid4().hex[:12]}"
                self.add_binding_constraint(state, c, insight_id, 1.0, step_id)
            elif isinstance(c, dict):
                self.add_binding_constraint(
                    state, 
                    c.get("statement", str(c)), 
                    c.get("source_insight_id", f"I-{uuid.uuid4().hex[:12]}"),
                    c.get("confidence", 1.0),
                    step_id,
                )
        
        # Extract open questions
        questions = output_data.get("open_questions", [])
        for q in questions:
            if isinstance(q, str):
                self.add_open_question(state, q, 0.5, [], step_id)
            elif isinstance(q, dict):
                self.add_open_question(
                    state,
                    q.get("question", str(q)),
                    q.get("voi_score", q.get("priority", 0.5)),
                    q.get("blocking_decisions", []),
                    step_id,
                    q.get("kind", "unknown"),
                )
        
        # Extract key findings
        findings = output_data.get("key_findings", output_data.get("findings", []))
        for f in findings:
            if isinstance(f, str):
                self.add_key_finding(state, f, step_id)
            elif isinstance(f, dict):
                self.add_key_finding(
                    state,
                    f.get("finding", str(f)),
                    step_id,
                    f.get("confidence", 0.8),
                )
        
        # Extract unknown unknowns
        unknowns = output_data.get("unknown_unknowns", output_data.get("blind_spots", []))
        for u in unknowns:
            if isinstance(u, str):
                self.flag_unknown_unknown(state, u, step_id)
            elif isinstance(u, dict):
                self.flag_unknown_unknown(state, u.get("description", str(u)), step_id)
        
        # Log uncertainty reduction
        uncertainty_before = 1.0 - state.problem_clarity_score
        uncertainty_after = self._estimate_uncertainty(state)
        self.log_uncertainty_reduction(
            state,
            step.mode_name,
            uncertainty_before,
            uncertainty_after,
            step_id,
        )
        
        self.log_event(
            run_id=state.run_id,
            event_type=EventType.STATE_UPDATED,
            actor_type="mode",
            actor_id=step.mode_name,
            payload=self.get_state_summary(state),
            step_id=step_id,
        )
    
    def update_state_from_reflection(
        self,
        state: RunState,
        reflection: Any,  # OrchestratorReflection object
        step_id: Optional[str] = None,
    ) -> None:
        """
        Update state based on orchestrator's reflection.
        
        This is where the orchestrator's "thinking" gets incorporated into state:
        - Marks questions as resolved
        - Adds new questions discovered
        - Updates goal progress
        - Stores reflection for VOI router
        """
        # Update goal progress
        if hasattr(reflection, 'goal_progress'):
            state.goal_progress = reflection.goal_progress
        
        # Process questions answered
        if hasattr(reflection, 'questions_answered') and reflection.questions_answered:
            current_open = state.open_questions or []
            resolved = state.resolved_questions or []
            
            for answered in reflection.questions_answered:
                if not isinstance(answered, dict):
                    continue
                
                question_text = answered.get('question', '')
                answer_text = answered.get('answer', '')
                status = answered.get('status', 'fully_answered')
                
                # Find and remove from open questions
                for i, q in enumerate(current_open):
                    q_statement = q if isinstance(q, str) else q.get('statement', q.get('question', ''))
                    
                    # Check if this question matches (fuzzy match on first 50 chars)
                    if q_statement[:50].lower() in question_text[:50].lower() or question_text[:50].lower() in q_statement[:50].lower():
                        # Move to resolved
                        resolved.append({
                            'question': q_statement,
                            'answer': answer_text,
                            'resolved_at_step': step_id,
                            'status': status,
                        })
                        # Remove from open only if fully answered
                        if status == 'fully_answered':
                            current_open.pop(i)
                        break
                else:
                    # Question not found in open list, but answered anyway - add to resolved
                    resolved.append({
                        'question': question_text,
                        'answer': answer_text,
                        'resolved_at_step': step_id,
                        'status': status,
                    })
            
            state.open_questions = current_open
            state.resolved_questions = resolved
        
        # Add new questions discovered
        if hasattr(reflection, 'new_questions') and reflection.new_questions:
            for new_q in reflection.new_questions:
                if isinstance(new_q, str) and new_q:
                    # Check if question already exists
                    existing = False
                    for q in (state.open_questions or []):
                        q_statement = q if isinstance(q, str) else q.get('statement', q.get('question', ''))
                        if new_q[:50].lower() in q_statement[:50].lower():
                            existing = True
                            break
                    
                    if not existing:
                        self.add_open_question(state, new_q, 0.6, [], step_id, kind="reflection")
        
        # Store key learnings as key findings
        if hasattr(reflection, 'key_learnings') and reflection.key_learnings:
            for learning in reflection.key_learnings[:5]:  # Limit to top 5
                if isinstance(learning, str) and learning:
                    self.add_key_finding(state, learning, step_id, confidence=0.8)
        
        # Update problem clarity based on progress
        if hasattr(reflection, 'goal_progress') and reflection.goal_progress > 0:
            # Progress implies understanding
            estimated_clarity = min(0.9, 0.3 + (reflection.goal_progress / 100) * 0.6)
            if estimated_clarity > state.problem_clarity_score:
                state.problem_clarity_score = estimated_clarity
        
        # Store the full reflection for VOI router to use
        if hasattr(reflection, 'to_dict'):
            state.last_reflection = reflection.to_dict()
        else:
            state.last_reflection = {
                'goal_progress': getattr(reflection, 'goal_progress', 0),
                'should_continue': getattr(reflection, 'should_continue', True),
                'recommended_focus': getattr(reflection, 'recommended_focus', ''),
                'reasoning': getattr(reflection, 'reasoning', ''),
            }
        
        # Log reflection event
        self.log_event(
            run_id=state.run_id,
            event_type=EventType.STATE_UPDATED,
            actor_type="system",
            actor_id="orchestrator",
            payload={
                'event_subtype': 'reflection',
                'goal_progress': state.goal_progress,
                'questions_answered': len(reflection.questions_answered) if hasattr(reflection, 'questions_answered') else 0,
                'new_questions': len(reflection.new_questions) if hasattr(reflection, 'new_questions') else 0,
                'should_continue': getattr(reflection, 'should_continue', True),
                'reasoning': getattr(reflection, 'reasoning', ''),
            },
            step_id=step_id,
        )
        
        self.db.commit()
    
    def _estimate_clarity(self, problem_statement: str) -> float:
        """Estimate problem clarity from statement quality."""
        score = 0.3  # Base
        
        # Length bonus (up to a point)
        if len(problem_statement) > 100:
            score += 0.1
        if len(problem_statement) > 300:
            score += 0.1
        
        # Structure indicators
        clarity_markers = [
            "specifically", "measurable", "because", "in order to",
            "success means", "failure means", "constraint", "must",
            "deadline", "budget", "stakeholder", "priority"
        ]
        for marker in clarity_markers:
            if marker.lower() in problem_statement.lower():
                score += 0.05
        
        return min(0.95, score)
    
    def _estimate_uncertainty(self, state: RunState) -> float:
        """Estimate current uncertainty level."""
        uncertainty = 1.0
        
        # Clarity reduces uncertainty
        uncertainty -= state.problem_clarity_score * 0.3
        
        # Constraints reduce uncertainty
        binding_constraints = state.binding_constraints or []
        constraint_factor = min(0.2, len(binding_constraints) * 0.03)
        uncertainty -= constraint_factor
        
        # Unresolved questions increase uncertainty
        open_questions = state.open_questions or []
        question_factor = min(0.3, len(open_questions) * 0.05)
        uncertainty += question_factor
        
        # Unknown unknowns increase uncertainty
        unknown_unknowns = state.unknown_unknowns or []
        uu_count = len([u for u in unknown_unknowns if isinstance(u, dict) and not u.get("addressed")])
        uncertainty += min(0.2, uu_count * 0.1)
        
        return max(0.1, min(1.0, uncertainty))

