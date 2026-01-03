"""
Synthesizer - Aggregates parallel mode outputs into unified insights.

This is the "Chairman" pattern from LLM Council - takes all parallel
outputs plus peer evaluations and produces a coherent synthesis.
"""

import json
import os
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

from app.orchestrator.parallel_executor import ParallelResult, aggregate_parallel_outputs
from app.orchestrator.peer_evaluator import AggregatedEvaluation


@dataclass
class SynthesizedOutput:
    """The final synthesized output from parallel execution."""
    
    # Core outputs
    unified_findings: List[str]
    locked_constraints: List[str]
    key_decisions: List[Dict[str, Any]]
    open_questions: List[Dict[str, Any]]
    
    # Attribution
    source_attribution: Dict[str, List[str]]  # insight -> modes that contributed
    
    # Confidence and conflicts
    overall_confidence: float
    resolved_conflicts: List[Dict[str, Any]]
    unresolved_conflicts: List[Dict[str, Any]]
    
    # Recommendations
    next_steps: List[str]
    suggested_modes: List[str]
    
    # Raw data
    raw_synthesis: str
    mode_contributions: Dict[str, float]  # mode -> contribution score


SYNTHESIS_PROMPT = """You are a master synthesizer, combining insights from multiple expert analyses into a coherent whole.

ORIGINAL PROBLEM:
{problem}

---

INDIVIDUAL ANALYSES:
{analyses}

---

PEER EVALUATION SUMMARY:
- Top insights by consensus: {top_insights}
- Mode rankings: {mode_scores}
- Conflicts identified: {conflicts}
- Gaps identified: {gaps}

---

Your task is to synthesize all analyses into a unified output that:
1. Combines the strongest insights from each mode
2. Resolves conflicts where possible (or clearly flag them)
3. Identifies the most important constraints and decisions
4. Surfaces the most critical open questions
5. Recommends next steps

Respond with JSON in this exact format:
{{
  "unified_findings": [
    "Finding 1 (from Mode A, B)",
    "Finding 2 (from Mode C)"
  ],
  "locked_constraints": [
    "Constraint 1",
    "Constraint 2"
  ],
  "key_decisions": [
    {{"decision": "...", "rationale": "...", "sources": ["Mode A", "Mode B"]}}
  ],
  "open_questions": [
    {{"question": "...", "priority": "critical|important|nice_to_have", "blocks": ["Decision X"]}}
  ],
  "resolved_conflicts": [
    {{"topic": "...", "resolution": "...", "reasoning": "..."}}
  ],
  "unresolved_conflicts": [
    {{"topic": "...", "positions": {{}}, "needs": "More data|User decision|Expert input"}}
  ],
  "next_steps": [
    "Step 1: ...",
    "Step 2: ..."
  ],
  "suggested_modes": ["Mode Name 1", "Mode Name 2"],
  "overall_confidence": 0.8,
  "synthesis_summary": "2-3 sentence summary of the synthesized analysis"
}}

Focus on actionable insights and clear next steps. Attribute findings to their sources."""


