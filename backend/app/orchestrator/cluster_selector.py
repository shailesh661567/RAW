"""
Cluster Selector - VOI-based selection of complementary modes for parallel execution.

Selects 2-4 modes that:
1. Have high VOI for the current problem
2. Are complementary (not redundant)
3. Can run in parallel (don't depend on each other's output)
"""

from typing import List, Dict, Set, Tuple, Optional
from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.storage.models import Run, RunState
from app.modes.registry import ModeRegistry


@dataclass
class ModeCluster:
    """A cluster of modes selected for parallel execution."""
    modes: List[str]
    total_voi: float
    rationale: str
    stage: str  # "exploration", "analysis", "synthesis"


# Mode categories for clustering
MODE_CATEGORIES = {
    "exploration": [
        "Critical MET Mode",
        "Strategic Operator Mode",
        "Frontier Research Mode",
    ],
    "critique": [
        "Founder Hard-Truth Mode",
        "Brutally Honest Performance Mode",
        "Anti-Self-Sabotage Mode",
    ],
    "technical": [
        "Systems Architect Mode",
        "High-Rigor Technical Mode",
    ],
    "decision": [
        "Decision Clarity Mode",
        "Behavioral Economist Mode",
    ],
    "synthesis": [
        "High-Rigor Writing Mode",
        "Product Strategy Mode",
    ],
}

# Which modes work well together (synergy matrix)
MODE_SYNERGY = {
    ("Critical MET Mode", "Strategic Operator Mode"): 0.9,
    ("Critical MET Mode", "Frontier Research Mode"): 0.8,
    ("Strategic Operator Mode", "Product Strategy Mode"): 0.85,
    ("Founder Hard-Truth Mode", "Anti-Self-Sabotage Mode"): 0.7,
    ("Systems Architect Mode", "High-Rigor Technical Mode"): 0.8,
    ("Decision Clarity Mode", "Behavioral Economist Mode"): 0.85,
    ("Frontier Research Mode", "Product Strategy Mode"): 0.75,
}

# Modes that are redundant together (should not run in same cluster)
MODE_CONFLICTS = {
    ("Founder Hard-Truth Mode", "Anti-Self-Sabotage Mode"),  # Too similar
    ("High-Rigor Writing Mode", "High-Rigor Technical Mode"),  # Conflicting focus
}

# VOI estimates by mode (default values, override with actual VOI calculation)
DEFAULT_VOI = {
    "Critical MET Mode": 0.85,
    "Strategic Operator Mode": 0.80,
    "Frontier Research Mode": 0.75,
    "Founder Hard-Truth Mode": 0.70,
    "Brutally Honest Performance Mode": 0.65,
    "Anti-Self-Sabotage Mode": 0.60,
    "Systems Architect Mode": 0.75,
    "High-Rigor Writing Mode": 0.65,
    "High-Rigor Technical Mode": 0.70,
    "Decision Clarity Mode": 0.80,
    "Behavioral Economist Mode": 0.70,
    "Product Strategy Mode": 0.75,
}


