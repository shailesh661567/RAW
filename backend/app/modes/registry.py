"""Mode Registry - Central registry for all cognitive modes."""

from typing import Optional

from app.modes.base import BaseMode
from app.modes.critical_met import CriticalMETMode
from app.modes.strategic_operator import StrategicOperatorMode
from app.modes.frontier_research import FrontierResearchMode
from app.modes.founder_hard_truth import FounderHardTruthMode
from app.modes.performance import PerformanceMode
from app.modes.anti_self_sabotage import AntiSelfSabotageMode
from app.modes.systems_architect import SystemsArchitectMode
from app.modes.high_rigor_writing import HighRigorWritingMode
from app.modes.high_rigor_technical import HighRigorTechnicalMode
from app.modes.decision_clarity import DecisionClarityMode
from app.modes.behavioral_economist import BehavioralEconomistMode
from app.modes.product_strategy import ProductStrategyMode


class ModeRegistry:
    """
    Central registry for all cognitive modes.
    
    Provides access to mode instances and metadata for routing and execution.
    """
    
    _modes: dict[str, BaseMode] = {}
    _initialized: bool = False
    
    @classmethod
    def initialize(cls) -> None:
        """Initialize all modes in the registry."""
        if cls._initialized:
            return
        
        mode_classes = [
            CriticalMETMode,
            StrategicOperatorMode,
            FrontierResearchMode,
            FounderHardTruthMode,
            PerformanceMode,
            AntiSelfSabotageMode,
            SystemsArchitectMode,
            HighRigorWritingMode,
            HighRigorTechnicalMode,
            DecisionClarityMode,
            BehavioralEconomistMode,
            ProductStrategyMode,
        ]
        
        for mode_class in mode_classes:
            mode = mode_class()
            cls._modes[mode.name] = mode
        
        cls._initialized = True
    
    @classmethod
    def get_mode(cls, name: str) -> Optional[BaseMode]:
        """Get a mode by name."""
        cls.initialize()
        return cls._modes.get(name)
    
    @classmethod
    def get_all_modes(cls) -> dict[str, BaseMode]:
        """Get all registered modes."""
        cls.initialize()
        return cls._modes.copy()
    
    @classmethod
    def get_modes_for_stage(cls, stage: int) -> list[BaseMode]:
        """Get all modes that can be used in a given stage."""
        cls.initialize()
        return [mode for mode in cls._modes.values() if stage in mode.stages]
    
    @classmethod
    def get_mode_names(cls) -> list[str]:
        """Get list of all mode names."""
        cls.initialize()
        return list(cls._modes.keys())
    
    @classmethod
    def get_mode_info(cls) -> list[dict]:
        """Get info about all modes for API responses."""
        cls.initialize()
        return [
            {
                "name": mode.name,
                "description": mode.description,
                "identity": mode.identity,
                "use_when": mode.use_when,
                "stages": mode.stages,
                "output_sections": mode.output_sections,
                "tone": mode.tone,
                "harshness": mode.harshness,
            }
            for mode in cls._modes.values()
        ]


# Stage definitions for the orchestrator
STAGE_DEFINITIONS = {
    1: {
        "name": "Understand the Problem",
        "description": "Clarify what we're actually solving",
        "modes": ["Critical MET Mode", "Decision Clarity Mode", "Founder Hard-Truth Mode", "Frontier Research Mode"],
        "output": "problem definition + insight",
    },
    2: {
        "name": "Generate Strategy",
        "description": "Formulate the approach",
        "modes": ["Strategic Operator Mode", "Product Strategy Mode", "Systems Architect Mode"],
        "output": "solution architecture or strategy",
    },
    3: {
        "name": "Remove Obstacles",
        "description": "Clear blockers and align incentives",
        "modes": ["Anti-Self-Sabotage Mode", "Behavioral Economist Mode", "Founder Hard-Truth Mode"],
        "output": "biases removed + incentives aligned",
    },
    4: {
        "name": "Build Systems + Implementation",
        "description": "Create execution infrastructure",
        "modes": ["Systems Architect Mode", "Brutally Honest Performance Mode", "High-Rigor Technical Mode"],
        "output": "execution system + daily plan",
    },
    5: {
        "name": "Communicate",
        "description": "Articulate clearly",
        "modes": ["High-Rigor Writing Mode"],
        "output": "clear, world-class writing or presentation",
    },
}


def get_mode(name: str) -> Optional[BaseMode]:
    """Convenience function to get a mode by name."""
    return ModeRegistry.get_mode(name)



