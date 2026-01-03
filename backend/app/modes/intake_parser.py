"""
Intake Parser Mode - Extracts structure from raw user dumps.

This is a special meta-mode that runs before the main pipeline to:
1. Parse unstructured user input into structured components
2. Identify what the user is trying to accomplish
3. Flag ambiguities that need clarification
4. Suggest which modes would be most helpful
"""

from typing import List, Optional
from pydantic import BaseModel, Field
import json
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()


class IntakeOutput(BaseModel):
    """Structured output from intake parsing."""
    
    # Core problem extraction
    problem_statement: str = Field(
        ...,
        description="The core problem or question the user is facing"
    )
    problem_clarity: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="How clear/well-defined the problem is (0-1)"
    )
    
    # Inferred objectives
    objectives: List[str] = Field(
        default_factory=list,
        description="What the user seems to be trying to accomplish"
    )
    
    # Implicit constraints
    constraints: List[str] = Field(
        default_factory=list,
        description="Constraints mentioned (budget, timeline, resources, etc.)"
    )
    
    # Explicit asks
    explicit_asks: List[str] = Field(
        default_factory=list,
        description="Direct questions or requests the user made"
    )
    
    # Stakes
    stakes: str = Field(
        default="",
        description="What's at risk if this goes wrong"
    )
    
    # Ambiguities that need clarification
    ambiguities: List[str] = Field(
        default_factory=list,
        description="Things that are unclear and need clarification"
    )
    
    # Mode suggestions
    suggested_modes: List[str] = Field(
        default_factory=list,
        description="Which cognitive modes would be most helpful"
    )
    
    # Key entities mentioned
    entities: List[str] = Field(
        default_factory=list,
        description="Important entities mentioned (companies, products, people)"
    )
    
    # Domain classification
    domain: str = Field(
        default="general",
        description="Primary domain (business, technical, personal, etc.)"
    )


class ClarifyingQuestion(BaseModel):
    """A question to ask the user for clarification."""
    
    id: str = Field(..., description="Unique ID for this question")
    question: str = Field(..., description="The question to ask")
    priority: str = Field(
        default="important",
        description="critical, important, or nice_to_have"
    )
    options: Optional[List[str]] = Field(
        default=None,
        description="Pre-defined options if applicable"
    )
    unlocks_modes: List[str] = Field(
        default_factory=list,
        description="Which modes this answer would enable"
    )
    why: str = Field(
        default="",
        description="Why this question matters"
    )


INTAKE_PROMPT = """You are an expert problem analyst. Your job is to take a raw, unstructured description from a user and extract structured information from it.

The user will dump their context, problem, or question. You need to identify:

1. **Problem Statement**: What is the core problem or question? Restate it clearly.
2. **Problem Clarity**: How well-defined is this problem? (0.0 = very vague, 1.0 = crystal clear)
3. **Objectives**: What does the user seem to be trying to accomplish? Infer from context.
4. **Constraints**: Any limitations mentioned (budget, timeline, team size, technical constraints, etc.)
5. **Stakes**: What's at risk? What happens if this goes wrong?
6. **Explicit Asks**: Any direct questions or requests the user made
7. **Ambiguities**: What's unclear? What do you need to know to help effectively?
8. **Domain**: Is this primarily business, technical, personal, creative, etc.?
9. **Entities**: Important companies, products, people, or concepts mentioned
10. **Suggested Modes**: Based on the problem, which of these cognitive modes would help most?

Available modes:
- Critical MET Mode: For clarifying problems, identifying assumptions, root cause analysis
- Strategic Operator Mode: For market analysis, competitive strategy, GTM planning
- Frontier Research Mode: For deep research, data gaps, unknown unknowns
- Founder Hard-Truth Mode: For calling out self-deception, bias checking
- Brutally Honest Performance Mode: For execution gaps, performance issues
- Anti-Self-Sabotage Mode: For behavioral patterns, limiting beliefs
- Systems Architect Mode: For technical architecture, system design
- High-Rigor Writing Mode: For polished writing, communication
- High-Rigor Technical Mode: For technical analysis, implementation details
- Decision Clarity Mode: For decision-making, options analysis
- Behavioral Economist Mode: For user behavior, incentive design
- Product Strategy Mode: For product decisions, roadmaps, PMF

You MUST respond with valid JSON matching this exact schema:
{
  "problem_statement": "string - clear restatement of the core problem",
  "problem_clarity": number between 0 and 1,
  "objectives": ["list of inferred objectives"],
  "constraints": ["list of constraints mentioned"],
  "stakes": "what's at risk",
  "explicit_asks": ["direct questions or requests"],
  "ambiguities": ["things that are unclear"],
  "domain": "primary domain",
  "entities": ["important entities mentioned"],
  "suggested_modes": ["list of 2-4 most relevant modes"]
}

Focus on extracting maximum signal from minimal input. Be generous in interpretation but flag what's unclear."""


CLARIFICATION_PROMPT = """Based on the extracted information from the user's input, generate clarifying questions that would significantly improve the quality of analysis.

Extracted information:
{extracted}

Generate 3-5 clarifying questions that:
1. Would most reduce uncertainty about the problem
2. Would unlock specific cognitive modes
3. Are prioritized by impact (critical > important > nice_to_have)

For each question:
- Make it specific and answerable
- Explain why it matters
- Suggest pre-defined options if applicable
- Note which modes the answer would help with

Respond with valid JSON array:
[
  {{
    "id": "q1",
    "question": "the question",
    "priority": "critical" | "important" | "nice_to_have",
    "options": ["option1", "option2"] or null,
    "unlocks_modes": ["Mode Name 1", "Mode Name 2"],
    "why": "why this question matters"
  }}
]

Prioritize questions that would change which modes to run or how to run them."""


