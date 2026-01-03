"""
VOI-based Mode Router - Value-of-Information driven mode selection.

Replaces heuristic routing with principled optimization:
Score = VOI(M) - λ·Cost(M) - μ·Risk(M)
"""

from typing import Optional
from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.storage.models import Run, RunState, Step
from app.modes.registry import ModeRegistry, STAGE_DEFINITIONS


@dataclass
class ModeScore:
    """Score breakdown for a mode."""
    mode_name: str
    voi: float  # Value of Information
    cost: float  # Token/time cost
    risk: float  # Derailment risk
    final_score: float  # Combined score
    reasoning: str  # Why this score


# Cost estimates for each mode (normalized 0-1)
MODE_COSTS = {
    "Critical MET Mode": 0.3,  # Fast, focused
    "Strategic Operator Mode": 0.5,  # Medium complexity
    "Frontier Research Mode": 0.6,  # Deeper analysis
    "Founder Hard-Truth Mode": 0.4,  # Direct, efficient
    "Brutally Honest Performance Mode": 0.4,
    "Anti-Self-Sabotage Mode": 0.3,  # Focused scope
    "Systems Architect Mode": 0.7,  # Complex output
    "High-Rigor Writing Mode": 0.5,
    "High-Rigor Technical Mode": 0.7,  # Detailed technical
    "Decision Clarity Mode": 0.4,  # Structured output
    "Behavioral Economist Mode": 0.5,
    "Product Strategy Mode": 0.6,
}

# Which modes require problem clarity to be effective
CLARITY_REQUIRED_MODES = {
    "Systems Architect Mode": 0.6,
    "High-Rigor Technical Mode": 0.5,
    "Product Strategy Mode": 0.5,
    "High-Rigor Writing Mode": 0.6,
}

# Which kinds of questions each mode can address
MODE_QUESTION_CAPABILITIES = {
    "Critical MET Mode": ["unknown", "hypothesis", "assumption"],
    "Strategic Operator Mode": ["decision", "priority", "strategy"],
    "Frontier Research Mode": ["unknown", "hypothesis", "market"],
    "Founder Hard-Truth Mode": ["assumption", "risk", "blind_spot"],
    "Brutally Honest Performance Mode": ["performance", "execution", "risk"],
    "Anti-Self-Sabotage Mode": ["behavioral", "risk", "blind_spot"],
    "Systems Architect Mode": ["technical", "architecture", "implementation"],
    "High-Rigor Writing Mode": ["communication", "clarity"],
    "High-Rigor Technical Mode": ["technical", "implementation", "feasibility"],
    "Decision Clarity Mode": ["decision", "tradeoff", "option"],
    "Behavioral Economist Mode": ["behavioral", "incentive", "psychology"],
    "Product Strategy Mode": ["product", "market", "strategy"],
}

# Which decision types each mode can inform
MODE_DECISION_CAPABILITIES = {
    "Strategic Operator Mode": ["strategic", "priority", "resource"],
    "Decision Clarity Mode": ["any"],  # Decision specialist
    "Product Strategy Mode": ["product", "market", "positioning"],
    "Founder Hard-Truth Mode": ["strategic", "existential"],
    "Systems Architect Mode": ["technical", "architecture"],
    "Behavioral Economist Mode": ["incentive", "pricing", "behavioral"],
}


