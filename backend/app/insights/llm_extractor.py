"""
LLM-Powered Entity and Relationship Extractor.

Inspired by Microsoft GraphRAG - uses LLM to extract structured entities,
relationships, and claims from mode outputs.
"""

import json
import uuid
from typing import Optional
from dataclasses import dataclass, field
from enum import Enum

from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI
from app.config import settings


class EntityType(str, Enum):
    """Types of entities that can be extracted."""
    CONCEPT = "concept"
    PERSON = "person"
    ORGANIZATION = "organization"
    PRODUCT = "product"
    TECHNOLOGY = "technology"
    METRIC = "metric"
    STRATEGY = "strategy"
    RISK = "risk"
    ASSUMPTION = "assumption"
    DECISION = "decision"
    CONSTRAINT = "constraint"
    UNKNOWN = "unknown"


class RelationType(str, Enum):
    """Types of relationships between entities."""
    DEPENDS_ON = "depends_on"
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    DERIVED_FROM = "derived_from"
    BLOCKS = "blocks"
    ENABLES = "enables"
    CAUSES = "causes"
    MITIGATES = "mitigates"
    REQUIRES = "requires"
    SUPERSEDES = "supersedes"


@dataclass
class ExtractedEntity:
    """An entity extracted from text."""
    id: str
    name: str
    type: EntityType
    description: str
    confidence: float = 0.8
    source_text: Optional[str] = None
    
    
@dataclass
class ExtractedRelationship:
    """A relationship between two entities."""
    id: str
    source_entity: str  # Entity name
    target_entity: str  # Entity name
    relation_type: RelationType
    description: str
    confidence: float = 0.8
    

@dataclass
class ExtractedClaim:
    """A claim/insight with supporting evidence."""
    id: str
    statement: str
    kind: str  # decision, constraint, hypothesis, risk, unknown, action, finding
    confidence: float
    supporting_entities: list[str] = field(default_factory=list)
    evidence_excerpt: Optional[str] = None


@dataclass
class ExtractionResult:
    """Complete extraction result from a text."""
    entities: list[ExtractedEntity]
    relationships: list[ExtractedRelationship]
    claims: list[ExtractedClaim]
    raw_response: Optional[str] = None


EXTRACTION_PROMPT = """You are an expert knowledge graph builder. Analyze the following text from an AI reasoning mode and extract:

1. **ENTITIES**: Important concepts, people, organizations, products, technologies, metrics, strategies, risks, assumptions, decisions, or constraints mentioned.

2. **RELATIONSHIPS**: How entities relate to each other. Use these relationship types:
   - depends_on: A requires B to be true/exist
   - supports: A provides evidence for B
   - contradicts: A conflicts with B
   - derived_from: A was concluded from B
   - blocks: A prevents B
   - enables: A makes B possible
   - causes: A leads to B
   - mitigates: A reduces risk of B
   - requires: A needs B
   - supersedes: A replaces B

3. **CLAIMS**: Key insights, decisions, constraints, hypotheses, risks, or findings. Categorize each as:
   - decision: A choice that was made
   - constraint: A rule or limit that must be followed
   - hypothesis: A theory or assumption being tested
   - risk: A potential danger or problem
   - unknown: A knowledge gap or uncertainty
   - action: A recommended step to take
   - finding: A key discovery or conclusion

Return a JSON object with this structure:
{
  "entities": [
    {"name": "string", "type": "concept|person|organization|product|technology|metric|strategy|risk|assumption|decision|constraint", "description": "brief description"}
  ],
  "relationships": [
    {"source": "entity name", "target": "entity name", "type": "depends_on|supports|contradicts|derived_from|blocks|enables|causes|mitigates|requires|supersedes", "description": "why this relationship exists"}
  ],
  "claims": [
    {"statement": "the insight in one clear sentence", "kind": "decision|constraint|hypothesis|risk|unknown|action|finding", "confidence": 0.0-1.0, "supporting_entities": ["entity names that support this"], "evidence": "brief quote or paraphrase from text"}
  ]
}

Focus on extracting the most important and actionable insights. Aim for:
- 5-15 entities
- 5-15 relationships  
- 5-10 claims

TEXT TO ANALYZE:
---
{text}
---

MODE CONTEXT: {mode_name}
SECTION: {section_name}

Return ONLY valid JSON, no explanation or markdown."""


