"""
Orchestrator Reflection - LLM-powered analysis of mode outputs.

The orchestrator's "thinking layer" that reads mode outputs, synthesizes learnings,
and makes informed decisions about what to investigate next.
"""

import json
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI
from app.config import settings
from app.storage.models import RunState, Step
from app.modes.base import ModeOutput


@dataclass
class OrchestratorReflection:
    """
    Structured reflection on a mode's output.
    
    The orchestrator analyzes what was learned and decides what to do next.
    """
    key_learnings: list[str] = field(default_factory=list)
    questions_answered: list[dict] = field(default_factory=list)  # {"question": str, "answer": str}
    new_questions: list[str] = field(default_factory=list)
    goal_progress: float = 0.0  # 0-100%
    should_continue: bool = True
    recommended_focus: str = ""
    reasoning: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for storage."""
        return {
            "key_learnings": self.key_learnings,
            "questions_answered": self.questions_answered,
            "new_questions": self.new_questions,
            "goal_progress": self.goal_progress,
            "should_continue": self.should_continue,
            "recommended_focus": self.recommended_focus,
            "reasoning": self.reasoning,
            "timestamp": self.timestamp.isoformat(),
        }


REFLECTION_PROMPT = """You are the orchestrator of a research pipeline. Your job is to READ what each mode produces, UNDERSTAND what was learned, and DECIDE what to investigate next.

**CURRENT GOAL:**
{objective}

**PROGRESS SO FAR:**
- Steps completed: {steps_completed}
- Problem clarity: {problem_clarity}%
- Open questions: {open_questions_count}

**OPEN QUESTIONS:**
{open_questions}

**PREVIOUS KEY FINDINGS:**
{key_findings}

**BINDING CONSTRAINTS:**
{constraints}

---

**LAST MODE EXECUTED: {mode_name}**

**MODE OUTPUT:**
{mode_output}

---

**YOUR TASK:**

Analyze this output deeply and determine:

1. **Key Learnings**: What important insights were discovered in this output? Be specific.

2. **Questions Answered**: Which of the open questions (listed above) are now answered or partially answered? For each:
   - State the question
   - State the answer/insight that addresses it
   - Mark if fully or partially answered

3. **New Questions**: What NEW questions or gaps emerged from this analysis?

4. **Goal Progress**: How close are we to achieving the stated goal? (0-100%)
   - 0-20%: Just starting, very unclear
   - 20-40%: Some clarity, major gaps remain
   - 40-60%: Decent understanding, key questions remain
   - 60-80%: Most questions answered, refinement needed
   - 80-100%: Goal essentially achieved, minor details remain

5. **Should Continue**: Should the pipeline continue investigating, or is the goal achieved?
   - Continue if there are critical unanswered questions
   - Stop if the goal is achieved OR if we're going in circles

6. **Recommended Focus**: If continuing, what area should we focus on next? Be specific.
   - Example: "Competitive analysis - we know market size but not our positioning"
   - Example: "Technical feasibility - strategy is clear but implementation unknowns remain"

7. **Reasoning**: Explain your thinking in 2-3 sentences.

**RETURN FORMAT:**
Return ONLY valid JSON with this structure:
{{
  "key_learnings": ["learning 1", "learning 2", ...],
  "questions_answered": [
    {{"question": "...", "answer": "...", "status": "fully_answered" or "partially_answered"}}
  ],
  "new_questions": ["question 1", "question 2", ...],
  "goal_progress": 45.0,
  "should_continue": true,
  "recommended_focus": "Specific area to investigate next",
  "reasoning": "Brief explanation of your assessment"
}}

