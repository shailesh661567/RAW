"""
Peer Evaluator - Modes evaluate each other's outputs.

Adapted from LLM Council's Stage 2 where models rank and critique
each other's responses. This helps identify:
- Which insights are most valuable
- Where modes disagree
- What's missing from the analysis
"""

import asyncio
import json
import os
import re
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

from app.orchestrator.parallel_executor import ParallelResult


@dataclass
class PeerEvaluation:
    """A single peer evaluation result."""
    evaluator_mode: str  # Which mode did the evaluation
    rankings: List[str]  # Ordered list of mode names, best first
    critiques: Dict[str, str]  # mode_name -> critique
    consensus_points: List[str]  # Points where modes agreed
    conflicts: List[Dict[str, Any]]  # Disagreements between modes
    missing: List[str]  # What's missing from the analysis
    confidence: float  # Evaluator's confidence in their ranking


@dataclass
class AggregatedEvaluation:
    """Aggregated evaluation across all peer evaluations."""
    mode_scores: Dict[str, float]  # Average rank score per mode
    top_insights: List[Dict[str, Any]]  # Best insights with sources
    conflicts_to_resolve: List[Dict[str, Any]]  # Unresolved disagreements
    gaps_identified: List[str]  # Missing elements
    recommended_followup: List[str]  # Suggested next steps


EVALUATION_PROMPT = """You are a critical evaluator reviewing multiple analyses of the same problem.

ORIGINAL PROBLEM:
{problem}

You are reviewing these analyses (anonymized as Analysis A, B, C, etc.):

{analyses}

---

Your task is to evaluate each analysis and provide:

1. RANKINGS: Rank the analyses from best to worst based on:
   - Insight depth and novelty
   - Actionability of recommendations
   - Rigor of reasoning
   - Identification of risks and unknowns

2. CRITIQUES: For each analysis, what does it do well and what does it miss?

3. CONSENSUS: What points do multiple analyses agree on? (These are likely true)

4. CONFLICTS: Where do analyses disagree? (These need resolution)

5. MISSING: What should have been analyzed but wasn't?

Respond with JSON in this exact format:
{{
  "rankings": ["Analysis A", "Analysis B", "Analysis C"],
  "critiques": {{
    "Analysis A": "Strengths: ... Weaknesses: ...",
    "Analysis B": "Strengths: ... Weaknesses: ..."
  }},
  "consensus": ["point 1", "point 2"],
  "conflicts": [
    {{"topic": "...", "positions": {{"Analysis A": "...", "Analysis B": "..."}}}}
  ],
  "missing": ["gap 1", "gap 2"],
  "confidence": 0.8
}}

Be rigorous and objective in your evaluation."""


