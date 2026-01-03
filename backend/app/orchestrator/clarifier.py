"""
Clarifier - Generates intelligent clarifying questions based on intake parsing.

This module takes the output from the intake parser and generates
targeted questions that would most improve the quality of analysis.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
import json
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()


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
    impact_on_analysis: str = Field(
        default="",
        description="How the answer will change the analysis"
    )


# Mode capabilities for question generation
MODE_QUESTION_TRIGGERS = {
    "Critical MET Mode": {
        "gaps": ["unclear objectives", "vague problem", "missing success criteria"],
        "questions": [
            "What would success look like? How would you know the problem is solved?",
            "What assumptions are you making that might be wrong?",
        ]
    },
    "Strategic Operator Mode": {
        "gaps": ["no market context", "unclear competitive position", "missing GTM"],
        "questions": [
            "Who are your main competitors and how do you differentiate?",
            "What's your go-to-market strategy?",
        ]
    },
    "Frontier Research Mode": {
        "gaps": ["data gaps", "unknown unknowns", "need validation"],
        "questions": [
            "What do you wish you knew but don't? What information would change your decision?",
            "What research or data would give you more confidence?",
        ]
    },
    "Decision Clarity Mode": {
        "gaps": ["multiple options", "unclear tradeoffs", "decision needed"],
        "questions": [
            "What are the main options you're considering?",
            "What would make you confident in choosing one option over another?",
        ]
    },
    "Systems Architect Mode": {
        "gaps": ["technical uncertainty", "architecture questions", "scalability concerns"],
        "questions": [
            "What's your current technical stack and what are its limitations?",
            "What scale do you need to support (users, transactions, data volume)?",
        ]
    },
    "Founder Hard-Truth Mode": {
        "gaps": ["potential bias", "emotional investment", "avoiding hard truths"],
        "questions": [
            "What would you do if your current approach completely failed?",
            "What feedback have you received that you disagreed with?",
        ]
    },
}


class Clarifier:
    """Generates intelligent clarifying questions."""
    
    def __init__(self):
        self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o")
    
    def generate_questions(
        self,
        problem_statement: str,
        problem_clarity: float,
        objectives: List[str],
        constraints: List[str],
        stakes: str,
        ambiguities: List[str],
        suggested_modes: List[str],
        max_questions: int = 5
    ) -> List[ClarifyingQuestion]:
        """
        Generate clarifying questions based on the parsed intake.
        
        Questions are prioritized by:
        1. Impact on reducing uncertainty
        2. Ability to unlock specific modes
        3. Criticality to the core problem
        """
        
        questions = []
        
        # 1. Add questions for high-priority gaps
        if problem_clarity < 0.4:
            questions.append(ClarifyingQuestion(
                id="q_clarity",
                question="Can you describe more specifically what you're trying to achieve? What would the ideal outcome look like?",
                priority="critical",
                options=None,
                unlocks_modes=["Critical MET Mode"],
                why="The problem isn't clear enough for effective analysis",
                impact_on_analysis="Will determine which modes to run and in what order"
            ))
        
        if not stakes:
            questions.append(ClarifyingQuestion(
                id="q_stakes",
                question="What's at stake here? What happens if this goes wrong, and what happens if it goes right?",
                priority="critical",
                options=None,
                unlocks_modes=["Founder Hard-Truth Mode", "Decision Clarity Mode"],
                why="Understanding stakes helps calibrate the depth of analysis needed",
                impact_on_analysis="High stakes trigger more rigorous validation modes"
            ))
        
        if not constraints:
            questions.append(ClarifyingQuestion(
                id="q_constraints",
                question="What are your main constraints?",
                priority="important",
                options=[
                    "Limited budget (specify amount)",
                    "Tight timeline (specify deadline)",
                    "Small team (specify size)",
                    "Technical limitations",
                    "Regulatory/legal requirements",
                    "Other (please specify)"
                ],
                unlocks_modes=["Strategic Operator Mode", "Systems Architect Mode"],
                why="Constraints shape what solutions are viable",
                impact_on_analysis="Will filter recommendations to viable options only"
            ))
        
        # 2. Add mode-specific questions
        for mode in suggested_modes[:3]:  # Top 3 suggested modes
            if mode in MODE_QUESTION_TRIGGERS:
                trigger = MODE_QUESTION_TRIGGERS[mode]
                # Check if any gaps match
                for gap in trigger["gaps"]:
                    if any(gap.lower() in a.lower() for a in ambiguities):
                        for q in trigger["questions"]:
                            if len(questions) < max_questions:
                                questions.append(ClarifyingQuestion(
                                    id=f"q_{mode.lower().replace(' ', '_')}_{len(questions)}",
                                    question=q,
                                    priority="important",
                                    options=None,
                                    unlocks_modes=[mode],
                                    why=f"This would help {mode} provide better analysis",
                                    impact_on_analysis=f"Enables deeper {mode.replace(' Mode', '')} analysis"
                                ))
                        break
        
        # 3. Add questions for explicit ambiguities
        for i, ambiguity in enumerate(ambiguities[:3]):
            if len(questions) < max_questions:
                questions.append(ClarifyingQuestion(
                    id=f"q_ambiguity_{i}",
                    question=f"Can you clarify: {ambiguity}",
                    priority="important" if i == 0 else "nice_to_have",
                    options=None,
                    unlocks_modes=[],
                    why="This was flagged as unclear in your input",
                    impact_on_analysis="Will improve accuracy of analysis"
                ))
        
        # 4. LLM-generated questions for nuance
        if len(questions) < max_questions and problem_clarity > 0.3:
            llm_questions = self._generate_llm_questions(
                problem_statement,
                objectives,
                constraints,
                suggested_modes,
                max_questions - len(questions)
            )
            questions.extend(llm_questions)
        
        # Sort by priority
        priority_order = {"critical": 0, "important": 1, "nice_to_have": 2}
        questions.sort(key=lambda q: priority_order.get(q.priority, 1))
        
        return questions[:max_questions]
    
    def _generate_llm_questions(
        self,
        problem_statement: str,
        objectives: List[str],
        constraints: List[str],
        suggested_modes: List[str],
        max_questions: int
    ) -> List[ClarifyingQuestion]:
        """Use LLM to generate nuanced clarifying questions."""
        
        prompt = f"""Given this problem and context, generate {max_questions} clarifying questions that would most improve analysis quality.