class ClusterSelector:
    """Selects clusters of complementary modes for parallel execution."""
    
    def __init__(self, db: Session):
        self.db = db
    
    def select_cluster(
        self,
        run: Run,
        state: Optional[RunState] = None,
        excluded_modes: Optional[List[str]] = None,
        min_modes: int = 2,
        max_modes: int = 4,
    ) -> ModeCluster:
        """
        Select a cluster of modes for parallel execution.
        
        Args:
            run: The current run
            state: Optional RunState for context
            excluded_modes: Modes to exclude (already run)
            min_modes: Minimum modes in cluster
            max_modes: Maximum modes in cluster
            
        Returns:
            ModeCluster with selected modes
        """
        excluded = set(excluded_modes or [])
        
        # Get all available modes
        all_modes = ModeRegistry.list_modes()
        available = [m for m in all_modes if m not in excluded]
        
        if len(available) < min_modes:
            # Not enough modes available, return what we have
            return ModeCluster(
                modes=available[:max_modes],
                total_voi=sum(DEFAULT_VOI.get(m, 0.5) for m in available[:max_modes]),
                rationale="Limited modes available",
                stage="mixed",
            )
        
        # Calculate VOI for each mode
        mode_voi = self._calculate_voi(available, run, state)
        
        # Determine which stage we're in
        stage = self._determine_stage(run, state)
        
        # Get candidate modes for this stage
        candidates = self._get_stage_candidates(stage, available, mode_voi)
        
        # Select complementary modes
        cluster = self._select_complementary(
            candidates, min_modes, max_modes, mode_voi
        )
        
        return ModeCluster(
            modes=cluster,
            total_voi=sum(mode_voi.get(m, 0.5) for m in cluster),
            rationale=self._generate_rationale(cluster, stage, mode_voi),
            stage=stage,
        )
    
    def _calculate_voi(
        self,
        modes: List[str],
        run: Run,
        state: Optional[RunState],
    ) -> Dict[str, float]:
        """Calculate Value of Information for each mode."""
        
        voi_scores = {}
        
        for mode in modes:
            base_voi = DEFAULT_VOI.get(mode, 0.5)
            
            # Adjust based on state
            if state:
                # Boost exploration modes if clarity is low
                if mode in MODE_CATEGORIES["exploration"]:
                    if state.problem_clarity_score < 0.5:
                        base_voi *= 1.2
                
                # Boost decision modes if there are decisions queued
                if mode in MODE_CATEGORIES["decision"]:
                    if state.decision_queue:
                        base_voi *= 1.15
                
                # Boost critique modes if we have findings
                if mode in MODE_CATEGORIES["critique"]:
                    if state.key_findings:
                        base_voi *= 1.1
                
                # Boost technical modes for technical problems
                if mode in MODE_CATEGORIES["technical"]:
                    # Check if problem mentions technical keywords
                    tech_keywords = ["technical", "architecture", "system", "code", "engineering"]
                    if any(kw in state.current_problem_statement.lower() for kw in tech_keywords):
                        base_voi *= 1.2
            
            voi_scores[mode] = min(1.0, base_voi)
        
        return voi_scores
    
    def _determine_stage(
        self,
        run: Run,
        state: Optional[RunState],
    ) -> str:
        """Determine which stage of analysis we're in."""
        
        if state is None:
            return "exploration"
        
        # Early stage: low clarity, few findings
        if state.problem_clarity_score < 0.5:
            return "exploration"
        
        # Middle stage: have findings, need analysis
        if len(state.key_findings) > 0 and len(state.binding_constraints) < 3:
            return "analysis"
        
        # Late stage: ready for decisions and synthesis
        if state.decision_queue or state.termination_ready:
            return "synthesis"
        
        return "analysis"
    
    def _get_stage_candidates(
        self,
        stage: str,
        available: List[str],
        mode_voi: Dict[str, float],
    ) -> List[str]:
        """Get candidate modes appropriate for the current stage."""
        
        stage_priority = {
            "exploration": ["exploration", "critique", "technical"],
            "analysis": ["technical", "decision", "critique"],
            "synthesis": ["synthesis", "decision", "technical"],
        }
        
        priorities = stage_priority.get(stage, ["exploration", "analysis"])
        
        candidates = []
        for category in priorities:
            for mode in MODE_CATEGORIES.get(category, []):
                if mode in available:
                    candidates.append(mode)
        
        # Also add any high-VOI modes not in the priority list
        for mode in available:
            if mode not in candidates and mode_voi.get(mode, 0) >= 0.7:
                candidates.append(mode)
        
        # Sort by VOI
        candidates.sort(key=lambda m: mode_voi.get(m, 0), reverse=True)
        
        return candidates
    
    def _select_complementary(
        self,
        candidates: List[str],
        min_modes: int,
        max_modes: int,
        mode_voi: Dict[str, float],
    ) -> List[str]:
        """Select complementary modes avoiding conflicts."""
        
        selected = []
        categories_used: Set[str] = set()
        
        for mode in candidates:
            if len(selected) >= max_modes:
                break
            
            # Check for conflicts
            has_conflict = False
            for existing in selected:
                pair = tuple(sorted([mode, existing]))
                if pair in MODE_CONFLICTS:
                    has_conflict = True
                    break
            
            if has_conflict:
                continue
            
            # Try to get diversity by category
            mode_category = None
            for category, modes in MODE_CATEGORIES.items():
                if mode in modes:
                    mode_category = category
                    break
            
            # If we already have a mode from this category, be more selective
            if mode_category in categories_used:
                # Only add if it has high synergy with existing modes
                has_synergy = False
                for existing in selected:
                    pair = tuple(sorted([mode, existing]))
                    if MODE_SYNERGY.get(pair, 0) >= 0.7:
                        has_synergy = True
                        break
                
                if not has_synergy and len(selected) >= min_modes:
                    continue
            
            selected.append(mode)
            if mode_category:
                categories_used.add(mode_category)
        
        return selected[:max_modes]
    
    def _generate_rationale(
        self,
        cluster: List[str],
        stage: str,
        mode_voi: Dict[str, float],
    ) -> str:
        """Generate human-readable rationale for the cluster selection."""
        
        if not cluster:
            return "No modes selected"
        
        parts = [f"Stage: {stage}. Selected {len(cluster)} modes:"]
        
        for mode in cluster:
            voi = mode_voi.get(mode, 0.5)
            parts.append(f"- {mode} (VOI: {voi:.2f})")
        
        # Add synergy note if applicable
        synergies = []
        for i, m1 in enumerate(cluster):
            for m2 in cluster[i+1:]:
                pair = tuple(sorted([m1, m2]))
                if pair in MODE_SYNERGY:
                    synergies.append(f"{m1} + {m2}")
        
        if synergies:
            parts.append(f"Synergies: {', '.join(synergies)}")
        
        return " ".join(parts)
    
    def get_cluster_options(
        self,
        run: Run,
        state: Optional[RunState] = None,
        excluded_modes: Optional[List[str]] = None,
        num_options: int = 3,
    ) -> List[ModeCluster]:
        """
        Get multiple cluster options for user selection.
        
        Returns multiple possible clusters with different trade-offs.
        """
        excluded = set(excluded_modes or [])
        all_modes = ModeRegistry.list_modes()
        available = [m for m in all_modes if m not in excluded]
        
        mode_voi = self._calculate_voi(available, run, state)
        
        options = []
        
        # Option 1: High VOI cluster
        high_voi_modes = sorted(available, key=lambda m: mode_voi.get(m, 0), reverse=True)[:4]
        options.append(ModeCluster(
            modes=high_voi_modes,
            total_voi=sum(mode_voi.get(m, 0) for m in high_voi_modes),
            rationale="Maximum information gain",
            stage="mixed",
        ))
        
        # Option 2: Stage-appropriate cluster
        stage = self._determine_stage(run, state)
        stage_cluster = self.select_cluster(run, state, list(excluded), 2, 4)
        if stage_cluster.modes != high_voi_modes:
            options.append(stage_cluster)
        
        # Option 3: Diverse cluster (one from each category)
        diverse = []
        for category, modes in MODE_CATEGORIES.items():
            for mode in modes:
                if mode in available and mode not in diverse:
                    diverse.append(mode)
                    break
        diverse = diverse[:4]
        if diverse and diverse != high_voi_modes:
            options.append(ModeCluster(
                modes=diverse,
                total_voi=sum(mode_voi.get(m, 0) for m in diverse),
                rationale="Diverse perspectives",
                stage="mixed",
            ))
        
        return options[:num_options]



