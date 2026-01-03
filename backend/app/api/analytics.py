"""API endpoints for analytics and chart data."""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from collections import Counter, defaultdict

from app.database import get_db
from app.storage.models import Run, Step, Insight, Artifact, Edge, Event

router = APIRouter()


@router.get("/{run_id}/confidence-distribution")
def get_confidence_distribution(
    run_id: str,
    bins: int = 10,
    db: Session = Depends(get_db),
):
    """
    Get confidence distribution for insights in a run.
    
    Returns histogram data for charting.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    insights = db.query(Insight).filter(Insight.run_id == run_id).all()
    
    if not insights:
        return {
            "bins": [],
            "counts": [],
            "total": 0,
            "mean": 0,
            "median": 0,
        }
    
    # Calculate bin edges
    bin_width = 1.0 / bins
    bin_edges = [i * bin_width for i in range(bins + 1)]
    
    # Count insights in each bin
    counts = [0] * bins
    confidences = []
    
    for insight in insights:
        conf = insight.confidence
        confidences.append(conf)
        bin_idx = min(int(conf / bin_width), bins - 1)
        counts[bin_idx] += 1
    
    # Calculate statistics
    mean = sum(confidences) / len(confidences)
    sorted_conf = sorted(confidences)
    median = sorted_conf[len(sorted_conf) // 2]
    
    return {
        "bins": [f"{bin_edges[i]:.1f}-{bin_edges[i+1]:.1f}" for i in range(bins)],
        "counts": counts,
        "total": len(insights),
        "mean": round(mean, 3),
        "median": round(median, 3),
        "min": round(min(confidences), 3),
        "max": round(max(confidences), 3),
    }


@router.get("/{run_id}/timeline")
def get_timeline(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get timeline of insights and events for a run.
    
    Returns data for timeline visualization.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    # Get steps with timing
    steps = db.query(Step).filter(Step.run_id == run_id).order_by(Step.started_at).all()
    
    # Get insights with timing
    insights = db.query(Insight).filter(Insight.run_id == run_id).order_by(Insight.created_at).all()
    
    # Build timeline
    timeline = []
    
    # Add step markers
    for step in steps:
        timeline.append({
            "type": "step",
            "id": step.step_id,
            "timestamp": step.started_at.isoformat(),
            "mode": step.mode_name,
            "status": step.status,
            "duration_ms": int((step.ended_at - step.started_at).total_seconds() * 1000) if step.ended_at else None,
        })
    
    # Add insight markers
    for insight in insights:
        timeline.append({
            "type": "insight",
            "id": insight.insight_id,
            "timestamp": insight.created_at.isoformat(),
            "kind": insight.kind,
            "confidence": insight.confidence,
            "statement": insight.statement[:100],
            "source_step": insight.step_id,
        })
    
    # Sort by timestamp
    timeline.sort(key=lambda x: x["timestamp"])
    
    # Calculate cumulative insights and confidence
    cumulative_insights = 0
    cumulative_confidence = 0
    for item in timeline:
        if item["type"] == "insight":
            cumulative_insights += 1
            cumulative_confidence += item["confidence"]
            item["cumulative_insights"] = cumulative_insights
            item["avg_confidence"] = round(cumulative_confidence / cumulative_insights, 3)
    
    return {
        "run_id": run_id,
        "start_time": run.created_at.isoformat(),
        "end_time": steps[-1].ended_at.isoformat() if steps and steps[-1].ended_at else None,
        "timeline": timeline,
        "total_steps": len(steps),
        "total_insights": len(insights),
    }


@router.get("/{run_id}/mode-contributions")
def get_mode_contributions(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get contribution breakdown by mode.
    
    Returns data for pie chart or bar chart.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    # Get insights by step
    insights = db.query(Insight).filter(Insight.run_id == run_id).all()
    steps = db.query(Step).filter(Step.run_id == run_id).all()
    
    # Map step_id to mode_name
    step_to_mode = {s.step_id: s.mode_name for s in steps}
    
    # Count insights and constraints by mode
    mode_insights: Dict[str, int] = Counter()
    mode_constraints: Dict[str, int] = Counter()
    mode_decisions: Dict[str, int] = Counter()
    mode_confidence: Dict[str, List[float]] = defaultdict(list)
    
    for insight in insights:
        mode = step_to_mode.get(insight.step_id, "unknown")
        mode_insights[mode] += 1
        mode_confidence[mode].append(insight.confidence)
        
        if insight.kind == "constraint":
            mode_constraints[mode] += 1
        elif insight.kind == "decision":
            mode_decisions[mode] += 1
    
    # Build contribution data
    contributions = []
    for mode in set(mode_insights.keys()):
        conf_list = mode_confidence.get(mode, [])
        avg_conf = sum(conf_list) / len(conf_list) if conf_list else 0
        
        contributions.append({
            "mode": mode,
            "insights": mode_insights.get(mode, 0),
            "constraints": mode_constraints.get(mode, 0),
            "decisions": mode_decisions.get(mode, 0),
            "avg_confidence": round(avg_conf, 3),
            "total_contribution": mode_insights.get(mode, 0) + mode_constraints.get(mode, 0) * 2 + mode_decisions.get(mode, 0) * 3,
        })
    
    # Sort by total contribution
    contributions.sort(key=lambda x: x["total_contribution"], reverse=True)
    
    return {
        "run_id": run_id,
        "contributions": contributions,
        "total_insights": sum(mode_insights.values()),
        "total_constraints": sum(mode_constraints.values()),
        "total_decisions": sum(mode_decisions.values()),
    }


@router.get("/{run_id}/uncertainty-funnel")
def get_uncertainty_funnel(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get uncertainty reduction over time.
    
    Shows how uncertainty decreased through the pipeline.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    # Get steps in order
    steps = db.query(Step).filter(Step.run_id == run_id).order_by(Step.started_at).all()
    
    # Get insights for each step
    funnel = []
    
    cumulative_constraints = 0
    cumulative_findings = 0
    cumulative_questions = 0
    
    for i, step in enumerate(steps):
        step_insights = db.query(Insight).filter(Insight.step_id == step.step_id).all()
        
        step_constraints = len([i for i in step_insights if i.kind == "constraint"])
        step_findings = len([i for i in step_insights if i.kind in ["finding", "decision"]])
        step_questions = len([i for i in step_insights if i.kind == "unknown"])
        
        cumulative_constraints += step_constraints
        cumulative_findings += step_findings
        cumulative_questions += step_questions
        
        # Estimate uncertainty: starts at 1.0, decreases with constraints/findings
        certainty = min(1.0, (cumulative_constraints * 0.15 + cumulative_findings * 0.1))
        uncertainty = 1.0 - certainty + (cumulative_questions * 0.05)
        uncertainty = max(0.1, min(1.0, uncertainty))
        
        funnel.append({
            "step": i + 1,
            "mode": step.mode_name,
            "uncertainty": round(uncertainty, 3),
            "certainty": round(1 - uncertainty, 3),
            "cumulative_constraints": cumulative_constraints,
            "cumulative_findings": cumulative_findings,
            "new_questions": step_questions,
        })
    
    return {
        "run_id": run_id,
        "funnel": funnel,
        "initial_uncertainty": 1.0,
        "final_uncertainty": funnel[-1]["uncertainty"] if funnel else 1.0,
        "reduction": round(1.0 - (funnel[-1]["uncertainty"] if funnel else 1.0), 3),
    }


@router.get("/{run_id}/insight-kinds")
def get_insight_kinds(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get breakdown of insight kinds.
    
    Returns data for pie chart of insight types.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    insights = db.query(Insight).filter(Insight.run_id == run_id).all()
    
    kind_counts = Counter(i.kind for i in insights)
    
    return {
        "run_id": run_id,
        "kinds": [
            {"kind": kind, "count": count}
            for kind, count in kind_counts.most_common()
        ],
        "total": len(insights),
    }


@router.get("/{run_id}/edge-types")
def get_edge_types(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get breakdown of edge/relationship types.
    
    Returns data for understanding the knowledge graph structure.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    edges = db.query(Edge).filter(Edge.run_id == run_id).all()
    
    type_counts = Counter(e.relationship_type for e in edges)
    
    return {
        "run_id": run_id,
        "edge_types": [
            {"type": etype, "count": count}
            for etype, count in type_counts.most_common()
        ],
        "total_edges": len(edges),
    }


@router.get("/{run_id}/summary")
def get_analytics_summary(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get a comprehensive analytics summary for a run.
    
    Combines all analytics into one response.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    steps = db.query(Step).filter(Step.run_id == run_id).all()
    insights = db.query(Insight).filter(Insight.run_id == run_id).all()
    edges = db.query(Edge).filter(Edge.run_id == run_id).all()
    
    # Calculate durations
    total_duration = 0
    for step in steps:
        if step.ended_at and step.started_at:
            total_duration += (step.ended_at - step.started_at).total_seconds() * 1000
    
    # Confidence stats
    confidences = [i.confidence for i in insights]
    avg_confidence = sum(confidences) / len(confidences) if confidences else 0
    
    # Kind breakdown
    kind_counts = Counter(i.kind for i in insights)
    
    # Mode breakdown
    step_to_mode = {s.step_id: s.mode_name for s in steps}
    mode_counts = Counter(step_to_mode.get(i.step_id, "unknown") for i in insights)
    
    return {
        "run_id": run_id,
        "status": run.status,
        "created_at": run.created_at.isoformat(),
        
        # Counts
        "total_steps": len(steps),
        "total_insights": len(insights),
        "total_edges": len(edges),
        
        # Timing
        "total_duration_ms": int(total_duration),
        "avg_step_duration_ms": int(total_duration / len(steps)) if steps else 0,
        
        # Confidence
        "avg_confidence": round(avg_confidence, 3),
        "min_confidence": round(min(confidences), 3) if confidences else 0,
        "max_confidence": round(max(confidences), 3) if confidences else 0,
        
        # Breakdowns
        "insights_by_kind": dict(kind_counts),
        "insights_by_mode": dict(mode_counts),
        
        # Quality indicators
        "constraints_locked": len([i for i in insights if i.kind == "constraint"]),
        "decisions_made": len([i for i in insights if i.kind == "decision"]),
        "unknowns_flagged": len([i for i in insights if i.kind == "unknown"]),
    }


@router.get("/cross-run/compare")
def compare_runs(
    run_ids: str,  # Comma-separated list
    db: Session = Depends(get_db),
):
    """
    Compare analytics across multiple runs.
    
    Useful for tracking improvement over time.
    """
    ids = [r.strip() for r in run_ids.split(",")]
    
    comparisons = []
    for run_id in ids[:5]:  # Limit to 5 runs
        run = db.query(Run).filter(Run.run_id == run_id).first()
        if not run:
            continue
        
        insights = db.query(Insight).filter(Insight.run_id == run_id).all()
        steps = db.query(Step).filter(Step.run_id == run_id).all()
        
        confidences = [i.confidence for i in insights]
        
        comparisons.append({
            "run_id": run_id,
            "title": run.title,
            "status": run.status,
            "created_at": run.created_at.isoformat(),
            "total_steps": len(steps),
            "total_insights": len(insights),
            "avg_confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0,
            "constraints": len([i for i in insights if i.kind == "constraint"]),
            "decisions": len([i for i in insights if i.kind == "decision"]),
        })
    
    return {
        "runs": comparisons,
        "count": len(comparisons),
    }



