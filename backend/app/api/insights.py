"""API endpoints for insights and the insight graph."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.storage.models import Insight, Edge
from app.insights.graph import InsightGraph

router = APIRouter()


class CreateEdgeRequest(BaseModel):
    """Request to create an edge between insights."""
    from_id: str
    to_id: str
    relationship: str
    from_type: str = "insight"
    to_type: str = "insight"
    metadata: Optional[dict] = None


@router.get("/run/{run_id}")
def list_run_insights(
    run_id: str,
    kind: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """List all insights for a run."""
    query = db.query(Insight).filter(Insight.run_id == run_id)
    
    if kind:
        query = query.filter(Insight.kind == kind)
    
    insights = query.all()
    
    return {
        "run_id": run_id,
        "count": len(insights),
        "insights": [
            {
                "insight_id": i.insight_id,
                "step_id": i.step_id,
                "kind": i.kind,
                "statement": i.statement,
                "confidence": i.confidence,
                "tags": i.tags,
                "source_section": i.source_section,
                "created_at": i.created_at.isoformat(),
            }
            for i in insights
        ],
    }


@router.get("/run/{run_id}/by-kind")
def get_insights_by_kind(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Get insights grouped by kind."""
    insights = db.query(Insight).filter(Insight.run_id == run_id).all()
    
    by_kind = {}
    for insight in insights:
        if insight.kind not in by_kind:
            by_kind[insight.kind] = []
        by_kind[insight.kind].append({
            "insight_id": insight.insight_id,
            "statement": insight.statement,
            "confidence": insight.confidence,
            "step_id": insight.step_id,
        })
    
    return {
        "run_id": run_id,
        "insights_by_kind": by_kind,
    }