class VOIRouter:
    """
    Value-of-Information based mode router.
    
    Selects the next mode by optimizing:
    Score = VOI(M) - λ·Cost(M) - μ·Risk(M)
    
    Where:
    - VOI: How much uncertainty this mode can reduce
    - Cost: Token/time expense
    - Risk: Probability of derailment or noise
    """
    
    # Tuning parameters
    COST_WEIGHT = 0.1  # λ - penalty for expensive modes
    RISK_WEIGHT = 0.3  # μ - penalty for risky modes
    
    def __init__(self, db: Session):
        self.db = db
    
    def select_mode(
        self,
        run: Run,
        state: RunState,
        excluded_modes: list[str] = None,
    ) -> tuple[str, ModeScore]:
        """
        Select the optimal mode using VOI optimization.
        
        Returns:
            Tuple of (mode_name, score_breakdown)
        """
        excluded = set(excluded_modes or [])
        
        # Get candidate modes for current stage
        stage_modes = STAGE_DEFINITIONS.get(run.current_stage, {}).get("modes", [])
        
        # Filter out excluded and unavailable modes
        candidates = []
        for mode_name in stage_modes:
            if mode_name in excluded:
                continue
            mode = ModeRegistry.get_mode(mode_name)
            if mode:
                candidates.append(mode_name)
        
        # If no candidates in current stage, try next stage
        if not candidates and run.current_stage < 5:
            next_stage_modes = STAGE_DEFINITIONS.get(run.current_stage + 1, {}).get("modes", [])
            for mode_name in next_stage_modes:
                if mode_name not in excluded:
                    mode = ModeRegistry.get_mode(mode_name)
                    if mode:
                        candidates.append(mode_name)
        
        # Fallback to Critical MET if nothing else
        if not candidates:
            if "Critical MET Mode" not in excluded:
                candidates = ["Critical MET Mode"]
            else:
                # Last resort: any available mode
                for mode_name in ModeRegistry.get_mode_names():
                    if mode_name not in excluded:
                        candidates.append(mode_name)
                        break
        
        # Score all candidates
        scores = []
        for mode_name in candidates:
            score = self._score_mode(mode_name, run, state)
            scores.append(score)
        
        # Sort by final score (descending)
        scores.sort(key=lambda s: s.final_score, reverse=True)
        
        best = scores[0] if scores else ModeScore(
            mode_name="Critical MET Mode",
            voi=0.5,
            cost=0.3,
            risk=0.2,
            final_score=0.3,
            reasoning="Fallback mode",
        )
        
        return best.mode_name, best
    
    def _score_mode(
        self,
        mode_name: str,
        run: Run,
        state: RunState,
    ) -> ModeScore:
        """Calculate the score for a single mode."""
        voi = self._estimate_voi(mode_name, state)
        cost = self._estimate_cost(mode_name)
        risk = self._estimate_risk(mode_name, state)
        
        # Calculate final score
        final = voi - (self.COST_WEIGHT * cost) - (self.RISK_WEIGHT * risk)
        
        # Build reasoning
        reasons = []
        if voi > 0.6:
            reasons.append(f"High VOI ({voi:.2f})")
        if risk > 0.3:
            reasons.append(f"Elevated risk ({risk:.2f})")
        if cost > 0.5:
            reasons.append(f"Higher cost ({cost:.2f})")
        
        reasoning = "; ".join(reasons) if reasons else "Standard selection"
        
        return ModeScore(
            mode_name=mode_name,
            voi=voi,
            cost=cost,
            risk=risk,
            final_score=final,
            reasoning=reasoning,
        )
    
    def _estimate_voi(self, mode_name: str, state: RunState) -> float:
        """
        Estimate Value-of-Information for a mode.
        
        VOI is high when:
        - Mode can answer high-priority open questions
        - Mode can reduce uncertainty on blocking decisions
        - Mode addresses unknown unknowns
        """
        score = 0.0
        
        # Safely access state fields
        open_questions = state.open_questions or []
        decision_queue = state.decision_queue or []
        unknown_unknowns = state.unknown_unknowns or []
        uncertainty_log = state.uncertainty_log or []
        
        # 1. Match mode capabilities to open questions
        mode_capabilities = MODE_QUESTION_CAPABILITIES.get(mode_name, [])
        for q in open_questions[:5]:  # Top 5 by VOI
            if isinstance(q, dict):
                question_kind = q.get("kind", "unknown")
                if question_kind in mode_capabilities or "unknown" in mode_capabilities:
                    # Weight by question's VOI score
                    score += q.get("voi_score", 0.5) * 0.3
        
        # 2. Bonus if mode can inform blocking decisions
        mode_decision_caps = MODE_DECISION_CAPABILITIES.get(mode_name, [])
        for d in decision_queue:
            if isinstance(d, dict) and d.get("blocking"):
                # Check if mode can help
                if "any" in mode_decision_caps:
                    score += d.get("urgency", 0.5) * 0.4
                elif any(cap in str(d.get("question", "")).lower() for cap in mode_decision_caps):
                    score += d.get("urgency", 0.5) * 0.3
        
        # 3. Bonus for addressing unknown unknowns
        if unknown_unknowns:
            unaddressed = [u for u in unknown_unknowns if isinstance(u, dict) and not u.get("addressed")]
            if unaddressed:
                # Some modes are better at uncovering blindspots
                if mode_name in ["Founder Hard-Truth Mode", "Anti-Self-Sabotage Mode", "Critical MET Mode"]:
                    score += 0.2
        
        # 4. Penalty for diminishing returns (recently run)
        recent_modes = [e.get("mode", "") for e in uncertainty_log[-3:] if isinstance(e, dict)]
        if mode_name in recent_modes:
            # How many times recently?
            repeat_count = recent_modes.count(mode_name)
            score *= (1 - 0.3 * repeat_count)
        
        # 5. Bonus if mode matches stage objectives
        try:
            current_stage = state.run.current_stage if hasattr(state, 'run') and state.run else 1
        except:
            current_stage = 1
        stage_name = STAGE_DEFINITIONS.get(current_stage, {}).get("name", "")
        if stage_name:
            stage_keywords = {
                "Understand": ["Critical MET", "Frontier Research", "Founder Hard-Truth"],
                "Strategy": ["Strategic Operator", "Product Strategy", "Decision Clarity"],
                "Obstacles": ["Anti-Self-Sabotage", "Behavioral Economist"],
                "Build": ["Systems Architect", "High-Rigor Technical"],
                "Communicate": ["High-Rigor Writing"],
            }
            for keyword, modes in stage_keywords.items():
                if keyword.lower() in stage_name.lower():
                    if any(m in mode_name for m in modes):
                        score += 0.15
        
        # 6. ORCHESTRATOR REFLECTION BOOST (NEW)
        # If orchestrator has recommended a focus area, boost modes that align with it
        if hasattr(state, 'last_reflection') and state.last_reflection:
            recommended_focus = state.last_reflection.get('recommended_focus', '')
            if recommended_focus:
                # Match focus keywords to mode capabilities
                focus_lower = recommended_focus.lower()
                
                # Map focus keywords to modes
                focus_mode_mapping = {
                    'market': ['Frontier Research Mode', 'Product Strategy Mode'],
                    'competitive': ['Frontier Research Mode', 'Strategic Operator Mode'],
                    'competitor': ['Frontier Research Mode', 'Strategic Operator Mode'],
                    'team': ['Founder Hard-Truth Mode', 'Brutally Honest Performance Mode'],
                    'capability': ['Founder Hard-Truth Mode', 'Systems Architect Mode'],
                    'technical': ['High-Rigor Technical Mode', 'Systems Architect Mode'],
                    'feasibility': ['High-Rigor Technical Mode', 'Systems Architect Mode'],
                    'risk': ['Founder Hard-Truth Mode', 'Anti-Self-Sabotage Mode'],
                    'blind spot': ['Anti-Self-Sabotage Mode', 'Founder Hard-Truth Mode'],
                    'decision': ['Decision Clarity Mode', 'Strategic Operator Mode'],
                    'strategy': ['Strategic Operator Mode', 'Product Strategy Mode'],
                    'execution': ['Brutally Honest Performance Mode', 'Systems Architect Mode'],
                    'behavioral': ['Behavioral Economist Mode', 'Anti-Self-Sabotage Mode'],
                    'communication': ['High-Rigor Writing Mode'],
                    'clarity': ['Critical MET Mode', 'Decision Clarity Mode'],
                    'unknown': ['Critical MET Mode', 'Frontier Research Mode'],
                    'research': ['Frontier Research Mode'],
                }
                
                # Check if any focus keywords match
                for keyword, relevant_modes in focus_mode_mapping.items():
                    if keyword in focus_lower:
                        if mode_name in relevant_modes:
                            # Strong boost for direct alignment with orchestrator's recommendation
                            score += 0.25
                            break
        
        return min(1.0, max(0.0, score))
    
    def _estimate_cost(self, mode_name: str) -> float:
        """Estimate token/time cost for a mode."""
        return MODE_COSTS.get(mode_name, 0.5)
    
    def _estimate_risk(self, mode_name: str, state: RunState) -> float:
        """
        Estimate risk of derailment or noise.
        
        Risk is high when:
        - Problem is poorly defined and mode assumes clarity
        - Mode conflicts with locked constraints
        - Mode has produced low-value output recently
        """
        risk = 0.0
        
        # Safely access state fields
        problem_clarity = state.problem_clarity_score or 0.0
        uncertainty_log = state.uncertainty_log or []
        open_questions = state.open_questions or []
        key_findings = state.key_findings or []
        
        # 1. Clarity risk
        clarity_required = CLARITY_REQUIRED_MODES.get(mode_name, 0.3)
        if problem_clarity < clarity_required:
            clarity_gap = clarity_required - problem_clarity
            risk += clarity_gap * 0.5
        
        # 2. Check recent uncertainty reduction
        # If mode has poor track record, increase risk
        for entry in uncertainty_log[-5:]:
            if isinstance(entry, dict) and entry.get("mode") == mode_name:
                delta = entry.get("delta", 0)
                if delta < 0:  # Increased uncertainty
                    risk += 0.2
                elif delta < 0.05:  # Minimal reduction
                    risk += 0.1
        
        # 3. Mode-specific risks
        if mode_name == "Frontier Research Mode" and not open_questions:
            # Research without questions is risky
            risk += 0.2
        
        if mode_name == "High-Rigor Writing Mode" and len(key_findings) < 3:
            # Writing without findings is premature
            risk += 0.25
        
        return min(1.0, max(0.0, risk))
    
    def get_mode_rankings(
        self,
        run: Run,
        state: RunState,
        excluded_modes: list[str] = None,
    ) -> list[ModeScore]:
        """
        Get all mode scores ranked by final score.
        
        Useful for UI to show mode selection reasoning.
        """
        excluded = set(excluded_modes or [])
        
        all_modes = ModeRegistry.get_mode_names()
        scores = []
        
        for mode_name in all_modes:
            if mode_name in excluded:
                continue
            score = self._score_mode(mode_name, run, state)
            scores.append(score)
        
        scores.sort(key=lambda s: s.final_score, reverse=True)
        return scores


def route_with_voi(
    db: Session,
    run: Run,
    state: RunState,
    excluded_modes: list[str] = None,
) -> tuple[str, dict]:
    """
    Convenience function for VOI-based routing.
    
    Returns:
        Tuple of (mode_name, score_details)
    """
    router = VOIRouter(db)
    mode_name, score = router.select_mode(run, state, excluded_modes)
    
    return mode_name, {
        "mode_name": score.mode_name,
        "voi": score.voi,
        "cost": score.cost,
        "risk": score.risk,
        "final_score": score.final_score,
        "reasoning": score.reasoning,
    }

