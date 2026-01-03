"""Base mode class and common schemas for all cognitive modes."""

from abc import ABC, abstractmethod
from typing import Optional, Any
from pydantic import BaseModel, Field
from enum import Enum


class ObjectiveType(str, Enum):
    """Types of objectives a user can have."""
    DECIDE = "Decide"
    EXPLORE = "Explore"
    BUILD_PRODUCT = "BuildProduct"
    DESIGN_SYSTEM = "DesignSystem"
    NEGOTIATE = "Negotiate"
    RESOLVE_BLOCK = "ResolveBlock"
    PREPARE_MEETING = "PrepareMeeting"
    WRITE_HIGH_STAKES = "WriteHighStakes"
    EXECUTE = "Execute"
    ANALYZE_TECH = "AnalyzeTech"
    UNDERSTAND_BEHAVIOR = "UnderstandBehavior"


class InsightKind(str, Enum):
    """Types of insights that can be extracted."""
    DECISION = "decision"
    CONSTRAINT = "constraint"
    HYPOTHESIS = "hypothesis"
    RISK = "risk"
    UNKNOWN = "unknown"
    ACTION = "action"
    FINDING = "finding"


class ModeInput(BaseModel):
    """Base input schema for all modes."""
    
    context_dump: str = Field(
        ...,
        min_length=50,
        description="Raw context about the situation"
    )
    objective: list[ObjectiveType] = Field(
        ...,
        min_length=1,
        description="What the user is trying to accomplish"
    )
    risk_profile: dict = Field(
        ...,
        description="Stakes and failure definition"
    )
    prior_constraints: list[str] = Field(
        default_factory=list,
        description="Constraints locked by previous modes"
    )
    prior_context: Optional[str] = Field(
        default=None,
        description="Summary of prior mode outputs"
    )
    user_query: Optional[str] = Field(
        default=None,
        description="Specific question or request"
    )


class ExtractedInsight(BaseModel):
    """An insight extracted from mode output."""
    
    kind: InsightKind
    statement: str
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    source_section: Optional[str] = None
    tags: list[str] = Field(default_factory=list)


class ModeOutput(BaseModel):
    """Base output schema for all modes."""
    
    # These are common to all modes - specific modes extend this
    raw_response: str = Field(..., description="Full LLM response")
    structured_output: dict = Field(default_factory=dict, description="Parsed structured output")
    
    # Handoff fields
    key_findings: list[str] = Field(default_factory=list)
    constraints_to_lock: list[str] = Field(default_factory=list)
    decisions_made: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    recommended_next_mode: Optional[str] = None
    
    # Extracted insights
    insights: list[ExtractedInsight] = Field(default_factory=list)