Be HONEST and CRITICAL. If we're making no progress, say so. If the goal is achieved, say so.
"""


class ReflectionEngine:
    """
    LLM-powered reflection engine for the orchestrator.
    
    Analyzes mode outputs and provides strategic guidance on what to investigate next.
    """
    
    def __init__(self):
        self.client = OpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_model
    
    def reflect_on_output(
        self,
        run_state: RunState,
        step: Step,
        output: ModeOutput,
        run_objective: list[str],
        steps_completed: int,
    ) -> OrchestratorReflection:
        """
        Reflect on a mode's output and provide strategic guidance.
        
        Args:
            run_state: Current state of the run
            step: The step that just completed
            output: The mode's output
            run_objective: The run's objectives
            steps_completed: Number of steps completed so far
            
        Returns:
            OrchestratorReflection with insights and recommendations
        """
        # region agent log
        try:
            with open("/Users/shailesh/Fun/RAW/.cursor/debug.log", "a") as f:
                import json as _json, time as _time
                f.write(_json.dumps({
                    "sessionId": "debug-session",
                    "runId": getattr(run_state, "run_id", "unknown"),
                    "hypothesisId": "H1",
                    "location": "reflection.py:reflect_on_output:start",
                    "message": "enter reflect_on_output",
                    "data": {
                        "step_id": getattr(step, "step_id", None),
                        "mode": getattr(step, "mode_name", None),
                        "problem_clarity_score": getattr(run_state, "problem_clarity_score", None),
                        "open_questions_count": len(getattr(run_state, "open_questions", []) or []),
                    },
                    "timestamp": int(_time.time() * 1000)
                }) + "\n")
        except Exception:
            pass
        # endregion
        # Build context for the reflection
        objective_text = "\n".join(f"- {obj}" for obj in run_objective)
        
        open_questions = run_state.open_questions or []
        open_questions_text = "\n".join(f"- {q if isinstance(q, str) else q.get('statement', 'Unknown')}" for q in open_questions[:10])
        if not open_questions_text:
            open_questions_text = "(None - this is the first step or all questions resolved)"
        
        # Get key findings from state
        key_findings_list = []
        if hasattr(run_state, 'key_findings') and run_state.key_findings:
            key_findings_list = run_state.key_findings[:10]
        key_findings_text = "\n".join(f"- {f}" for f in key_findings_list) if key_findings_list else "(None yet)"
        
        # Get constraints
        constraints_list = []
        if hasattr(run_state, 'binding_constraints') and run_state.binding_constraints:
            constraints_list = [c if isinstance(c, str) else c.get('statement', 'Unknown') for c in run_state.binding_constraints[:5]]
        constraints_text = "\n".join(f"- {c}" for c in constraints_list) if constraints_list else "(None yet)"
        
        # Build mode output summary
        mode_output_parts = []
        
        # Add structured output
        if output.structured_output:
            mode_output_parts.append("**Structured Output:**")
            for key, value in output.structured_output.items():
                if value and key not in ['timestamp', 'metadata']:
                    if isinstance(value, list):
                        mode_output_parts.append(f"\n{key}:")
                        for item in value[:5]:  # Limit to 5 items
                            mode_output_parts.append(f"  - {item}")
                    elif isinstance(value, str) and len(value) > 20:
                        # Truncate long strings
                        truncated = value[:500] + "..." if len(value) > 500 else value
                        mode_output_parts.append(f"\n{key}: {truncated}")
        
        # Add key findings from output
        if output.key_findings:
            mode_output_parts.append("\n**Key Findings:**")
            for finding in output.key_findings[:10]:
                mode_output_parts.append(f"- {finding}")
        
        # Add raw response if structured is sparse
        if len(mode_output_parts) < 3 and output.raw_response:
            mode_output_parts.append("\n**Full Output:**")
            truncated_response = output.raw_response[:2000] + "..." if len(output.raw_response) > 2000 else output.raw_response
            mode_output_parts.append(truncated_response)
        
        mode_output_text = "\n".join(mode_output_parts) if mode_output_parts else output.raw_response[:1000]
        
        # Build the prompt
        clarity_score = getattr(run_state, "problem_clarity_score", 0.0)
        prompt = REFLECTION_PROMPT.format(
            objective=objective_text,
            steps_completed=steps_completed,
            problem_clarity=int(clarity_score * 100),
            open_questions_count=len(open_questions),
            open_questions=open_questions_text,
            key_findings=key_findings_text,
            constraints=constraints_text,
            mode_name=step.mode_name,
            mode_output=mode_output_text,
        )
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a strategic orchestrator analyzing research outputs. Be critical, honest, and actionable. Return only valid JSON.",
                    },
                    {
                        "role": "user",
                        "content": prompt,
                    },
                ],
                temperature=0.3,  # Moderate temperature for balanced analysis
                max_tokens=2000,
            )
            
            raw_response = response.choices[0].message.content or "{}"
            
            # Parse the JSON response
            reflection = self._parse_response(raw_response)
            
            # region agent log
            try:
                with open("/Users/shailesh/Fun/RAW/.cursor/debug.log", "a") as f:
                    import json as _json, time as _time
                    f.write(_json.dumps({
                        "sessionId": "debug-session",
                        "runId": getattr(run_state, "run_id", "unknown"),
                        "hypothesisId": "H2",
                        "location": "reflection.py:reflect_on_output:parsed",
                        "message": "reflection parsed",
                        "data": {
                            "goal_progress": reflection.goal_progress,
                            "should_continue": reflection.should_continue,
                            "key_learnings_count": len(reflection.key_learnings or []),
                        },
                        "timestamp": int(_time.time() * 1000)
                    }) + "\n")
            except Exception:
                pass
            # endregion
            return reflection
            
        except Exception as e:
            print(f"Reflection failed: {e}")
            # region agent log
            try:
                with open("/Users/shailesh/Fun/RAW/.cursor/debug.log", "a") as f:
                    import json as _json, time as _time
                    f.write(_json.dumps({
                        "sessionId": "debug-session",
                        "runId": getattr(run_state, "run_id", "unknown"),
                        "hypothesisId": "H3",
                        "location": "reflection.py:reflect_on_output:error",
                        "message": "reflection error",
                        "data": {"error": str(e)},
                        "timestamp": int(_time.time() * 1000)
                    }) + "\n")
            except Exception:
                pass
            # endregion
            # Return a minimal reflection on error
            return OrchestratorReflection(
                key_learnings=["Error during reflection - proceeding with default analysis"],
                questions_answered=[],
                new_questions=[],
                goal_progress=0.0,
                should_continue=True,
                recommended_focus="Continue with next logical step",
                reasoning=f"Reflection encountered an error: {str(e)}",
            )
    
    def _parse_response(self, raw: str) -> OrchestratorReflection:
        """Parse the JSON response from the LLM."""
        try:
            # Clean up response - remove markdown code blocks if present
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                lines = cleaned.split("\n")
                cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
            
            data = json.loads(cleaned)
            
            return OrchestratorReflection(
                key_learnings=data.get("key_learnings", []),
                questions_answered=data.get("questions_answered", []),
                new_questions=data.get("new_questions", []),
                goal_progress=float(data.get("goal_progress", 0.0)),
                should_continue=data.get("should_continue", True),
                recommended_focus=data.get("recommended_focus", ""),
                reasoning=data.get("reasoning", ""),
            )
            
        except json.JSONDecodeError as e:
            print(f"JSON parse error in reflection: {e}")
            print(f"Raw response: {raw[:500]}...")
            # Return minimal reflection
            return OrchestratorReflection(
                key_learnings=["Could not parse reflection"],
                reasoning=f"JSON parse error: {str(e)}",
            )


# Singleton instance
_reflection_engine = None


def get_reflection_engine() -> ReflectionEngine:
    """Get or create the reflection engine singleton."""
    global _reflection_engine
    if _reflection_engine is None:
        _reflection_engine = ReflectionEngine()
    return _reflection_engine

