"""Pipeline Policies - Rules for orchestration."""

from enum import Enum
from typing import Optional
from datetime import datetime

from app.modes.base import ModeOutput


class TerminationCondition(str, Enum):
    """Conditions that can terminate a pipeline."""
    DECISION_LOCKED = "decision_locked"
    SYSTEM_SPECIFIED = "system_specified"
    ARTIFACT_BUILT = "artifact_built"
    MEMO_FINALIZED = "memo_finalized"
    BLOCK_RESOLVED = "block_resolved"
    MAX_STEPS_REACHED = "max_steps_reached"
    USER_TERMINATED = "user_terminated"
    ERROR = "error"
    NONE = "none"


def validate_single_mode_isolation(
    current_mode: Optional[str],
    running_modes: list[str],
) -> tuple[bool, str]:
    """
    Validate that only one mode runs at a time.
    
    Args:
        current_mode: The mode attempting to run
        running_modes: List of currently running mode names
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not running_modes:
        return True, ""
    
    if len(running_modes) > 1:
        return False, f"Multiple modes running simultaneously: {running_modes}. Only one mode may run at a time."
    
    if running_modes[0] != current_mode:
        return False, f"Mode {running_modes[0]} is still running. Complete it before starting {current_mode}."
    
    return True, ""


def check_termination_condition(
    output: ModeOutput,
    current_stage: int,
    step_count: int,
    max_steps: int = 10,
) -> tuple[TerminationCondition, str]:
    """
    Check if the pipeline should terminate.
    
    Args:
        output: The output from the last mode execution
        current_stage: Current pipeline stage
        step_count: Number of steps executed so far
        max_steps: Maximum allowed steps
        
    Returns:
        Tuple of (condition, explanation)
    """
    # Check max steps
    if step_count >= max_steps:
        return TerminationCondition.MAX_STEPS_REACHED, f"Reached maximum of {max_steps} steps"
    
    # Check for locked decision
    if output.decisions_made:
        # Look for decisive language
        decision_text = " ".join(output.decisions_made).lower()
        if any(word in decision_text for word in ["final", "chosen", "decided", "commit", "locked"]):
            return TerminationCondition.DECISION_LOCKED, "A final decision has been locked"
    
    # Check for specified system (stage 4 completion)
    if current_stage == 4:
        structured = output.structured_output
        if "architecture_redesign" in structured or "systems_and_protocols" in structured:
            return TerminationCondition.SYSTEM_SPECIFIED, "System architecture has been specified"
    
    # Check for finalized memo/writing (stage 5 completion)
    if current_stage == 5:
        structured = output.structured_output
        if "revised_draft" in structured or "final_polish" in structured:
            return TerminationCondition.MEMO_FINALIZED, "Writing has been finalized"
    
    # Check for resolved block (stage 3)
    if current_stage == 3:
        if output.constraints_to_lock:
            block_keywords = ["resolved", "broken", "neutralized", "eliminated"]
            constraints_text = " ".join(output.constraints_to_lock).lower()
            if any(kw in constraints_text for kw in block_keywords):
                return TerminationCondition.BLOCK_RESOLVED, "Behavioral block has been resolved"
    
    # No termination condition met
    return TerminationCondition.NONE, ""


def validate_step_input(
    context_dump: str,
    objective: list,
    risk_profile: dict,
) -> tuple[bool, list[str]]:
    """
    Validate that Step 0 requirements are met.
    
    Args:
        context_dump: The user's context
        objective: List of objectives
        risk_profile: Risk profile dict
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Check context
    if not context_dump or len(context_dump.strip()) < 50:
        errors.append("Context dump must be at least 50 characters. Provide more detail about the situation.")
    
    # Check objective
    if not objective:
        errors.append("At least one objective must be specified.")
    
    # Check risk profile
    if not risk_profile:
        errors.append("Risk profile must be specified.")
    else:
        if "stakes" not in risk_profile or not risk_profile["stakes"]:
            errors.append("Risk profile must include 'stakes' (what is at stake).")
        if "failure_definition" not in risk_profile or not risk_profile["failure_definition"]:
            errors.append("Risk profile must include 'failure_definition' (what failure looks like).")
    
    return len(errors) == 0, errors


def can_proceed_to_next_stage(
    current_stage: int,
    output: ModeOutput,
) -> tuple[bool, str]:
    """
    Check if the pipeline can proceed to the next stage.
    
    Args:
        current_stage: Current stage number
        output: Output from the current mode
        
    Returns:
        Tuple of (can_proceed, reason)
    """
    # Stage 1 -> 2: Need problem definition
    if current_stage == 1:
        if output.key_findings or output.structured_output.get("reframed_problem"):
            return True, "Problem has been defined"
        return False, "Need clearer problem definition before proceeding"
    
    # Stage 2 -> 3: Need strategy
    if current_stage == 2:
        if output.decisions_made or output.structured_output.get("dominant_strategy_recommendation"):
            return True, "Strategy has been formulated"
        return False, "Need strategy formulation before proceeding"
    
    # Stage 3 -> 4: Need obstacles addressed
    if current_stage == 3:
        if output.constraints_to_lock or output.structured_output.get("intervention_design"):
            return True, "Obstacles have been addressed"
        return False, "Need to address obstacles before proceeding"
    
    # Stage 4 -> 5: Need system/plan
    if current_stage == 4:
        if output.structured_output.get("tactical_plan") or output.structured_output.get("architecture_redesign"):
            return True, "System/plan has been created"
        return False, "Need execution plan before proceeding"
    
    # Stage 5: Terminal
    if current_stage == 5:
        return False, "Stage 5 is terminal - pipeline complete"
    
    return True, "Proceeding"


class StepConstraints:
    """Constraints that must be respected by subsequent steps."""
    
    def __init__(self):
        self.locked_constraints: list[str] = []
        self.locked_decisions: list[str] = []
        self.open_questions: list[str] = []
        self.timestamp: datetime = datetime.utcnow()
    
    def add_from_output(self, output: ModeOutput) -> None:
        """Add constraints from a mode output."""
        self.locked_constraints.extend(output.constraints_to_lock)
        self.locked_decisions.extend(output.decisions_made)
        self.open_questions = output.open_questions  # Replace, don't extend
        self.timestamp = datetime.utcnow()
    
    def to_context_string(self) -> str:
        """Convert constraints to a context string for the next mode."""
        parts = []
        
        if self.locked_constraints:
            parts.append("LOCKED CONSTRAINTS (must not violate):")
            for c in self.locked_constraints:
                parts.append(f"  - {c}")
        
        if self.locked_decisions:
            parts.append("\nLOCKED DECISIONS (already made):")
            for d in self.locked_decisions:
                parts.append(f"  - {d}")
        
        if self.open_questions:
            parts.append("\nOPEN QUESTIONS (may need addressing):")
            for q in self.open_questions:
                parts.append(f"  - {q}")
        
        return "\n".join(parts)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for storage."""
        return {
            "locked_constraints": self.locked_constraints,
            "locked_decisions": self.locked_decisions,
            "open_questions": self.open_questions,
            "timestamp": self.timestamp.isoformat(),
        }