class Synthesizer:
    """
    Synthesizes outputs from parallel mode execution.
    
    This is the final aggregation step that produces a unified
    understanding from multiple expert perspectives.
    """
    
    def __init__(self):
        self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o")
    
    def synthesize(
        self,
        results: List[ParallelResult],
        evaluation: AggregatedEvaluation,
        problem_statement: str,
    ) -> SynthesizedOutput:
        """
        Synthesize parallel mode outputs into unified insights.
        
        Args:
            results: Results from parallel execution
            evaluation: Peer evaluation results
            problem_statement: The original problem
            
        Returns:
            SynthesizedOutput with unified insights
        """
        
        # Format analyses for synthesis
        analyses_text = self._format_analyses(results)
        
        # Format evaluation summary
        top_insights = [i["insight"][:100] for i in evaluation.top_insights[:5]]
        mode_scores = {m: f"{s:.2f}" for m, s in evaluation.mode_scores.items()}
        conflicts = [c["topic"] for c in evaluation.conflicts_to_resolve[:3]]
        gaps = evaluation.gaps_identified[:3]
        
        prompt = SYNTHESIS_PROMPT.format(
            problem=problem_statement[:1000],
            analyses=analyses_text[:5000],
            top_insights=json.dumps(top_insights),
            mode_scores=json.dumps(mode_scores),
            conflicts=json.dumps(conflicts),
            gaps=json.dumps(gaps),
        )
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a master synthesizer combining expert analyses."},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.4,
            )
            
            content = response.choices[0].message.content
            data = json.loads(content)
            
            # Build source attribution
            source_attribution = self._build_attribution(results, data)
            
            return SynthesizedOutput(
                unified_findings=data.get("unified_findings", []),
                locked_constraints=data.get("locked_constraints", []),
                key_decisions=data.get("key_decisions", []),
                open_questions=data.get("open_questions", []),
                source_attribution=source_attribution,
                overall_confidence=data.get("overall_confidence", 0.7),
                resolved_conflicts=data.get("resolved_conflicts", []),
                unresolved_conflicts=data.get("unresolved_conflicts", []),
                next_steps=data.get("next_steps", []),
                suggested_modes=data.get("suggested_modes", []),
                raw_synthesis=data.get("synthesis_summary", ""),
                mode_contributions=evaluation.mode_scores,
            )
            
        except Exception as e:
            # Fallback to simple aggregation
            return self._fallback_synthesis(results, evaluation, str(e))
    
    def _format_analyses(self, results: List[ParallelResult]) -> str:
        """Format analyses for the synthesis prompt."""
        
        parts = []
        
        for result in results:
            if not result.success or not result.output:
                continue
            
            output = result.output
            analysis_parts = [f"### {result.mode_name}"]
            
            if output.key_findings:
                analysis_parts.append("Key Findings:")
                for f in output.key_findings[:5]:
                    analysis_parts.append(f"- {f}")
            
            if output.constraints_to_lock:
                analysis_parts.append("Constraints:")
                for c in output.constraints_to_lock[:3]:
                    analysis_parts.append(f"- {c}")
            
            if output.decisions_made:
                analysis_parts.append("Decisions:")
                for d in output.decisions_made[:3]:
                    d_text = d if isinstance(d, str) else d.get("title", str(d))
                    analysis_parts.append(f"- {d_text}")
            
            if output.open_questions:
                analysis_parts.append("Open Questions:")
                for q in output.open_questions[:3]:
                    q_text = q if isinstance(q, str) else q.get("question", str(q))
                    analysis_parts.append(f"- {q_text}")
            
            parts.append("\n".join(analysis_parts))
        
        return "\n\n".join(parts)
    
    def _build_attribution(
        self,
        results: List[ParallelResult],
        synthesis_data: Dict[str, Any],
    ) -> Dict[str, List[str]]:
        """Build source attribution for synthesized findings."""
        
        attribution = {}
        
        # Simple attribution based on text matching
        for finding in synthesis_data.get("unified_findings", []):
            sources = []
            for result in results:
                if not result.success or not result.output:
                    continue
                
                # Check if this mode contributed to this finding
                output = result.output
                for kf in output.key_findings:
                    if self._texts_overlap(finding, kf):
                        sources.append(result.mode_name)
                        break
            
            attribution[finding] = list(set(sources)) if sources else ["synthesis"]
        
        return attribution
    
    def _texts_overlap(self, text1: str, text2: str, threshold: float = 0.3) -> bool:
        """Check if two texts have significant overlap."""
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return False
        
        overlap = len(words1 & words2)
        min_len = min(len(words1), len(words2))
        
        return overlap / min_len >= threshold
    
    def _fallback_synthesis(
        self,
        results: List[ParallelResult],
        evaluation: AggregatedEvaluation,
        error: str,
    ) -> SynthesizedOutput:
        """Fallback synthesis when LLM call fails."""
        
        # Simple aggregation
        aggregated = aggregate_parallel_outputs(results)
        
        unified_findings = [f["finding"] for f in aggregated["key_findings"][:10]]
        constraints = [c["constraint"] for c in aggregated["constraints"][:5]]
        
        decisions = []
        for d in aggregated["decisions"][:5]:
            decisions.append({
                "decision": d["decision"],
                "rationale": "From parallel analysis",
                "sources": [d["source_mode"]],
            })
        
        questions = []
        for q in aggregated["open_questions"][:5]:
            questions.append({
                "question": q["question"],
                "priority": "important",
                "blocks": [],
            })
        
        return SynthesizedOutput(
            unified_findings=unified_findings,
            locked_constraints=constraints,
            key_decisions=decisions,
            open_questions=questions,
            source_attribution={f: ["aggregated"] for f in unified_findings},
            overall_confidence=0.5,
            resolved_conflicts=[],
            unresolved_conflicts=evaluation.conflicts_to_resolve,
            next_steps=evaluation.recommended_followup,
            suggested_modes=[],
            raw_synthesis=f"Fallback synthesis due to: {error}",
            mode_contributions=evaluation.mode_scores,
        )
    
    def update_run_state(
        self,
        synthesis: SynthesizedOutput,
        run,
        state,
        state_manager,
    ) -> None:
        """
        Update RunState with synthesized outputs.
        
        This is where the synthesis flows back into the system.
        """
        
        # Add unified findings as key findings
        for finding in synthesis.unified_findings:
            state_manager.add_key_finding(
                state,
                finding,
                "synthesis",
                synthesis.overall_confidence,
            )
        
        # Lock constraints
        for constraint in synthesis.locked_constraints:
            state_manager.add_binding_constraint(
                state,
                constraint,
                "synthesis",
                synthesis.overall_confidence,
            )
        
        # Add open questions
        for q in synthesis.open_questions:
            priority_to_voi = {"critical": 0.9, "important": 0.7, "nice_to_have": 0.4}
            voi = priority_to_voi.get(q.get("priority", "important"), 0.5)
            
            state_manager.add_open_question(
                state,
                q["question"],
                voi,
                q.get("blocks", []),
                "synthesis",
            )
        
        # Add unresolved conflicts as unknowns
        for conflict in synthesis.unresolved_conflicts:
            state_manager.flag_unknown_unknown(
                state,
                f"Conflict: {conflict['topic']} - {conflict.get('needs', 'resolution needed')}",
                "synthesis",
            )


def quick_synthesis(
    results: List[ParallelResult],
) -> Dict[str, Any]:
    """
    Quick synthesis without LLM call.
    
    For fast aggregation when full synthesis isn't needed.
    """
    
    aggregated = aggregate_parallel_outputs(results)
    
    return {
        "findings": aggregated["key_findings"][:10],
        "constraints": aggregated["constraints"][:5],
        "decisions": aggregated["decisions"][:5],
        "questions": aggregated["open_questions"][:5],
        "insights": aggregated["insights"][:20],
        "successful_modes": aggregated["successful_modes"],
        "failed_modes": aggregated["failed_modes"],
    }