class LLMExtractor:
    """
    LLM-powered entity and relationship extractor.
    
    Uses OpenAI to extract structured knowledge from unstructured text,
    inspired by Microsoft GraphRAG's approach.
    """
    
    def __init__(self):
        self.client = OpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_model
    
    def extract_from_text(
        self,
        text: str,
        mode_name: str = "Unknown",
        section_name: str = "output",
    ) -> ExtractionResult:
        """
        Extract entities, relationships, and claims from text.
        
        Args:
            text: The text to analyze
            mode_name: Name of the mode that produced this text
            section_name: Section of the output this came from
            
        Returns:
            ExtractionResult with entities, relationships, and claims
        """
        if not text or len(text.strip()) < 50:
            return ExtractionResult(entities=[], relationships=[], claims=[])
        
        # Truncate very long text to avoid token limits
        if len(text) > 15000:
            text = text[:15000] + "\n...[truncated]"
        
        prompt = EXTRACTION_PROMPT.format(
            text=text,
            mode_name=mode_name,
            section_name=section_name,
        )
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a precise knowledge extraction system. Return only valid JSON.",
                    },
                    {
                        "role": "user", 
                        "content": prompt,
                    },
                ],
                temperature=0.1,  # Low temperature for consistent extraction
                max_tokens=4000,
            )
            
            raw_response = response.choices[0].message.content or ""
            
            # Parse JSON response
            result = self._parse_response(raw_response)
            result.raw_response = raw_response
            
            return result
            
        except Exception as e:
            print(f"LLM extraction error: {e}")
            return ExtractionResult(entities=[], relationships=[], claims=[])
    
    def extract_from_mode_output(
        self,
        structured_output: dict,
        mode_name: str,
        raw_response: Optional[str] = None,
    ) -> ExtractionResult:
        """
        Extract from a complete mode output.
        
        Combines extractions from multiple sections for richer results.
        """
        all_entities = []
        all_relationships = []
        all_claims = []
        
        # Build combined text from structured output
        sections_text = []
        
        # Priority sections to extract from
        priority_sections = [
            "reframed_problem", "reframed_problem_statement",
            "executive_synthesis", "executive_summary",
            "dominant_strategy", "recommendation",
            "risks_and_fragilities", "risks",
            "constraints", "binding_constraints",
            "key_assumptions", "assumptions",
            "open_questions", "unknown_unknowns",
            "decision", "chosen_path",
        ]
        
        for section in priority_sections:
            if section in structured_output and structured_output[section]:
                content = structured_output[section]
                if isinstance(content, str) and len(content) > 20:
                    sections_text.append(f"## {section.replace('_', ' ').title()}\n{content}")
                elif isinstance(content, list):
                    items = "\n".join(f"- {item}" for item in content if isinstance(item, str))
                    if items:
                        sections_text.append(f"## {section.replace('_', ' ').title()}\n{items}")
        
        # Also include raw response if available and sections are sparse
        if raw_response and len(sections_text) < 3:
            sections_text.append(f"## Full Response\n{raw_response[:5000]}")
        
        combined_text = "\n\n".join(sections_text)
        
        if combined_text:
            result = self.extract_from_text(combined_text, mode_name, "combined_output")
            all_entities.extend(result.entities)
            all_relationships.extend(result.relationships)
            all_claims.extend(result.claims)
        
        # Deduplicate
        unique_entities = self._dedupe_entities(all_entities)
        unique_relationships = self._dedupe_relationships(all_relationships)
        unique_claims = self._dedupe_claims(all_claims)
        
        return ExtractionResult(
            entities=unique_entities,
            relationships=unique_relationships,
            claims=unique_claims,
        )
    
    def _parse_response(self, raw: str) -> ExtractionResult:
        """Parse the JSON response from the LLM."""
        entities = []
        relationships = []
        claims = []
        
        try:
            # Clean up response - remove markdown code blocks if present
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                # Remove ```json and ``` markers
                lines = cleaned.split("\n")
                cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
            
            data = json.loads(cleaned)
            
            # Parse entities
            for e in data.get("entities", []):
                try:
                    entity_type = EntityType(e.get("type", "unknown").lower())
                except ValueError:
                    entity_type = EntityType.UNKNOWN
                    
                entities.append(ExtractedEntity(
                    id=f"ENT-{uuid.uuid4().hex[:8]}",
                    name=e.get("name", "Unknown"),
                    type=entity_type,
                    description=e.get("description", ""),
                    confidence=0.8,
                ))
            
            # Parse relationships
            for r in data.get("relationships", []):
                try:
                    rel_type = RelationType(r.get("type", "supports").lower())
                except ValueError:
                    rel_type = RelationType.SUPPORTS
                    
                relationships.append(ExtractedRelationship(
                    id=f"REL-{uuid.uuid4().hex[:8]}",
                    source_entity=r.get("source", ""),
                    target_entity=r.get("target", ""),
                    relation_type=rel_type,
                    description=r.get("description", ""),
                    confidence=0.8,
                ))
            
            # Parse claims
            for c in data.get("claims", []):
                claims.append(ExtractedClaim(
                    id=f"CLM-{uuid.uuid4().hex[:8]}",
                    statement=c.get("statement", ""),
                    kind=c.get("kind", "finding"),
                    confidence=c.get("confidence", 0.7),
                    supporting_entities=c.get("supporting_entities", []),
                    evidence_excerpt=c.get("evidence", ""),
                ))
                
        except json.JSONDecodeError as e:
            print(f"JSON parse error: {e}")
            print(f"Raw response: {raw[:500]}...")
        
        return ExtractionResult(
            entities=entities,
            relationships=relationships,
            claims=claims,
        )
    
    def _dedupe_entities(self, entities: list[ExtractedEntity]) -> list[ExtractedEntity]:
        """Remove duplicate entities by name."""
        seen = {}
        for e in entities:
            key = e.name.lower().strip()
            if key not in seen:
                seen[key] = e
        return list(seen.values())
    
    def _dedupe_relationships(self, relationships: list[ExtractedRelationship]) -> list[ExtractedRelationship]:
        """Remove duplicate relationships."""
        seen = set()
        unique = []
        for r in relationships:
            key = (r.source_entity.lower(), r.target_entity.lower(), r.relation_type)
            if key not in seen:
                seen.add(key)
                unique.append(r)
        return unique
    
    def _dedupe_claims(self, claims: list[ExtractedClaim]) -> list[ExtractedClaim]:
        """Remove duplicate claims by statement similarity."""
        seen = set()
        unique = []
        for c in claims:
            # Normalize for comparison
            key = c.statement.lower().strip()[:100]
            if key not in seen:
                seen.add(key)
                unique.append(c)
        return unique


def extract_knowledge(
    text: str,
    mode_name: str = "Unknown",
) -> ExtractionResult:
    """Convenience function for knowledge extraction."""
    extractor = LLMExtractor()
    return extractor.extract_from_text(text, mode_name)

