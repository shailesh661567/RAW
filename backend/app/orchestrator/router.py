"""Mode Router - Intelligent routing to the appropriate mode."""

import re
from typing import Optional

from app.modes.base import ModeInput, ObjectiveType
from app.modes.registry import ModeRegistry, STAGE_DEFINITIONS


class ModeRouter:
    """
    Routes problems to the appropriate mode based on context, objective, and stage.
    
    Uses a combination of:
    1. Explicit objective matching
    2. Keyword detection in context
    3. Stage-appropriate mode selection
    4. Fallback to Critical MET for ambiguous cases
    """
    
    # Keywords that suggest specific modes
    MODE_KEYWORDS = {
        "Critical MET Mode": [
            "unclear", "complex", "multidimensional", "multiple stakeholders",
            "mixed incentives", "don't know", "unsure", "confused",
        ],
        "Strategic Operator Mode": [
            "market", "gtm", "go-to-market", "competitive", "business model",
            "moat", "positioning", "strategy", "company", "investors",
        ],
        "Frontier Research Mode": [
            "research", "explore", "understand", "white space", "novel",
            "framework", "theory", "domain", "technology", "frontier",
        ],
        "Founder Hard-Truth Mode": [
            "stuck", "denial", "avoiding", "bullshit", "honest", "truth",
            "deluding", "conflicted", "identity", "fear",
        ],
        "Brutally Honest Performance Mode": [
            "execute", "productivity", "today", "daily", "routine", "habit",
            "procrastinating", "momentum", "discipline", "action",
        ],
        "Anti-Self-Sabotage Mode": [
            "pattern", "loop", "repeating", "self-sabotage", "keep doing",
            "cycle", "destructive", "subconscious",
        ],
        "Systems Architect Mode": [
            "system", "process", "workflow", "architecture", "pipeline",
            "automation", "scale", "structure", "design",
        ],
        "High-Rigor Writing Mode": [
            "write", "writing", "edit", "memo", "essay", "pitch", "deck",
            "communicate", "articulate", "persuade",
        ],
        "High-Rigor Technical Mode": [
            "algorithm", "technical", "code", "ml", "machine learning",
            "math", "proof", "complexity", "implementation", "engineering",
        ],
        "Decision Clarity Mode": [
            "decide", "decision", "choose", "options", "choice", "either",
            "or", "trade-off", "pivot", "should i",
        ],
        "Behavioral Economist Mode": [
            "incentive", "bias", "behavior", "habit", "irrational",
            "motivation", "why do i", "nudge", "reward",
        ],
        "Product Strategy Mode": [
            "product", "build", "v0", "v1", "mvp", "pmf", "wedge",
            "user", "feature", "roadmap", "ship",
        ],
    }
    
    # Objective to mode mapping
    OBJECTIVE_MODE_MAP = {
        ObjectiveType.DECIDE: ["Decision Clarity Mode", "Critical MET Mode"],
        ObjectiveType.EXPLORE: ["Frontier Research Mode", "Critical MET Mode"],
        ObjectiveType.BUILD_PRODUCT: ["Product Strategy Mode", "Systems Architect Mode"],
        ObjectiveType.DESIGN_SYSTEM: ["Systems Architect Mode", "High-Rigor Technical Mode"],
        ObjectiveType.NEGOTIATE: ["Strategic Operator Mode", "Behavioral Economist Mode"],
        ObjectiveType.RESOLVE_BLOCK: ["Founder Hard-Truth Mode", "Anti-Self-Sabotage Mode"],
        ObjectiveType.PREPARE_MEETING: ["Strategic Operator Mode", "High-Rigor Writing Mode"],
        ObjectiveType.WRITE_HIGH_STAKES: ["High-Rigor Writing Mode"],
        ObjectiveType.EXECUTE: ["Brutally Honest Performance Mode", "Systems Architect Mode"],
        ObjectiveType.ANALYZE_TECH: ["High-Rigor Technical Mode", "Frontier Research Mode"],
        ObjectiveType.UNDERSTAND_BEHAVIOR: ["Behavioral Economist Mode", "Anti-Self-Sabotage Mode"],
    }
    
    @classmethod
    def route(
        cls,
        input_data: ModeInput,
        current_stage: int = 1,
        excluded_modes: Optional[list[str]] = None,
    ) -> str:
        """
        Route to the most appropriate mode given the input.
        
        Args:
            input_data: The user's input data
            current_stage: Current pipeline stage (1-5)
            excluded_modes: Modes to exclude from consideration
            
        Returns:
            Name of the selected mode
        """
        excluded_modes = excluded_modes or []
        
        # Get candidate modes for this stage
        stage_modes = STAGE_DEFINITIONS.get(current_stage, {}).get("modes", [])
        
        # Score each candidate mode
        scores: dict[str, float] = {}
        
        for mode_name in stage_modes:
            if mode_name in excluded_modes:
                continue
            
            score = cls._score_mode(mode_name, input_data)
            scores[mode_name] = score
        
        # If no stage modes match well, consider all modes
        if not scores or max(scores.values()) < 0.3:
            all_modes = ModeRegistry.get_mode_names()
            for mode_name in all_modes:
                if mode_name in excluded_modes:
                    continue
                if mode_name not in scores:
                    scores[mode_name] = cls._score_mode(mode_name, input_data) * 0.8  # Slight penalty for out-of-stage
        
        if not scores:
            # Ultimate fallback
            return "Critical MET Mode"
        
        # Return highest scoring mode
        best_mode = max(scores, key=lambda k: scores[k])
        
        # If score is too low, default to Critical MET
        if scores[best_mode] < 0.2:
            return "Critical MET Mode"
        
        return best_mode
    
    @classmethod
    def _score_mode(cls, mode_name: str, input_data: ModeInput) -> float:
        """Score how well a mode matches the input."""
        score = 0.0
        
        # 1. Check objective match (highest weight)
        for objective in input_data.objective:
            if objective in cls.OBJECTIVE_MODE_MAP:
                preferred_modes = cls.OBJECTIVE_MODE_MAP[objective]
                if mode_name in preferred_modes:
                    # First choice gets higher score
                    position = preferred_modes.index(mode_name)
                    score += 0.5 * (1 - position * 0.2)
        
        # 2. Check keyword match in context
        context_lower = input_data.context_dump.lower()
        if input_data.user_query:
            context_lower += " " + input_data.user_query.lower()
        
        keywords = cls.MODE_KEYWORDS.get(mode_name, [])
        keyword_matches = sum(1 for kw in keywords if kw in context_lower)
        if keywords:
            score += 0.3 * (keyword_matches / len(keywords))
        
        # 3. Check risk profile alignment
        stakes = input_data.risk_profile.get("stakes", [])
        stakes_str = " ".join(str(s).lower() for s in stakes)
        
        if "identity" in stakes_str or "personal" in stakes_str:
            if mode_name in ["Founder Hard-Truth Mode", "Anti-Self-Sabotage Mode"]:
                score += 0.1
        if "money" in stakes_str or "business" in stakes_str:
            if mode_name in ["Strategic Operator Mode", "Product Strategy Mode"]:
                score += 0.1
        if "technical" in stakes_str or "engineering" in stakes_str:
            if mode_name in ["High-Rigor Technical Mode", "Systems Architect Mode"]:
                score += 0.1
        
        return min(score, 1.0)  # Cap at 1.0
    
    @classmethod
    def suggest_next_mode(
        cls,
        current_mode: str,
        output_recommendation: Optional[str],
        current_stage: int,
    ) -> tuple[str, int]:
        """
        Suggest the next mode and stage based on current output.
        
        Returns:
            Tuple of (next_mode_name, next_stage)
        """
        # If mode output explicitly recommends a next mode, use it
        if output_recommendation:
            mode = ModeRegistry.get_mode(output_recommendation)
            if mode:
                # Find which stage this mode belongs to
                next_stage = mode.stages[0] if mode.stages else current_stage
                return output_recommendation, next_stage
        
        # Otherwise, progress through stages
        next_stage = min(current_stage + 1, 5)
        
        # Get default mode for next stage
        stage_info = STAGE_DEFINITIONS.get(next_stage)
        if stage_info and stage_info["modes"]:
            return stage_info["modes"][0], next_stage
        
        # Fallback
        return "Critical MET Mode", current_stage
    
    @classmethod
    def get_routing_explanation(cls, mode_name: str, input_data: ModeInput) -> str:
        """Explain why a particular mode was selected."""
        mode = ModeRegistry.get_mode(mode_name)
        if not mode:
            return f"Unknown mode: {mode_name}"
        
        reasons = []
        
        # Check objectives
        for objective in input_data.objective:
            if objective in cls.OBJECTIVE_MODE_MAP:
                if mode_name in cls.OBJECTIVE_MODE_MAP[objective]:
                    reasons.append(f"Your objective '{objective.value}' maps to this mode")
        
        # Check keywords
        context_lower = input_data.context_dump.lower()
        keywords = cls.MODE_KEYWORDS.get(mode_name, [])
        matched_keywords = [kw for kw in keywords if kw in context_lower]
        if matched_keywords:
            reasons.append(f"Detected keywords: {', '.join(matched_keywords[:3])}")
        
        # Add mode description
        reasons.append(f"Mode purpose: {mode.description}")
        
        return " | ".join(reasons) if reasons else "Default selection"