class IntakeParser:
    """Parses raw user input into structured components."""
    
    def __init__(self):
        self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o")
    
    def parse(self, raw_input: str) -> IntakeOutput:
        """Parse raw user input into structured output."""
        
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": INTAKE_PROMPT},
                {"role": "user", "content": raw_input}
            ],
            response_format={"type": "json_object"},
            temperature=0.3,
        )
        
        content = response.choices[0].message.content
        data = json.loads(content)
        
        return IntakeOutput(**data)
    
    def generate_clarifying_questions(
        self,
        extracted: IntakeOutput,
        max_questions: int = 5
    ) -> List[ClarifyingQuestion]:
        """Generate clarifying questions based on extracted info."""
        
        extracted_json = extracted.model_dump_json(indent=2)
        prompt = CLARIFICATION_PROMPT.format(extracted=extracted_json)
        
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You generate clarifying questions to improve problem understanding."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.4,
        )
        
        content = response.choices[0].message.content
        
        # Parse the response - it should be a JSON object with a questions array
        try:
            data = json.loads(content)
            # Handle both {"questions": [...]} and direct array
            questions_data = data.get("questions", data) if isinstance(data, dict) else data
            if isinstance(questions_data, list):
                questions = [ClarifyingQuestion(**q) for q in questions_data[:max_questions]]
            else:
                questions = []
        except (json.JSONDecodeError, TypeError):
            questions = []
        
        # Always add some default questions if clarity is low
        if extracted.problem_clarity < 0.5 and len(questions) < 3:
            default_questions = self._get_default_questions(extracted)
            questions.extend(default_questions[:3 - len(questions)])
        
        return questions
    
    def _get_default_questions(self, extracted: IntakeOutput) -> List[ClarifyingQuestion]:
        """Get default questions based on what's missing."""
        questions = []
        
        if not extracted.stakes:
            questions.append(ClarifyingQuestion(
                id="default_stakes",
                question="What's at stake if this doesn't work out? What would failure look like?",
                priority="critical",
                options=None,
                unlocks_modes=["Founder Hard-Truth Mode", "Decision Clarity Mode"],
                why="Understanding stakes helps calibrate the rigor of analysis"
            ))
        
        if not extracted.constraints:
            questions.append(ClarifyingQuestion(
                id="default_constraints",
                question="What are your main constraints? (budget, timeline, team, technology, etc.)",
                priority="important",
                options=["Limited budget (<$10k)", "Tight timeline (<3 months)", "Small team (<5 people)", "Technical constraints", "Other"],
                unlocks_modes=["Systems Architect Mode", "Strategic Operator Mode"],
                why="Constraints shape what solutions are viable"
            ))
        
        if not extracted.objectives:
            questions.append(ClarifyingQuestion(
                id="default_objective",
                question="What would success look like? What's the ideal outcome?",
                priority="critical",
                options=None,
                unlocks_modes=["Critical MET Mode", "Decision Clarity Mode"],
                why="Clear success criteria guide the entire analysis"
            ))
        
        if "technical" in extracted.domain.lower() and "Systems Architect Mode" not in extracted.suggested_modes:
            questions.append(ClarifyingQuestion(
                id="default_technical",
                question="How technical should the analysis be? Do you need implementation details or high-level strategy?",
                priority="important",
                options=["High-level strategy only", "Some technical detail", "Deep technical analysis", "Full implementation plan"],
                unlocks_modes=["Systems Architect Mode", "High-Rigor Technical Mode"],
                why="This determines whether to engage technical modes"
            ))
        
        return questions
    
    def apply_clarifications(
        self,
        extracted: IntakeOutput,
        answers: dict[str, str]
    ) -> IntakeOutput:
        """Update extracted info based on user answers to clarifying questions."""
        
        # Create a copy of the extracted data
        updated = extracted.model_copy()
        
        # Update based on answers
        for question_id, answer in answers.items():
            if "stakes" in question_id.lower() and answer:
                updated.stakes = answer
                updated.problem_clarity = min(1.0, updated.problem_clarity + 0.15)
            
            elif "constraint" in question_id.lower() and answer:
                # Parse constraints from answer
                if "," in answer:
                    new_constraints = [c.strip() for c in answer.split(",")]
                else:
                    new_constraints = [answer]
                updated.constraints = list(set(updated.constraints + new_constraints))
                updated.problem_clarity = min(1.0, updated.problem_clarity + 0.1)
            
            elif "objective" in question_id.lower() and answer:
                if answer not in updated.objectives:
                    updated.objectives.append(answer)
                updated.problem_clarity = min(1.0, updated.problem_clarity + 0.15)
            
            elif "technical" in question_id.lower() and answer:
                if "deep" in answer.lower() or "implementation" in answer.lower():
                    if "Systems Architect Mode" not in updated.suggested_modes:
                        updated.suggested_modes.append("Systems Architect Mode")
                    if "High-Rigor Technical Mode" not in updated.suggested_modes:
                        updated.suggested_modes.append("High-Rigor Technical Mode")
        
        # Reduce ambiguities based on answers
        answered_topics = set()
        for q_id in answers.keys():
            for topic in ["stakes", "constraint", "objective", "technical", "timeline", "budget"]:
                if topic in q_id.lower():
                    answered_topics.add(topic)
        
        updated.ambiguities = [
            a for a in updated.ambiguities
            if not any(topic in a.lower() for topic in answered_topics)
        ]
        
        return updated

