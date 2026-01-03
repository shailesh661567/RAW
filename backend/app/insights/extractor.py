"""Insight Extractor - Extract atomic insights from mode outputs."""

import re
from typing import Optional

from app.modes.base import ExtractedInsight, InsightKind, ModeOutput


class InsightExtractor:
    """
    Extracts atomic insights from mode outputs.
    
    Insights are categorized as:
    - decisions: Choices made
    - constraints: Rules/limits locked
    - hypotheses: Theories proposed
    - risks: Dangers identified
    - unknowns: Knowledge gaps
    - actions: Recommended actions
    - findings: Key discoveries
    """
    
    # Patterns for detecting insight types
    DECISION_PATTERNS = [
        r"(?:recommend|choose|decision|selected|picked|go with|opted for)\s*[:\-]?\s*(.+)",
        r"the (?:best|optimal|right|clear) (?:choice|option|path|decision) is\s*(.+)",
        r"you should\s+(.+)",
    ]
    
    CONSTRAINT_PATTERNS = [
        r"(?:must not|cannot|never|always|required to)\s+(.+)",
        r"(?:constraint|rule|limit|boundary)[:\-]?\s*(.+)",
        r"(?:non-negotiable|locked)[:\-]?\s*(.+)",
    ]
    
    RISK_PATTERNS = [
        r"(?:risk|danger|threat|vulnerability|fragility)[:\-]?\s*(.+)",
        r"(?:could fail|might break|vulnerable to)\s+(.+)",
        r"(?:warning|caution)[:\-]?\s*(.+)",
    ]
    
    UNKNOWN_PATTERNS = [
        r"(?:unknown|unclear|uncertain|don't know|need to find out)\s*(.+)",
        r"(?:question|gap|missing)[:\-]?\s*(.+)",
        r"\?\s*$",  # Ends with question mark
    ]
    
    ACTION_PATTERNS = [
        r"(?:action|step|todo|task)[:\-]?\s*(.+)",
        r"(?:implement|build|create|execute|do)\s+(.+)",
        r"(?:\d+\.|\-|\*)\s*(.+)",  # Numbered or bulleted items
    ]
    
    def extract_from_output(self, output: ModeOutput) -> list[ExtractedInsight]:
        """
        Extract all insights from a mode output.
        
        Args:
            output: The mode output to extract from
            
        Returns:
            List of extracted insights
        """
        insights = []
        
        # Start with already-extracted insights from the mode
        insights.extend(output.insights)
        
        # Extract additional insights from structured output
        for section_name, content in output.structured_output.items():
            if not isinstance(content, str):
                content = str(content)
            
            section_insights = self._extract_from_section(section_name, content)
            insights.extend(section_insights)
        
        # Deduplicate by statement similarity
        insights = self._deduplicate(insights)
        
        return insights
    
    def extract_from_text(
        self,
        text: str,
        source_section: Optional[str] = None,
    ) -> list[ExtractedInsight]:
        """
        Extract insights from raw text.
        
        Args:
            text: Text to extract from
            source_section: Optional section name for tagging
            
        Returns:
            List of extracted insights
        """
        insights = []
        
        # Split into sentences/lines
        lines = text.split("\n")
        
        for line in lines:
            line = line.strip()
            if not line or len(line) < 10:
                continue
            
            # Try to classify each line
            insight = self._classify_line(line, source_section)
            if insight:
                insights.append(insight)
        
        return insights
    
    def _extract_from_section(
        self,
        section_name: str,
        content: str,
    ) -> list[ExtractedInsight]:
        """Extract insights from a specific section."""
        insights = []
        
        # Determine likely insight type from section name
        section_lower = section_name.lower()
        
        default_kind = InsightKind.FINDING
        if any(kw in section_lower for kw in ["decision", "recommendation", "choice"]):
            default_kind = InsightKind.DECISION
        elif any(kw in section_lower for kw in ["constraint", "rule", "limit"]):
            default_kind = InsightKind.CONSTRAINT
        elif any(kw in section_lower for kw in ["risk", "fragility", "failure"]):
            default_kind = InsightKind.RISK
        elif any(kw in section_lower for kw in ["unknown", "question", "gap"]):
            default_kind = InsightKind.UNKNOWN
        elif any(kw in section_lower for kw in ["action", "step", "plan"]):
            default_kind = InsightKind.ACTION
        elif any(kw in section_lower for kw in ["hypothesis", "theory", "assume"]):
            default_kind = InsightKind.HYPOTHESIS
        
        # Extract bullet points and key statements
        for line in content.split("\n"):
            line = line.strip()
            if not line:
                continue
            
            # Remove markdown bullets
            line = re.sub(r"^[\-\*\d\.]+\s*", "", line).strip()
            
            if len(line) < 10:
                continue
            
            # Try pattern matching first
            classified = self._classify_line(line, section_name)
            if classified:
                insights.append(classified)
            elif default_kind != InsightKind.FINDING:
                # Use section's default kind
                insights.append(ExtractedInsight(
                    kind=default_kind,
                    statement=line[:500],
                    confidence=0.7,
                    source_section=section_name,
                ))
        
        return insights
    
    def _classify_line(
        self,
        line: str,
        source_section: Optional[str] = None,
    ) -> Optional[ExtractedInsight]:
        """Classify a single line into an insight type."""
        line_lower = line.lower()
        
        # Check each pattern type
        for pattern in self.DECISION_PATTERNS:
            match = re.search(pattern, line_lower, re.IGNORECASE)
            if match:
                return ExtractedInsight(
                    kind=InsightKind.DECISION,
                    statement=line[:500],
                    confidence=0.8,
                    source_section=source_section,
                )
        
        for pattern in self.CONSTRAINT_PATTERNS:
            match = re.search(pattern, line_lower, re.IGNORECASE)
            if match:
                return ExtractedInsight(
                    kind=InsightKind.CONSTRAINT,
                    statement=line[:500],
                    confidence=0.8,
                    source_section=source_section,
                )
        
        for pattern in self.RISK_PATTERNS:
            match = re.search(pattern, line_lower, re.IGNORECASE)
            if match:
                return ExtractedInsight(
                    kind=InsightKind.RISK,
                    statement=line[:500],
                    confidence=0.75,
                    source_section=source_section,
                )
        
        for pattern in self.UNKNOWN_PATTERNS:
            match = re.search(pattern, line_lower, re.IGNORECASE)
            if match:
                return ExtractedInsight(
                    kind=InsightKind.UNKNOWN,
                    statement=line[:500],
                    confidence=0.7,
                    source_section=source_section,
                )
        
        for pattern in self.ACTION_PATTERNS:
            match = re.search(pattern, line_lower, re.IGNORECASE)
            if match:
                return ExtractedInsight(
                    kind=InsightKind.ACTION,
                    statement=line[:500],
                    confidence=0.7,
                    source_section=source_section,
                )
        
        return None
    
    def _deduplicate(self, insights: list[ExtractedInsight]) -> list[ExtractedInsight]:
        """Remove duplicate insights based on statement similarity."""
        seen_statements = set()
        unique_insights = []
        
        for insight in insights:
            # Normalize statement for comparison
            normalized = insight.statement.lower().strip()
            normalized = re.sub(r"\s+", " ", normalized)
            
            # Simple deduplication - could use fuzzy matching for better results
            if normalized not in seen_statements:
                seen_statements.add(normalized)
                unique_insights.append(insight)
        
        return unique_insights