class BaseMode(ABC):
    """
    Abstract base class for all cognitive modes.
    
    Each mode defines:
    - name: The display name of the mode
    - description: What the mode does
    - identity: The persona/metaphor
    - use_when: Trigger conditions
    - stage: Which stage(s) this mode belongs to
    - prompt_template: The full system prompt
    - output_sections: Expected sections in output
    """
    
    name: str
    description: str
    identity: str
    use_when: list[str]
    stages: list[int]  # Which pipeline stages this mode can be used in (1-5)
    
    # Style configuration
    tone: str = "Direct"
    harshness: str = "Moderate"
    creativity_vs_rigor: str = "Balanced"
    
    @property
    @abstractmethod
    def prompt_template(self) -> str:
        """Return the full system prompt for this mode."""
        pass
    
    @property
    @abstractmethod
    def output_sections(self) -> list[str]:
        """Return the expected output sections for this mode."""
        pass
    
    @property
    def negative_constraints(self) -> list[str]:
        """Return what this mode must NOT do."""
        return []
    
    def build_prompt(self, input_data: ModeInput) -> str:
        """Build the full prompt including context."""
        
        # Start with system prompt
        prompt_parts = [self.prompt_template]
        
        # Add user context
        prompt_parts.append("\n\n---\n\n## USER INPUT\n")
        prompt_parts.append(f"### Context:\n{input_data.context_dump}\n")
        prompt_parts.append(f"\n### Objective:\n{', '.join([o.value for o in input_data.objective])}\n")
        prompt_parts.append(f"\n### Risk Profile:\n")
        prompt_parts.append(f"- Stakes: {input_data.risk_profile.get('stakes', [])}\n")
        prompt_parts.append(f"- Failure Definition: {input_data.risk_profile.get('failure_definition', 'Not specified')}\n")
        
        if input_data.prior_constraints:
            prompt_parts.append(f"\n### Prior Constraints (LOCKED - Do not violate):\n")
            for c in input_data.prior_constraints:
                prompt_parts.append(f"- {c}\n")
        
        if input_data.prior_context:
            prompt_parts.append(f"\n### Prior Context (from previous modes):\n{input_data.prior_context}\n")
        
        if input_data.user_query:
            prompt_parts.append(f"\n### Specific Query:\n{input_data.user_query}\n")
        
        # Add output format reminder
        prompt_parts.append("\n---\n\n## OUTPUT REQUIREMENTS\n")
        prompt_parts.append("Structure your response with these sections:\n")
        for i, section in enumerate(self.output_sections, 1):
            prompt_parts.append(f"{i}. {section}\n")
        
        return "".join(prompt_parts)
    
    def parse_output(self, raw_response: str) -> ModeOutput:
        """
        Parse the raw LLM response into structured output.
        
        This base implementation does basic section extraction.
        Modes can override for more specific parsing.
        """
        structured = {}
        current_section = None
        current_content = []
        
        for line in raw_response.split("\n"):
            # Check if this is a section header
            stripped = line.strip()
            is_header = False
            
            # Check numbered sections (1. Section Name, 2. Section Name)
            for i, section in enumerate(self.output_sections, 1):
                if stripped.startswith(f"{i}.") or stripped.startswith(f"## {i}."):
                    if current_section and current_content:
                        structured[current_section] = "\n".join(current_content).strip()
                    current_section = section.lower().replace(" ", "_").replace("&", "and")
                    current_content = []
                    is_header = True
                    break
                # Also check for markdown headers
                section_lower = section.lower()
                if stripped.lower().startswith(f"## {section_lower}") or stripped.lower().startswith(f"### {section_lower}"):
                    if current_section and current_content:
                        structured[current_section] = "\n".join(current_content).strip()
                    current_section = section.lower().replace(" ", "_").replace("&", "and")
                    current_content = []
                    is_header = True
                    break
            
            if not is_header and current_section:
                current_content.append(line)
        
        # Don't forget the last section
        if current_section and current_content:
            structured[current_section] = "\n".join(current_content).strip()
        
        # Extract insights (basic implementation)
        insights = self._extract_insights(structured, raw_response)
        
        # Extract handoff fields
        key_findings = self._extract_list_items(structured, ["key_findings", "findings", "reframed_problem"])
        constraints = self._extract_list_items(structured, ["constraints_to_lock", "constraints", "hard_constraints"])
        decisions = self._extract_list_items(structured, ["decisions_made", "decisions", "recommendation"])
        questions = self._extract_list_items(structured, ["open_questions", "questions", "unknowns"])
        next_mode = structured.get("recommended_next_mode", structured.get("next_mode"))
        
        return ModeOutput(
            raw_response=raw_response,
            structured_output=structured,
            key_findings=key_findings,
            constraints_to_lock=constraints,
            decisions_made=decisions,
            open_questions=questions,
            recommended_next_mode=next_mode,
            insights=insights,
        )
    
    def _extract_insights(self, structured: dict, raw_response: str) -> list[ExtractedInsight]:
        """Extract atomic insights from the output."""
        insights = []
        
        # Look for decisions
        for key in ["recommendation", "hard_recommendation", "dominant_option", "decisions_made"]:
            if key in structured:
                content = structured[key]
                if content:
                    insights.append(ExtractedInsight(
                        kind=InsightKind.DECISION,
                        statement=content[:500] if isinstance(content, str) else str(content)[:500],
                        source_section=key,
                    ))
        
        # Look for constraints
        for key in ["constraints", "constraints_to_lock", "hard_constraints", "non_negotiable_truths"]:
            if key in structured:
                content = structured[key]
                if isinstance(content, str):
                    for line in content.split("\n"):
                        line = line.strip("- ").strip()
                        if line:
                            insights.append(ExtractedInsight(
                                kind=InsightKind.CONSTRAINT,
                                statement=line,
                                source_section=key,
                            ))
        
        # Look for risks
        for key in ["risks", "risk_analysis", "failure_modes"]:
            if key in structured:
                content = structured[key]
                if isinstance(content, str):
                    for line in content.split("\n"):
                        line = line.strip("- ").strip()
                        if line:
                            insights.append(ExtractedInsight(
                                kind=InsightKind.RISK,
                                statement=line,
                                source_section=key,
                            ))
        
        # Look for unknowns
        for key in ["unknowns", "open_questions", "key_unknowns"]:
            if key in structured:
                content = structured[key]
                if isinstance(content, str):
                    for line in content.split("\n"):
                        line = line.strip("- ").strip()
                        if line:
                            insights.append(ExtractedInsight(
                                kind=InsightKind.UNKNOWN,
                                statement=line,
                                source_section=key,
                            ))
        
        return insights
    
    def _extract_list_items(self, structured: dict, keys: list[str]) -> list[str]:
        """Extract list items from structured output."""
        items = []
        for key in keys:
            if key in structured:
                content = structured[key]
                if isinstance(content, str):
                    for line in content.split("\n"):
                        line = line.strip("- ").strip()
                        if line and not line.startswith("#"):
                            items.append(line)
                elif isinstance(content, list):
                    items.extend([str(item) for item in content])
        return items
    
    def validate_output(self, output: ModeOutput) -> list[str]:
        """
        Validate the output meets mode requirements.
        
        Returns list of validation errors (empty if valid).
        """
        errors = []
        
        # Check that we have some structured output
        if not output.structured_output:
            errors.append("No structured output was parsed from response")
        
        # Check for minimum sections
        expected_sections = [s.lower().replace(" ", "_").replace("&", "and") 
                          for s in self.output_sections[:3]]  # At least first 3
        missing = [s for s in expected_sections if s not in output.structured_output]
        if missing:
            errors.append(f"Missing expected sections: {missing}")
        
        return errors



