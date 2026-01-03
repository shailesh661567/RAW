"""
Mode Brief Generator - Algorithmic context passing with tightness control.

Generates focused, minimal context for each mode execution:
- Mission reminder
- Binding constraints
- Relevant known facts
- Open questions this mode must address
- Forbidden moves
- Required output schema
"""

from typing import Optional, Literal
from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.storage.models import Run, RunState, Step, Insight
from app.modes.registry import ModeRegistry


@dataclass
class ModeBrief:
    """The context package passed to a mode."""
    mission: str
    task: str
    binding_constraints: list[str]
    relevant_findings: list[str]
    open_questions: list[str]
    forbidden_moves: list[str]
    output_requirements: str
    token_budget: int
    tightness: str


# Token budgets by tightness level
TIGHTNESS_BUDGETS = {
    "short": 500,
    "normal": 1000,
    "exhaustive": 3000,
}

# Mode-specific task assignments based on run state
MODE_TASK_TEMPLATES = {
    "Critical MET Mode": "Analyze the situation using first-principles thinking. Identify what's ACTUALLY happening vs. what's assumed.",
    "Strategic Operator Mode": "Develop a concrete strategy with specific actions, timelines, and success metrics.",
    "Frontier Research Mode": "Research and synthesize insights about {topic}. Find non-obvious patterns and opportunities.",
    "Founder Hard-Truth Mode": "Cut through the noise. What hard truths is the team avoiding? What would a brutally honest advisor say?",
    "Brutally Honest Performance Mode": "Evaluate current performance without sugar-coating. What's working? What's failing?",
    "Anti-Self-Sabotage Mode": "Identify self-sabotaging behaviors and beliefs. What patterns are blocking progress?",
    "Systems Architect Mode": "Design a robust system architecture. Define components, interfaces, and data flows.",
    "High-Rigor Writing Mode": "Create clear, precise documentation. Every claim must be supported.",
    "High-Rigor Technical Mode": "Develop detailed technical specifications. Address edge cases and failure modes.",
    "Decision Clarity Mode": "Structure the decision with clear options, trade-offs, and evaluation criteria.",
    "Behavioral Economist Mode": "Analyze behavioral factors and incentive structures. What's driving behavior?",
    "Product Strategy Mode": "Define product positioning, prioritization, and go-to-market approach.",
}

# Forbidden moves by mode
MODE_FORBIDDEN_MOVES = {
    "Critical MET Mode": [
        "Do not accept surface-level explanations",
        "Do not skip the 'why' behind any assumption",
    ],
    "Strategic Operator Mode": [
        "Do not provide vague recommendations without specific actions",
        "Do not ignore resource constraints",
    ],
    "Founder Hard-Truth Mode": [
        "Do not soften hard truths to be polite",
        "Do not accept excuses or rationalization",
    ],
    "Decision Clarity Mode": [
        "Do not recommend without showing trade-offs",
        "Do not skip regret minimization analysis",
    ],
    "High-Rigor Technical Mode": [
        "Do not handwave technical details",
        "Do not skip edge cases or failure modes",
    ],
}