Problem: {problem_statement}
Objectives: {', '.join(objectives) if objectives else 'Not specified'}
Constraints: {', '.join(constraints) if constraints else 'Not specified'}
Suggested analysis modes: {', '.join(suggested_modes)}

Generate questions that:
1. Would significantly change the analysis approach
2. Are specific and answerable
3. Haven't been asked already (don't ask about basic objectives/constraints)

Respond with JSON array:
[
  {{
    "id": "q_llm_1",
    "question": "your question",
    "priority": "important",
    "options": null or ["opt1", "opt2"],
    "unlocks_modes": ["Mode Name"],
    "why": "why this matters",
    "impact_on_analysis": "how it changes analysis"
  }}
]"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You generate clarifying questions for problem analysis."},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.5,
            )
            
            content = response.choices[0].message.content
            data = json.loads(content)
            
            # Handle both direct array and wrapped object
            questions_data = data.get("questions", data) if isinstance(data, dict) else data
            
            if isinstance(questions_data, list):
                return [ClarifyingQuestion(**q) for q in questions_data[:max_questions]]
            return []
            
        except Exception as e:
            print(f"Error generating LLM questions: {e}")
            return []
    
    def prioritize_questions(
        self,
        questions: List[ClarifyingQuestion],
        time_budget: str = "normal"
    ) -> List[ClarifyingQuestion]:
        """
        Filter and prioritize questions based on time budget.
        
        time_budget:
        - "quick": Only critical questions (1-2)
        - "normal": Critical + important (3-4)
        - "thorough": All questions (5+)
        """
        
        if time_budget == "quick":
            return [q for q in questions if q.priority == "critical"][:2]
        elif time_budget == "normal":
            critical = [q for q in questions if q.priority == "critical"]
            important = [q for q in questions if q.priority == "important"]
            return (critical + important)[:4]
        else:  # thorough
            return questions
    
    def should_skip_clarification(
        self,
        problem_clarity: float,
        stakes: str,
        objectives: List[str],
        constraints: List[str]
    ) -> tuple[bool, str]:
        """
        Determine if we have enough information to skip clarification.
        
        Returns (should_skip, reason)
        """
        
        # High clarity + all key info = skip
        if problem_clarity >= 0.8 and stakes and objectives and constraints:
            return True, "Problem is clear enough to proceed"
        
        # Very low clarity = definitely ask
        if problem_clarity < 0.3:
            return False, "Problem needs significant clarification"
        
        # Medium clarity - check specifics
        missing = []
        if not stakes:
            missing.append("stakes")
        if not objectives:
            missing.append("objectives")
        if not constraints:
            missing.append("constraints")
        
        if len(missing) >= 2:
            return False, f"Missing critical information: {', '.join(missing)}"
        
        if problem_clarity >= 0.6 and len(missing) <= 1:
            return True, f"Clarity is adequate, proceeding (note: {missing[0] if missing else 'all info'} may need refinement)"
        
        return False, "Additional clarification would improve analysis"