class PeerEvaluator:
    """
    Evaluates outputs from parallel modes against each other.
    
    This is the key mechanism for:
    1. Identifying the strongest insights
    2. Finding disagreements that need resolution
    3. Discovering gaps in the analysis
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o")
    
    async def evaluate_parallel_outputs(
        self,
        results: List[ParallelResult],
        problem_statement: str,
        num_evaluators: int = 2,
    ) -> AggregatedEvaluation:
        """
        Have multiple evaluators rank the parallel outputs.
        
        Args:
            results: Results from parallel mode execution
            problem_statement: The original problem
            num_evaluators: Number of evaluation passes (for reliability)
            
        Returns:
            Aggregated evaluation across all evaluators
        """
        
        # Filter to successful results
        successful = [r for r in results if r.success and r.output]
        
        if len(successful) < 2:
            # Not enough to compare
            return self._create_trivial_evaluation(successful)
        
        # Create anonymized analyses
        analyses, label_to_mode = self._anonymize_analyses(successful)
        
        # Run multiple evaluations
        evaluations = await asyncio.gather(*[
            self._run_single_evaluation(problem_statement, analyses, label_to_mode)
            for _ in range(num_evaluators)
        ])
        
        # Aggregate evaluations
        return self._aggregate_evaluations(evaluations, label_to_mode)
    
    def _anonymize_analyses(
        self,
        results: List[ParallelResult],
    ) -> Tuple[str, Dict[str, str]]:
        """
        Anonymize analyses as Analysis A, B, C, etc.
        
        This prevents bias from mode names.
        """
        labels = [chr(65 + i) for i in range(len(results))]  # A, B, C...
        label_to_mode = {}
        
        analyses_parts = []
        
        for label, result in zip(labels, results):
            label_to_mode[f"Analysis {label}"] = result.mode_name
            
            # Extract key content from output
            output = result.output
            content_parts = []
            
            if output.structured_output:
                for key, value in output.structured_output.items():
                    if isinstance(value, str) and len(value) > 50:
                        content_parts.append(f"**{key}**: {value[:500]}...")
            
            if output.key_findings:
                content_parts.append("**Key Findings:**")
                for f in output.key_findings[:5]:
                    content_parts.append(f"- {f}")
            
            if output.constraints_to_lock:
                content_parts.append("**Constraints:**")
                for c in output.constraints_to_lock[:3]:
                    content_parts.append(f"- {c}")
            
            if output.decisions_made:
                content_parts.append("**Decisions:**")
                for d in output.decisions_made[:3]:
                    d_text = d if isinstance(d, str) else d.get("title", str(d))
                    content_parts.append(f"- {d_text}")
            
            analysis_text = "\n".join(content_parts) if content_parts else output.raw_response[:1000]
            
            analyses_parts.append(f"### Analysis {label}\n{analysis_text}\n")
        
        return "\n\n".join(analyses_parts), label_to_mode
    
    async def _run_single_evaluation(
        self,
        problem: str,
        analyses: str,
        label_to_mode: Dict[str, str],
    ) -> PeerEvaluation:
        """Run a single evaluation pass."""
        
        prompt = EVALUATION_PROMPT.format(
            problem=problem[:1000],
            analyses=analyses[:4000],
        )
        
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a rigorous analytical evaluator."},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
            )
            
            content = response.choices[0].message.content
            data = json.loads(content)
            
            # Convert anonymized labels back to mode names
            rankings = [
                label_to_mode.get(r, r)
                for r in data.get("rankings", [])
            ]
            
            critiques = {
                label_to_mode.get(k, k): v
                for k, v in data.get("critiques", {}).items()
            }
            
            # Process conflicts
            conflicts = []
            for conflict in data.get("conflicts", []):
                processed = {
                    "topic": conflict.get("topic", ""),
                    "positions": {
                        label_to_mode.get(k, k): v
                        for k, v in conflict.get("positions", {}).items()
                    }
                }
                conflicts.append(processed)
            
            return PeerEvaluation(
                evaluator_mode="peer_evaluator",
                rankings=rankings,
                critiques=critiques,
                consensus_points=data.get("consensus", []),
                conflicts=conflicts,
                missing=data.get("missing", []),
                confidence=data.get("confidence", 0.7),
            )
            
        except Exception as e:
            # Return empty evaluation on error
            return PeerEvaluation(
                evaluator_mode="peer_evaluator",
                rankings=[],
                critiques={},
                consensus_points=[],
                conflicts=[],
                missing=[f"Evaluation failed: {str(e)}"],
                confidence=0.0,
            )
    
    def _aggregate_evaluations(
        self,
        evaluations: List[PeerEvaluation],
        label_to_mode: Dict[str, str],
    ) -> AggregatedEvaluation:
        """Aggregate multiple evaluations into a single result."""
        
        # Calculate average ranks
        mode_ranks: Dict[str, List[int]] = {}
        for mode in label_to_mode.values():
            mode_ranks[mode] = []
        
        for eval in evaluations:
            for i, mode in enumerate(eval.rankings, start=1):
                if mode in mode_ranks:
                    mode_ranks[mode].append(i)
        
        mode_scores = {}
        for mode, ranks in mode_ranks.items():
            if ranks:
                # Lower rank = better, so invert for score
                avg_rank = sum(ranks) / len(ranks)
                max_rank = len(mode_ranks)
                mode_scores[mode] = (max_rank - avg_rank + 1) / max_rank
            else:
                mode_scores[mode] = 0.5
        
        # Collect consensus points
        consensus_counts: Dict[str, int] = {}
        for eval in evaluations:
            for point in eval.consensus_points:
                consensus_counts[point] = consensus_counts.get(point, 0) + 1
        
        # Points mentioned by multiple evaluators are more reliable
        top_insights = [
            {"insight": point, "mentions": count, "confidence": count / len(evaluations)}
            for point, count in sorted(consensus_counts.items(), key=lambda x: x[1], reverse=True)
        ]
        
        # Collect conflicts
        all_conflicts = []
        for eval in evaluations:
            all_conflicts.extend(eval.conflicts)
        
        # Collect gaps
        all_gaps = set()
        for eval in evaluations:
            all_gaps.update(eval.missing)
        
        # Recommend followup
        recommended = []
        if all_gaps:
            recommended.append(f"Address gaps: {', '.join(list(all_gaps)[:3])}")
        if all_conflicts:
            recommended.append(f"Resolve {len(all_conflicts)} conflicts identified")
        
        # Add low-scoring modes as areas needing attention
        low_scoring = [m for m, s in mode_scores.items() if s < 0.5]
        if low_scoring:
            recommended.append(f"Consider re-running or skipping: {', '.join(low_scoring)}")
        
        return AggregatedEvaluation(
            mode_scores=mode_scores,
            top_insights=top_insights,
            conflicts_to_resolve=all_conflicts,
            gaps_identified=list(all_gaps),
            recommended_followup=recommended,
        )
    
    def _create_trivial_evaluation(
        self,
        results: List[ParallelResult],
    ) -> AggregatedEvaluation:
        """Create evaluation for 0-1 results (trivial case)."""
        
        mode_scores = {}
        insights = []
        
        for result in results:
            mode_scores[result.mode_name] = 1.0
            if result.output:
                for finding in result.output.key_findings[:3]:
                    insights.append({
                        "insight": finding,
                        "source": result.mode_name,
                        "confidence": 0.7,
                    })
        
        return AggregatedEvaluation(
            mode_scores=mode_scores,
            top_insights=insights,
            conflicts_to_resolve=[],
            gaps_identified=["Only one mode completed - limited validation"],
            recommended_followup=["Run additional modes for validation"],
        )


def identify_conflicts(
    evaluations: List[PeerEvaluation],
) -> List[Dict[str, Any]]:
    """
    Identify and prioritize conflicts that need resolution.
    
    Conflicts are prioritized by:
    1. How many evaluators flagged them
    2. How different the positions are
    3. How important the topic is
    """
    
    conflict_counts: Dict[str, List[Dict]] = {}
    
    for eval in evaluations:
        for conflict in eval.conflicts:
            topic = conflict.get("topic", "unknown")
            if topic not in conflict_counts:
                conflict_counts[topic] = []
            conflict_counts[topic].append(conflict)
    
    prioritized = []
    for topic, conflicts in sorted(
        conflict_counts.items(),
        key=lambda x: len(x[1]),
        reverse=True
    ):
        # Merge positions from all instances
        all_positions = {}
        for c in conflicts:
            all_positions.update(c.get("positions", {}))
        
        prioritized.append({
            "topic": topic,
            "severity": len(conflicts) / len(evaluations),
            "positions": all_positions,
            "needs_resolution": len(all_positions) > 1,
        })
    
    return prioritized

