"""
Output Validation - Ensures modes produce actionable outputs.

Every mode MUST produce at least ONE of:
- A new constraint (binding)
- A decision (with rationale)
- A ranked list of open questions (with VOI estimates)
- An artifact update (version bump)

Otherwise it's "word soup" and should be flagged.
"""

from dataclasses import dataclass
from typing import Optional

from app.modes.base import ModeOutput


@dataclass
class ValidationResult:
    """Result of output validation."""
    is_valid: bool
    errors: list[str]
    warnings: list[str]
    has_constraint: bool
    has_decision: bool
    has_questions: bool
    has_artifact_update: bool
    actionable_score: float  # 0-1, how actionable the output is


class OutputValidator:
    """
    Validates that mode outputs are actionable, not word soup.
    
    Rules:
    1. Must produce at least ONE of: constraint, decision, ranked questions, artifact
    2. Decisions must have rationale (minimum 50 chars)
    3. Questions should have priority/VOI scores
    4. Constraints should be specific and testable
    5. Key findings should be non-generic
    """
    
    # Minimum requirements
    MIN_RATIONALE_LENGTH = 50
    MIN_QUESTIONS_WITH_PRIORITY = 0.5  # At least half should have priority
    
    # Generic phrase detection
    GENERIC_PHRASES = [
        "it depends",
        "more research needed",
        "consider carefully",
        "various factors",
        "in conclusion",
        "to summarize",
        "as mentioned",
        "going forward",
        "at the end of the day",
    ]
    
    def validate(self, output: ModeOutput) -> ValidationResult:
        """
        Validate a mode output.
        
        Returns:
            ValidationResult with details
        """
        errors = []
        warnings = []
        
        # Check for constraints
        has_constraint = len(output.constraints_to_lock) > 0
        if has_constraint:
            # Validate constraint quality
            for c in output.constraints_to_lock:
                if len(c) < 20:
                    warnings.append(f"Constraint too short: '{c[:30]}...'")
                if self._is_generic(c):
                    warnings.append(f"Constraint seems generic: '{c[:30]}...'")
        
        # Check for decisions
        has_decision = len(output.decisions_made) > 0
        if has_decision:
            for d in output.decisions_made:
                # Handle both string and dict decisions
                if isinstance(d, str):
                    # String decision - just validate length
                    if len(d) < self.MIN_RATIONALE_LENGTH:
                        warnings.append(f"Decision too short: '{d[:30]}...'")
                elif isinstance(d, dict):
                    # Dict decision - validate structure
                    rationale = d.get("rationale", "")
                    if len(rationale) < self.MIN_RATIONALE_LENGTH:
                        errors.append(f"Decision '{d.get('title', 'unknown')[:30]}' lacks sufficient rationale")
                    
                    # Should have alternatives
                    if not d.get("alternatives"):
                        warnings.append(f"Decision '{d.get('title', 'unknown')[:30]}' missing alternatives")
        
        # Check for open questions
        has_questions = len(output.open_questions) > 0
        if has_questions:
            # Check if questions have priority/VOI
            questions_with_priority = sum(
                1 for q in output.open_questions 
                if isinstance(q, dict) and (q.get("priority") or q.get("voi_score"))
            )
            priority_ratio = questions_with_priority / len(output.open_questions)
            
            if priority_ratio < self.MIN_QUESTIONS_WITH_PRIORITY:
                warnings.append("Most questions lack priority/VOI scores")
        
        # Check for artifact updates (in structured output)
        has_artifact_update = self._check_artifact_update(output.structured_output)
        
        # Core validation: must have at least one actionable output
        if not any([has_constraint, has_decision, has_questions, has_artifact_update]):
            errors.append(
                "Mode produced no actionable output. "
                "Must produce at least ONE of: constraint, decision, ranked questions, or artifact update."
            )
        
        # Check key findings quality
        if output.key_findings:
            generic_findings = sum(
                1 for f in output.key_findings 
                if isinstance(f, str) and self._is_generic(f)
            )
            if generic_findings > len(output.key_findings) / 2:
                warnings.append("More than half of key findings seem generic")
        
        # Check insights quality
        for insight in output.insights:
            if len(insight.statement) < 20:
                warnings.append(f"Insight too short: '{insight.statement[:30]}...'")
        
        # Calculate actionable score
        actionable_score = self._calculate_actionable_score(
            output,
            has_constraint,
            has_decision,
            has_questions,
            has_artifact_update,
            len(errors),
            len(warnings),
        )
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            has_constraint=has_constraint,
            has_decision=has_decision,
            has_questions=has_questions,
            has_artifact_update=has_artifact_update,
            actionable_score=actionable_score,
        )
    
    def _is_generic(self, text: str) -> bool:
        """Check if text contains generic phrases."""
        text_lower = text.lower()
        for phrase in self.GENERIC_PHRASES:
            if phrase in text_lower:
                return True
        return False
    
    def _check_artifact_update(self, structured_output: dict) -> bool:
        """Check if output contains artifact update markers."""
        if not structured_output:
            return False
        
        # Look for artifact-related keys
        artifact_keys = [
            "artifact", "document", "report", "spec",
            "update", "revision", "version"
        ]
        
        for key in structured_output.keys():
            for ak in artifact_keys:
                if ak in key.lower():
                    return True
        
        return False
    
    def _calculate_actionable_score(
        self,
        output: ModeOutput,
        has_constraint: bool,
        has_decision: bool,
        has_questions: bool,
        has_artifact_update: bool,
        error_count: int,
        warning_count: int,
    ) -> float:
        """Calculate how actionable the output is (0-1)."""
        score = 0.0
        
        # Base scores for actionable outputs
        if has_constraint:
            score += 0.25
        if has_decision:
            score += 0.30  # Decisions are high value
        if has_questions:
            score += 0.15
        if has_artifact_update:
            score += 0.20
        
        # Bonus for quality
        if output.key_findings and len(output.key_findings) >= 3:
            score += 0.10
        if output.recommended_next_mode:
            score += 0.05
        
        # Penalties
        score -= error_count * 0.15
        score -= warning_count * 0.05
        
        return max(0.0, min(1.0, score))


def validate_mode_output(output: ModeOutput) -> tuple[bool, list[str], list[str]]:
    """
    Convenience function for output validation.
    
    Returns:
        Tuple of (is_valid, errors, warnings)
    """
    validator = OutputValidator()
    result = validator.validate(output)
    return result.is_valid, result.errors, result.warnings


def get_validation_summary(output: ModeOutput) -> dict:
    """
    Get a summary of validation results.
    
    Returns dict with validation details.
    """
    validator = OutputValidator()
    result = validator.validate(output)
    
    return {
        "is_valid": result.is_valid,
        "actionable_score": result.actionable_score,
        "has_constraint": result.has_constraint,
        "has_decision": result.has_decision,
        "has_questions": result.has_questions,
        "has_artifact_update": result.has_artifact_update,
        "errors": result.errors,
        "warnings": result.warnings,
    }