@router.get("/run/{run_id}/constraints")
def get_locked_constraints(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Get all locked constraints for a run."""
    constraints = db.query(Insight).filter(
        Insight.run_id == run_id,
        Insight.kind == "constraint"
    ).all()
    
    return {
        "run_id": run_id,
        "count": len(constraints),
        "constraints": [
            {
                "insight_id": c.insight_id,
                "statement": c.statement,
                "step_id": c.step_id,
                "created_at": c.created_at.isoformat(),
            }
            for c in constraints
        ],
    }


@router.get("/run/{run_id}/decisions")
def get_decisions(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Get all decisions made in a run."""
    decisions = db.query(Insight).filter(
        Insight.run_id == run_id,
        Insight.kind == "decision"
    ).all()
    
    return {
        "run_id": run_id,
        "count": len(decisions),
        "decisions": [
            {
                "insight_id": d.insight_id,
                "statement": d.statement,
                "confidence": d.confidence,
                "step_id": d.step_id,
                "created_at": d.created_at.isoformat(),
            }
            for d in decisions
        ],
    }


@router.get("/run/{run_id}/graph")
def get_insight_graph(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Get the full insight graph for visualization."""
    graph = InsightGraph(db)
    return graph.get_run_graph(run_id)


@router.get("/run/{run_id}/conflicts")
def get_conflicts(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Find conflicting insights in a run."""
    graph = InsightGraph(db)
    conflicts = graph.find_conflicts(run_id)
    
    return {
        "run_id": run_id,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
    }


@router.get("/{insight_id}")
def get_insight_detail(
    insight_id: str,
    db: Session = Depends(get_db),
):
    """Get detailed information about an insight."""
    insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    
    if not insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    graph = InsightGraph(db)
    
    # Get related insights
    supporting = graph.get_supporting_insights(insight_id)
    contradicting = graph.get_contradicting_insights(insight_id)
    provenance = graph.get_insight_provenance(insight_id)
    
    return {
        "insight_id": insight.insight_id,
        "run_id": insight.run_id,
        "step_id": insight.step_id,
        "kind": insight.kind,
        "statement": insight.statement,
        "confidence": insight.confidence,
        "tags": insight.tags,
        "source_section": insight.source_section,
        "created_at": insight.created_at.isoformat(),
        "supporting_insights": [
            {"id": s.insight_id, "statement": s.statement}
            for s in supporting
        ],
        "contradicting_insights": [
            {"id": c.insight_id, "statement": c.statement}
            for c in contradicting
        ],
        "provenance": provenance,
    }


@router.post("/run/{run_id}/edges")
def create_edge(
    run_id: str,
    request: CreateEdgeRequest,
    db: Session = Depends(get_db),
):
    """Create an edge between insights."""
    graph = InsightGraph(db)
    
    try:
        edge = graph.add_edge(
            run_id=run_id,
            from_id=request.from_id,
            to_id=request.to_id,
            relationship=request.relationship,
            from_type=request.from_type,
            to_type=request.to_type,
            metadata=request.metadata,
        )
        
        return {
            "edge_id": edge.edge_id,
            "from_id": edge.from_id,
            "to_id": edge.to_id,
            "relationship": edge.relation_type,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/run/{run_id}/edges")
def list_edges(
    run_id: str,
    relationship: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """List all edges in a run."""
    query = db.query(Edge).filter(Edge.run_id == run_id)
    
    if relationship:
        query = query.filter(Edge.relation_type == relationship)
    
    edges = query.all()
    
    return {
        "run_id": run_id,
        "count": len(edges),
        "edges": [
            {
                "edge_id": e.edge_id,
                "from_type": e.from_type,
                "from_id": e.from_id,
                "to_type": e.to_type,
                "to_id": e.to_id,
                "relationship": e.relation_type,
            }
            for e in edges
        ],
    }


# ============ Provenance API ============

@router.get("/provenance/{insight_id}/chain")
def get_provenance_chain(
    insight_id: str,
    max_depth: int = 10,
    db: Session = Depends(get_db),
):
    """
    Get the full provenance chain for an insight.
    
    Traces back through:
    - Supporting insights
    - Source artifacts (via evidence)
    - Upstream assumptions
    - The step that produced it
    
    Returns a tree structure showing the reasoning trail.
    """
    from app.storage.models import Step, Artifact, Evidence
    
    insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    if not insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    def build_chain(current_id: str, depth: int = 0, visited: set = None) -> dict:
        if visited is None:
            visited = set()
        
        if depth > max_depth or current_id in visited:
            return None
        
        visited.add(current_id)
        
        current_insight = db.query(Insight).filter(Insight.insight_id == current_id).first()
        if not current_insight:
            return None
        
        # Get the step that produced this insight
        step = db.query(Step).filter(Step.step_id == current_insight.step_id).first()
        
        # Get evidence (links to artifacts)
        evidence_items = db.query(Evidence).filter(Evidence.insight_id == current_id).all()
        evidence = []
        for ev in evidence_items:
            artifact = db.query(Artifact).filter(Artifact.artifact_id == ev.artifact_id).first()
            evidence.append({
                "evidence_id": ev.evidence_id,
                "artifact_id": ev.artifact_id,
                "artifact_name": artifact.file_name if artifact else None,
                "excerpt": ev.excerpt,
                "relevance_score": ev.relevance_score,
            })
        
        # Get upstream insights (what this depends on)
        upstream_edges = db.query(Edge).filter(
            Edge.from_id == current_id,
            Edge.relation_type.in_(["depends_on", "derived_from", "supports"])
        ).all()
        
        upstream = []
        for edge in upstream_edges:
            child_chain = build_chain(edge.to_id, depth + 1, visited.copy())
            if child_chain:
                upstream.append({
                    "relation": edge.relation_type,
                    "chain": child_chain,
                })
        
        return {
            "insight_id": current_insight.insight_id,
            "kind": current_insight.kind,
            "statement": current_insight.statement,
            "confidence": current_insight.confidence,
            "status": current_insight.status,
            "step": {
                "step_id": step.step_id,
                "mode_name": step.mode_name,
                "stage_number": step.stage_number,
            } if step else None,
            "evidence": evidence,
            "upstream": upstream,
            "depth": depth,
        }
    
    chain = build_chain(insight_id)
    
    return {
        "insight_id": insight_id,
        "chain": chain,
    }


@router.get("/provenance/{insight_id}/strength")
def get_provenance_strength(
    insight_id: str,
    db: Session = Depends(get_db),
):
    """
    Analyze the strength of the provenance chain for an insight.
    
    Returns:
    - overall_strength: strong, moderate, weak
    - evidence_score: How well-evidenced is this claim
    - dependency_depth: How deep is the reasoning chain
    - issues: List of weaknesses (missing evidence, circular deps, low-confidence ancestors)
    """
    from app.storage.models import Evidence
    
    insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    if not insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    issues = []
    
    # Check evidence
    evidence_items = db.query(Evidence).filter(Evidence.insight_id == insight_id).all()
    evidence_count = len(evidence_items)
    
    if evidence_count == 0:
        issues.append({
            "type": "missing_evidence",
            "severity": "high",
            "message": "No direct evidence links to artifacts",
        })
    
    # Calculate evidence score
    evidence_score = min(1.0, evidence_count * 0.25)  # Cap at 4 pieces of evidence
    avg_relevance = sum(ev.relevance_score for ev in evidence_items) / evidence_count if evidence_items else 0
    evidence_score *= avg_relevance
    
    # Check dependency depth and confidence
    def analyze_upstream(current_id: str, depth: int = 0, visited: set = None) -> tuple:
        if visited is None:
            visited = set()
        
        if current_id in visited:
            return depth, [], True  # Circular dependency detected
        
        visited.add(current_id)
        
        max_depth = depth
        upstream_issues = []
        has_circular = False
        
        upstream_edges = db.query(Edge).filter(
            Edge.from_id == current_id,
            Edge.relation_type.in_(["depends_on", "derived_from"])
        ).all()
        
        for edge in upstream_edges:
            upstream_insight = db.query(Insight).filter(Insight.insight_id == edge.to_id).first()
            if upstream_insight:
                # Check for low confidence ancestors
                effective_conf = upstream_insight.user_confidence or upstream_insight.confidence
                if effective_conf < 0.5:
                    upstream_issues.append({
                        "type": "low_confidence_ancestor",
                        "severity": "medium",
                        "message": f"Depends on low-confidence insight: {upstream_insight.statement[:50]}...",
                        "ancestor_id": upstream_insight.insight_id,
                        "confidence": effective_conf,
                    })
                
                # Recurse
                sub_depth, sub_issues, sub_circular = analyze_upstream(
                    edge.to_id, depth + 1, visited.copy()
                )
                max_depth = max(max_depth, sub_depth)
                upstream_issues.extend(sub_issues)
                has_circular = has_circular or sub_circular
        
        return max_depth, upstream_issues, has_circular
    
    max_depth, upstream_issues, has_circular = analyze_upstream(insight_id)
    issues.extend(upstream_issues)
    
    if has_circular:
        issues.append({
            "type": "circular_dependency",
            "severity": "high",
            "message": "Circular dependency detected in reasoning chain",
        })
    
    # Check insight's own confidence
    effective_confidence = insight.user_confidence or insight.confidence
    if effective_confidence < 0.5:
        issues.append({
            "type": "low_self_confidence",
            "severity": "medium",
            "message": f"Insight has low confidence: {effective_confidence}",
        })
    
    # Check status
    if insight.status == "superseded":
        issues.append({
            "type": "superseded",
            "severity": "high",
            "message": "This insight has been superseded by a newer version",
            "superseded_by": insight.superseded_by,
        })
    
    # Calculate overall strength
    high_issues = sum(1 for i in issues if i["severity"] == "high")
    medium_issues = sum(1 for i in issues if i["severity"] == "medium")
    
    if high_issues > 0:
        overall_strength = "weak"
    elif medium_issues > 1 or evidence_score < 0.3:
        overall_strength = "moderate"
    else:
        overall_strength = "strong"
    
    # Confidence in the chain
    chain_confidence = effective_confidence * evidence_score
    if max_depth > 0:
        # Penalize very deep chains slightly
        chain_confidence *= (1 - (max_depth * 0.05))
    
    return {
        "insight_id": insight_id,
        "overall_strength": overall_strength,
        "evidence_score": round(evidence_score, 2),
        "evidence_count": evidence_count,
        "dependency_depth": max_depth,
        "chain_confidence": round(max(0, chain_confidence), 2),
        "issue_count": len(issues),
        "issues": issues,
        "recommendations": _get_strength_recommendations(issues, evidence_score, max_depth),
    }


def _get_strength_recommendations(issues: list, evidence_score: float, depth: int) -> list:
    """Generate recommendations for improving chain strength."""
    recommendations = []
    
    has_missing_evidence = any(i["type"] == "missing_evidence" for i in issues)
    has_circular = any(i["type"] == "circular_dependency" for i in issues)
    has_low_confidence = any(i["type"] in ["low_confidence_ancestor", "low_self_confidence"] for i in issues)
    
    if has_missing_evidence:
        recommendations.append(
            "Add evidence links to source artifacts to strengthen this claim"
        )
    
    if has_circular:
        recommendations.append(
            "Review the reasoning chain for circular dependencies and break the cycle"
        )
    
    if has_low_confidence:
        recommendations.append(
            "Review low-confidence insights in the chain - consider re-evaluating or adding evidence"
        )
    
    if evidence_score < 0.5 and not has_missing_evidence:
        recommendations.append(
            "Consider adding more evidence or improving relevance of existing evidence"
        )
    
    if depth > 5:
        recommendations.append(
            "The reasoning chain is deep - consider consolidating intermediate claims"
        )
    
    if not recommendations:
        recommendations.append(
            "This insight has strong provenance - no immediate improvements needed"
        )
    
    return recommendations


@router.get("/provenance/{insight_id}/impact")
def get_provenance_impact(
    insight_id: str,
    db: Session = Depends(get_db),
):
    """
    Analyze what would be impacted if this insight changed.
    
    Returns:
    - downstream_insights: Insights that depend on this one
    - affected_decisions: Decisions that reference this insight
    - cascade_risk: How much would change if this insight is revised
    """
    from app.storage.models import Decision
    
    insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    if not insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    # Find downstream insights
    downstream_edges = db.query(Edge).filter(
        Edge.to_id == insight_id,
        Edge.relation_type.in_(["depends_on", "derived_from", "supports"])
    ).all()
    
    downstream_insights = []
    for edge in downstream_edges:
        downstream = db.query(Insight).filter(Insight.insight_id == edge.from_id).first()
        if downstream:
            downstream_insights.append({
                "insight_id": downstream.insight_id,
                "kind": downstream.kind,
                "statement": downstream.statement,
                "relation": edge.relation_type,
            })
    
    # Find affected decisions
    all_decisions = db.query(Decision).filter(Decision.run_id == insight.run_id).all()
    affected_decisions = []
    
    # Direct references
    for decision in all_decisions:
        if insight_id in (decision.linked_insight_ids or []):
            affected_decisions.append({
                "decision_id": decision.decision_id,
                "title": decision.title,
                "impact": "direct",
            })
    
    # Indirect references (via downstream insights)
    downstream_ids = [d["insight_id"] for d in downstream_insights]
    for decision in all_decisions:
        linked = decision.linked_insight_ids or []
        for did in downstream_ids:
            if did in linked and decision.decision_id not in [d["decision_id"] for d in affected_decisions]:
                affected_decisions.append({
                    "decision_id": decision.decision_id,
                    "title": decision.title,
                    "impact": "indirect",
                })
    
    # Calculate cascade risk
    direct_downstream = len(downstream_insights)
    direct_decisions = sum(1 for d in affected_decisions if d["impact"] == "direct")
    
    if direct_downstream > 5 or direct_decisions > 2:
        cascade_risk = "high"
    elif direct_downstream > 2 or direct_decisions > 0:
        cascade_risk = "medium"
    else:
        cascade_risk = "low"
    
    return {
        "insight_id": insight_id,
        "downstream_insights": downstream_insights,
        "downstream_count": len(downstream_insights),
        "affected_decisions": affected_decisions,
        "affected_decisions_count": len(affected_decisions),
        "cascade_risk": cascade_risk,
        "summary": f"Changing this insight would affect {len(downstream_insights)} other insights and {len(affected_decisions)} decisions",
    }