class ModeBriefGenerator:
    """
    Generates focused context for mode execution.
    
    Key principles:
    1. Less is more - only include what's directly relevant
    2. Binding constraints are non-negotiable
    3. Questions guide the mode's focus
    4. Forbidden moves prevent common failure patterns
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def generate(
        self,
        run: Run,
        state: RunState,
        mode_name: str,
        tightness: Literal["short", "normal", "exhaustive"] = "normal",
    ) -> ModeBrief:
        """
        Generate a mode brief with configurable tightness.
        
        Args:
            run: The current run
            state: The run state
            mode_name: Name of the mode to generate brief for
            tightness: How much context to include
            
        Returns:
            ModeBrief with all context
        """
        mode = ModeRegistry.get_mode(mode_name)
        if not mode:
            raise ValueError(f"Unknown mode: {mode_name}")
        
        token_budget = TIGHTNESS_BUDGETS[tightness]
        
        # 1. Mission - mode identity
        mission = self._get_mission(mode, token_budget // 6)
        
        # 2. Task - specific task for this context
        task = self._get_task(mode_name, run, state, token_budget // 6)
        
        # 3. Binding constraints - MUST not violate
        constraints = self._get_constraints(state, token_budget // 4)
        
        # 4. Relevant findings - what's already known
        findings = self._get_relevant_findings(mode_name, state, token_budget // 3)
        
        # 5. Open questions - what this mode should address
        questions = self._get_questions_for_mode(mode_name, state, tightness)
        
        # 6. Forbidden moves - what NOT to do
        forbidden = self._get_forbidden_moves(mode_name, state)
        
        # 7. Output requirements
        output_reqs = self._get_output_requirements(mode_name)
        
        return ModeBrief(
            mission=mission,
            task=task,
            binding_constraints=constraints,
            relevant_findings=findings,
            open_questions=questions,
            forbidden_moves=forbidden,
            output_requirements=output_reqs,
            token_budget=token_budget,
            tightness=tightness,
        )
    
    def format_as_prompt(self, brief: ModeBrief) -> str:
        """Format the brief as a prompt string."""
        sections = []
        
        # Mission
        sections.append(f"## Mission\n{brief.mission}")
        
        # Task
        sections.append(f"## Your Specific Task\n{brief.task}")
        
        # Constraints
        if brief.binding_constraints:
            constraints_text = "\n".join(f"- {c}" for c in brief.binding_constraints)
            sections.append(f"## Binding Constraints (DO NOT VIOLATE)\n{constraints_text}")
        
        # Findings
        if brief.relevant_findings:
            findings_text = "\n".join(f"- {f}" for f in brief.relevant_findings)
            sections.append(f"## What Is Already Known\n{findings_text}")
        
        # Questions
        if brief.open_questions:
            questions_text = "\n".join(f"- {q}" for q in brief.open_questions)
            sections.append(f"## Questions You Must Address\n{questions_text}")
        
        # Forbidden moves
        if brief.forbidden_moves:
            forbidden_text = "\n".join(f"- {f}" for f in brief.forbidden_moves)
            sections.append(f"## Forbidden Moves\n{forbidden_text}")
        
        # Output requirements
        sections.append(f"## Required Output\n{brief.output_requirements}")
        
        return "\n\n".join(sections)
    
    def _get_mission(self, mode, max_chars: int) -> str:
        """Get mode mission/identity, truncated to budget."""
        identity = mode.identity if hasattr(mode, 'identity') else str(mode)
        if len(identity) > max_chars:
            identity = identity[:max_chars-3] + "..."
        return identity
    
    def _get_task(
        self,
        mode_name: str,
        run: Run,
        state: RunState,
        max_chars: int,
    ) -> str:
        """Generate specific task based on run state."""
        template = MODE_TASK_TEMPLATES.get(mode_name, "Analyze and provide insights.")
        
        # Customize based on state
        if "{topic}" in template:
            # Extract topic from open questions or problem statement
            topics = []
            for q in state.open_questions[:3]:
                topics.append(q.get("question", "")[:50])
            topic = "; ".join(topics) if topics else "the situation"
            template = template.replace("{topic}", topic)
        
        # Add context from decision queue if relevant
        blocking_decisions = [d for d in state.decision_queue if d.get("blocking")]
        if blocking_decisions and "Decision" in mode_name:
            template += f"\n\nBlocking decision to address: {blocking_decisions[0].get('question', '')}"
        
        if len(template) > max_chars:
            template = template[:max_chars-3] + "..."
        
        return template
    
    def _get_constraints(self, state: RunState, max_chars: int) -> list[str]:
        """Get binding constraints, prioritized by recency."""
        constraints = []
        char_count = 0
        
        for c in state.binding_constraints:
            statement = c.get("statement", str(c))
            if char_count + len(statement) > max_chars:
                break
            constraints.append(statement)
            char_count += len(statement) + 10  # Account for formatting
        
        return constraints
    
    def _get_relevant_findings(
        self,
        mode_name: str,
        state: RunState,
        max_chars: int,
    ) -> list[str]:
        """Get findings relevant to this mode."""
        findings = []
        char_count = 0
        
        # Relevance scoring based on mode type
        relevance_keywords = {
            "Strategic Operator Mode": ["strategy", "priority", "resource", "timeline"],
            "Product Strategy Mode": ["product", "market", "customer", "positioning"],
            "Systems Architect Mode": ["system", "architecture", "component", "technical"],
            "Decision Clarity Mode": ["decision", "option", "trade-off", "choice"],
            "Behavioral Economist Mode": ["behavior", "incentive", "bias", "psychology"],
        }
        
        keywords = relevance_keywords.get(mode_name, [])
        
        # Score and sort findings
        scored_findings = []
        for f in state.key_findings:
            finding = f.get("finding", str(f))
            score = f.get("confidence", 0.5)
            
            # Boost score if contains relevant keywords
            for kw in keywords:
                if kw.lower() in finding.lower():
                    score += 0.2
            
            scored_findings.append((finding, score))
        
        scored_findings.sort(key=lambda x: x[1], reverse=True)
        
        # Add top findings within budget
        for finding, _ in scored_findings:
            if char_count + len(finding) > max_chars:
                break
            findings.append(finding)
            char_count += len(finding) + 10
        
        return findings
    
    def _get_questions_for_mode(
        self,
        mode_name: str,
        state: RunState,
        tightness: str,
    ) -> list[str]:
        """Get open questions this mode should address."""
        # Number of questions by tightness
        question_limits = {"short": 2, "normal": 3, "exhaustive": 5}
        limit = question_limits[tightness]
        
        # Filter questions by mode capability
        from app.orchestrator.voi_router import MODE_QUESTION_CAPABILITIES
        capabilities = MODE_QUESTION_CAPABILITIES.get(mode_name, ["unknown"])
        
        relevant_questions = []
        for q in state.open_questions:
            question_kind = q.get("kind", "unknown")
            if question_kind in capabilities or "unknown" in capabilities:
                relevant_questions.append(q.get("question", str(q)))
        
        return relevant_questions[:limit]
    
    def _get_forbidden_moves(self, mode_name: str, state: RunState) -> list[str]:
        """Get forbidden moves for this mode."""
        forbidden = MODE_FORBIDDEN_MOVES.get(mode_name, []).copy()
        
        # Add dynamic forbidden moves based on state
        
        # Don't revisit locked decisions
        locked_decisions = [
            d.get("question", "")[:50] 
            for d in state.decision_queue 
            if d.get("locked")
        ]
        if locked_decisions:
            forbidden.append(f"Do not revisit locked decisions: {', '.join(locked_decisions[:2])}")
        
        # Don't contradict high-confidence constraints
        high_conf_constraints = [
            c.get("statement", "")[:50]
            for c in state.binding_constraints
            if c.get("confidence", 0) >= 0.9
        ]
        if high_conf_constraints:
            forbidden.append(f"Do not contradict established constraints")
        
        return forbidden[:5]  # Limit to 5
    
    def _get_output_requirements(self, mode_name: str) -> str:
        """Get output requirements for the mode."""
        requirements = {
            "Critical MET Mode": """You MUST produce:
1. Reframed problem statement (specific, testable)
2. At least 3 key assumptions identified
3. Evidence gaps to fill
4. Recommended next steps""",
            
            "Strategic Operator Mode": """You MUST produce:
1. Clear strategy with specific actions
2. Timeline and milestones
3. Resource requirements
4. Success metrics
5. Risk mitigation plan""",
            
            "Decision Clarity Mode": """You MUST produce:
1. Clear decision statement
2. At least 2 concrete options
3. Trade-off analysis for each option
4. Recommendation with rationale
5. What would change this decision (tripwires)""",
            
            "Systems Architect Mode": """You MUST produce:
1. System overview
2. Component breakdown
3. Interface definitions
4. Data flow diagram (textual)
5. Technical decisions with rationale""",
        }
        
        return requirements.get(mode_name, """You MUST produce:
1. Key findings (minimum 3)
2. Constraints identified
3. Open questions ranked by importance
4. Recommended next mode with justification""")


def generate_mode_brief(
    db: Session,
    run: Run,
    state: RunState,
    mode_name: str,
    tightness: str = "normal",
) -> str:
    """
    Convenience function to generate and format a mode brief.
    
    Returns the formatted prompt string.
    """
    generator = ModeBriefGenerator(db)
    brief = generator.generate(run, state, mode_name, tightness)
    return generator.format_as_prompt(brief)



