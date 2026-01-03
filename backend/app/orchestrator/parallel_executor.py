"""
Parallel Executor - Runs multiple modes simultaneously.

Adapted from the LLM Council pattern of using asyncio.gather()
to execute multiple LLM calls in parallel.
"""

import asyncio
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import os
import json
from dotenv import load_dotenv
from openai import AsyncOpenAI
from sqlalchemy.orm import Session

load_dotenv()

from app.storage.models import Run, Step, RunState
from app.modes.registry import ModeRegistry
from app.modes.base import ModeInput, ModeOutput, ObjectiveType


@dataclass
class ParallelResult:
    """Result from a parallel mode execution."""
    mode_name: str
    success: bool
    output: Optional[ModeOutput] = None
    error: Optional[str] = None
    duration_ms: int = 0


class ParallelExecutor:
    """
    Executes multiple modes in parallel using asyncio.
    
    This is the core of the multi-agent pattern - instead of running
    modes sequentially, we run complementary modes simultaneously
    and then aggregate their outputs.
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o")
    
    async def execute_modes_parallel(
        self,
        modes: List[str],
        run: Run,
        state: Optional[RunState] = None,
        user_query: Optional[str] = None,
    ) -> List[ParallelResult]:
        """
        Execute multiple modes simultaneously.
        
        Args:
            modes: List of mode names to execute
            run: The current run
            state: Optional RunState for context
            user_query: Optional specific query
            
        Returns:
            List of ParallelResult objects, one per mode
        """
        # Build shared input for all modes
        input_data = self._build_input(run, state, user_query)
        
        # Create tasks for each mode
        tasks = [
            self._execute_single_mode(mode_name, input_data, run)
            for mode_name in modes
        ]
        
        # Execute all in parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        parallel_results = []
        for i, result in enumerate(results):
            mode_name = modes[i]
            
            if isinstance(result, Exception):
                parallel_results.append(ParallelResult(
                    mode_name=mode_name,
                    success=False,
                    error=str(result),
                ))
            else:
                parallel_results.append(result)
        
        return parallel_results
    
    async def _execute_single_mode(
        self,
        mode_name: str,
        input_data: ModeInput,
        run: Run,
    ) -> ParallelResult:
        """Execute a single mode asynchronously."""
        
        start_time = datetime.utcnow()
        
        try:
            mode = ModeRegistry.get_mode(mode_name)
            if not mode:
                return ParallelResult(
                    mode_name=mode_name,
                    success=False,
                    error=f"Mode '{mode_name}' not found",
                )
            
            # Build prompt
            prompt = mode.build_prompt(input_data)
            
            # Call LLM asynchronously
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": input_data.user_query or "Analyze this situation."}
                ],
                temperature=0.7,
                max_tokens=4000,
            )
            
            raw_response = response.choices[0].message.content
            
            # Parse output
            output = mode.parse_output(raw_response)
            
            duration = int((datetime.utcnow() - start_time).total_seconds() * 1000)
            
            return ParallelResult(
                mode_name=mode_name,
                success=True,
                output=output,
                duration_ms=duration,
            )
            
        except Exception as e:
            duration = int((datetime.utcnow() - start_time).total_seconds() * 1000)
            return ParallelResult(
                mode_name=mode_name,
                success=False,
                error=str(e),
                duration_ms=duration,
            )
    
    def _build_input(
        self,
        run: Run,
        state: Optional[RunState],
        user_query: Optional[str],
    ) -> ModeInput:
        """Build shared input data for modes."""
        
        # Convert objectives
        objectives = []
        for o in run.objective:
            if isinstance(o, str):
                try:
                    objectives.append(ObjectiveType(o))
                except ValueError:
                    pass
            else:
                objectives.append(o)
        
        if not objectives:
            objectives = [ObjectiveType.EXPLORE]
        
        # Build prior context from state
        prior_context = None
        if state:
            context_parts = []
            
            if state.key_findings:
                context_parts.append("Key Findings:")
                for f in state.key_findings[:5]:
                    if isinstance(f, dict):
                        context_parts.append(f"- {f.get('finding', str(f))}")
                    else:
                        context_parts.append(f"- {f}")
            
            if state.binding_constraints:
                context_parts.append("\nBinding Constraints:")
                for c in state.binding_constraints[:5]:
                    if isinstance(c, dict):
                        context_parts.append(f"- {c.get('statement', str(c))}")
                    else:
                        context_parts.append(f"- {c}")
            
            prior_context = "\n".join(context_parts) if context_parts else None
        
        return ModeInput(
            context_dump=run.context_dump,
            objective=objectives,
            risk_profile=run.risk_profile or {},
            prior_constraints=run.locked_constraints or [],
            prior_context=prior_context,
            user_query=user_query,
        )
    
    async def execute_with_progress(
        self,
        modes: List[str],
        run: Run,
        state: Optional[RunState] = None,
        user_query: Optional[str] = None,
        progress_callback: Optional[callable] = None,
    ) -> List[ParallelResult]:
        """
        Execute modes in parallel with progress callbacks.
        
        This version calls progress_callback as each mode completes,
        useful for streaming updates.
        """
        input_data = self._build_input(run, state, user_query)
        
        results = []
        pending = set()
        
        # Create tasks
        for mode_name in modes:
            task = asyncio.create_task(
                self._execute_single_mode(mode_name, input_data, run)
            )
            task.mode_name = mode_name  # Attach mode name for tracking
            pending.add(task)
        
        # Wait for tasks as they complete
        while pending:
            done, pending = await asyncio.wait(
                pending, return_when=asyncio.FIRST_COMPLETED
            )
            
            for task in done:
                try:
                    result = task.result()
                    results.append(result)
                    
                    if progress_callback:
                        await progress_callback(result)
                        
                except Exception as e:
                    result = ParallelResult(
                        mode_name=getattr(task, 'mode_name', 'unknown'),
                        success=False,
                        error=str(e),
                    )
                    results.append(result)
                    
                    if progress_callback:
                        await progress_callback(result)
        
        return results


def aggregate_parallel_outputs(
    results: List[ParallelResult],
) -> Dict[str, Any]:
    """
    Aggregate outputs from parallel mode execution.
    
    Combines:
    - All key findings
    - All constraints (deduplicated)
    - All decisions
    - All open questions
    - All insights
    """
    
    aggregated = {
        "successful_modes": [],
        "failed_modes": [],
        "key_findings": [],
        "constraints": [],
        "decisions": [],
        "open_questions": [],
        "insights": [],
        "total_duration_ms": 0,
    }
    
    seen_findings = set()
    seen_constraints = set()
    
    for result in results:
        aggregated["total_duration_ms"] += result.duration_ms
        
        if not result.success:
            aggregated["failed_modes"].append({
                "mode": result.mode_name,
                "error": result.error,
            })
            continue
        
        aggregated["successful_modes"].append(result.mode_name)
        output = result.output
        
        if not output:
            continue
        
        # Aggregate key findings (dedupe)
        for finding in output.key_findings:
            if finding and finding not in seen_findings:
                seen_findings.add(finding)
                aggregated["key_findings"].append({
                    "finding": finding,
                    "source_mode": result.mode_name,
                })
        
        # Aggregate constraints (dedupe)
        for constraint in output.constraints_to_lock:
            if constraint and constraint not in seen_constraints:
                seen_constraints.add(constraint)
                aggregated["constraints"].append({
                    "constraint": constraint,
                    "source_mode": result.mode_name,
                })
        
        # Aggregate decisions
        for decision in output.decisions_made:
            aggregated["decisions"].append({
                "decision": decision if isinstance(decision, str) else decision.get("title", str(decision)),
                "source_mode": result.mode_name,
            })
        
        # Aggregate open questions
        for question in output.open_questions:
            q_text = question if isinstance(question, str) else question.get("question", str(question))
            aggregated["open_questions"].append({
                "question": q_text,
                "source_mode": result.mode_name,
            })
        
        # Aggregate insights
        for insight in output.insights:
            aggregated["insights"].append({
                "kind": insight.kind.value if hasattr(insight.kind, 'value') else insight.kind,
                "statement": insight.statement,
                "confidence": insight.confidence,
                "source_mode": result.mode_name,
            })
    
    return aggregated

