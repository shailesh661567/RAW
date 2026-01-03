"""API endpoints for Ledger View - insights as first-class objects."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import and_
import uuid
from datetime import datetime

from app.database import get_db
from app.storage.models import Run, Step, Insight, Edge, Evidence, Artifact, Decision

router = APIRouter()


class InsightUpdate(BaseModel):
    """Request to update an insight."""
    status: Optional[str] = None  # proposed, accepted, superseded
    user_confidence: Optional[float] = None
    impact: Optional[str] = None


class SupersedeRequest(BaseModel):
    """Request to supersede an insight with a new one."""
    new_statement: str
    new_confidence: Optional[float] = 0.8
    reason: str


class EvidenceCreate(BaseModel):
    """Request to add evidence to an insight."""
    artifact_id: str
    excerpt: str
    start_char: int = 0
    end_char: int = 0
    relevance_score: float = 1.0


class LedgerInsight(BaseModel):
    """Full insight with evidence and dependencies for ledger view."""
    insight_id: str
    run_id: str
    step_id: str
    kind: str
    statement: str
    confidence: float
    user_confidence: Optional[float]
    status: str
    impact: Optional[str]
    tags: list
    source_section: Optional[str]
    created_at: str
    updated_at: str
    
    # Related data
    step_mode: str
    step_stage: int
    evidence: list[dict]
    dependency_count: int
    dependents_count: int


@router.get("/{run_id}")
def get_ledger(
    run_id: str,
    kind: Optional[str] = None,
    status: Optional[str] = None,
    min_confidence: Optional[float] = None,
    db: Session = Depends(get_db),
):
    """
    Get full ledger view of all insights for a run.
    
    Returns insights with evidence links and dependency counts.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    # Build query
    query = db.query(Insight).filter(Insight.run_id == run_id)
    
    if kind:
        query = query.filter(Insight.kind == kind)
    if status:
        query = query.filter(Insight.status == status)
    if min_confidence is not None:
        query = query.filter(Insight.confidence >= min_confidence)
    
    insights = query.order_by(Insight.created_at.desc()).all()
    
    result = []
    for insight in insights:
        # Get step info
        step = db.query(Step).filter(Step.step_id == insight.step_id).first()
        
        # Get evidence
        evidence_items = db.query(Evidence).filter(Evidence.insight_id == insight.insight_id).all()
        evidence = [
            {
                "evidence_id": ev.evidence_id,
                "artifact_id": ev.artifact_id,
                "excerpt": ev.excerpt,
                "relevance_score": ev.relevance_score,
            }
            for ev in evidence_items
        ]
        
        # Count dependencies (what this insight depends on)
        dependency_count = db.query(Edge).filter(
            Edge.from_id == insight.insight_id,
            Edge.relation_type.in_(["depends_on", "derived_from"])
        ).count()
        
        # Count dependents (what depends on this insight)
        dependents_count = db.query(Edge).filter(
            Edge.to_id == insight.insight_id,
            Edge.relation_type.in_(["depends_on", "derived_from"])
        ).count()
        
        result.append(LedgerInsight(
            insight_id=insight.insight_id,
            run_id=insight.run_id,
            step_id=insight.step_id,
            kind=insight.kind,
            statement=insight.statement,
            confidence=insight.confidence,
            user_confidence=insight.user_confidence,
            status=insight.status,
            impact=insight.impact,
            tags=insight.tags or [],
            source_section=insight.source_section,
            created_at=insight.created_at.isoformat(),
            updated_at=insight.updated_at.isoformat() if insight.updated_at else insight.created_at.isoformat(),
            step_mode=step.mode_name if step else "Unknown",
            step_stage=step.stage_number if step else 0,
            evidence=evidence,
            dependency_count=dependency_count,
            dependents_count=dependents_count,
        ))
    
    # Group by kind for summary
    by_kind = {}
    for item in result:
        if item.kind not in by_kind:
            by_kind[item.kind] = {"count": 0, "accepted": 0, "proposed": 0, "superseded": 0}
        by_kind[item.kind]["count"] += 1
        by_kind[item.kind][item.status] = by_kind[item.kind].get(item.status, 0) + 1
    
    return {
        "run_id": run_id,
        "total_insights": len(result),
        "summary_by_kind": by_kind,
        "insights": result,
    }


@router.patch("/insight/{insight_id}")
def update_insight(
    insight_id: str,
    update: InsightUpdate,
    db: Session = Depends(get_db),
):
    """
    Update an insight's status, user confidence, or impact.
    """
    insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    if not insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    if update.status is not None:
        if update.status not in ["proposed", "accepted", "superseded"]:
            raise HTTPException(status_code=400, detail="Invalid status. Must be: proposed, accepted, superseded")
        insight.status = update.status
    
    if update.user_confidence is not None:
        if not 0 <= update.user_confidence <= 1:
            raise HTTPException(status_code=400, detail="User confidence must be between 0 and 1")
        insight.user_confidence = update.user_confidence
    
    if update.impact is not None:
        insight.impact = update.impact
    
    db.commit()
    db.refresh(insight)
    
    return {
        "insight_id": insight.insight_id,
        "status": insight.status,
        "user_confidence": insight.user_confidence,
        "impact": insight.impact,
        "updated_at": insight.updated_at.isoformat(),
    }


@router.post("/insight/{insight_id}/supersede")
def supersede_insight(
    insight_id: str,
    request: SupersedeRequest,
    db: Session = Depends(get_db),
):
    """
    Supersede an insight with a new, updated version.
    
    Creates a new insight and marks the old one as superseded.
    """
    old_insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    if not old_insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    # Create new insight
    new_insight_id = f"I-{uuid.uuid4().hex[:12]}"
    new_insight = Insight(
        insight_id=new_insight_id,
        run_id=old_insight.run_id,
        step_id=old_insight.step_id,
        kind=old_insight.kind,
        statement=request.new_statement,
        confidence=request.new_confidence,
        status="accepted",  # New version starts as accepted
        impact=f"Supersedes: {old_insight.statement[:100]}",
        tags=old_insight.tags or [],
        source_section=old_insight.source_section,
    )
    
    # Mark old insight as superseded
    old_insight.status = "superseded"
    old_insight.superseded_by = new_insight_id
    
    # Create edge linking them
    edge = Edge(
        edge_id=f"E-{uuid.uuid4().hex[:12]}",
        run_id=old_insight.run_id,
        from_id=new_insight_id,
        from_type="insight",
        to_id=old_insight.insight_id,
        to_type="insight",
        relation_type="supersedes",
        extra_metadata={"reason": request.reason},
    )
    
    db.add(new_insight)
    db.add(edge)
    db.commit()
    
    return {
        "old_insight_id": insight_id,
        "new_insight_id": new_insight_id,
        "reason": request.reason,
    }


@router.get("/insight/{insight_id}/dependencies")
def get_insight_dependencies(
    insight_id: str,
    db: Session = Depends(get_db),
):
    """
    Get all dependencies and dependents for an insight.
    
    Returns:
    - depends_on: Insights this one is based on
    - dependents: Insights that depend on this one
    - decisions: Decisions that reference this insight
    """
    insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    if not insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    # Get what this insight depends on
    depends_on_edges = db.query(Edge).filter(
        Edge.from_id == insight_id,
        Edge.relation_type.in_(["depends_on", "derived_from", "supports"])
    ).all()
    
    depends_on = []
    for edge in depends_on_edges:
        target = db.query(Insight).filter(Insight.insight_id == edge.to_id).first()
        if target:
            depends_on.append({
                "insight_id": target.insight_id,
                "statement": target.statement,
                "kind": target.kind,
                "relation": edge.relation_type,
            })
    
    # Get what depends on this insight
    dependent_edges = db.query(Edge).filter(
        Edge.to_id == insight_id,
        Edge.relation_type.in_(["depends_on", "derived_from", "supports"])
    ).all()
    
    dependents = []
    for edge in dependent_edges:
        source = db.query(Insight).filter(Insight.insight_id == edge.from_id).first()
        if source:
            dependents.append({
                "insight_id": source.insight_id,
                "statement": source.statement,
                "kind": source.kind,
                "relation": edge.relation_type,
            })
    
    # Get decisions that reference this insight
    all_decisions = db.query(Decision).filter(Decision.run_id == insight.run_id).all()
    related_decisions = [
        {
            "decision_id": d.decision_id,
            "title": d.title,
            "chosen_option": d.chosen_option,
        }
        for d in all_decisions
        if insight_id in (d.linked_insight_ids or [])
    ]
    
    return {
        "insight_id": insight_id,
        "depends_on": depends_on,
        "depends_on_count": len(depends_on),
        "dependents": dependents,
        "dependents_count": len(dependents),
        "decisions": related_decisions,
        "decisions_count": len(related_decisions),
    }


@router.post("/insight/{insight_id}/evidence")
def add_evidence(
    insight_id: str,
    request: EvidenceCreate,
    db: Session = Depends(get_db),
):
    """
    Add evidence linking an insight to an artifact span.
    """
    insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    if not insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    artifact = db.query(Artifact).filter(Artifact.artifact_id == request.artifact_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail=f"Artifact {request.artifact_id} not found")
    
    evidence = Evidence(
        evidence_id=f"EV-{uuid.uuid4().hex[:12]}",
        insight_id=insight_id,
        artifact_id=request.artifact_id,
        start_char=request.start_char,
        end_char=request.end_char,
        excerpt=request.excerpt,
        relevance_score=request.relevance_score,
    )
    
    db.add(evidence)
    db.commit()
    db.refresh(evidence)
    
    return {
        "evidence_id": evidence.evidence_id,
        "insight_id": insight_id,
        "artifact_id": request.artifact_id,
        "excerpt": evidence.excerpt[:100],
    }


@router.get("/insight/{insight_id}/evidence")
def get_evidence(
    insight_id: str,
    db: Session = Depends(get_db),
):
    """
    Get all evidence for an insight.
    """
    insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
    if not insight:
        raise HTTPException(status_code=404, detail=f"Insight {insight_id} not found")
    
    evidence_items = db.query(Evidence).filter(Evidence.insight_id == insight_id).all()
    
    result = []
    for ev in evidence_items:
        artifact = db.query(Artifact).filter(Artifact.artifact_id == ev.artifact_id).first()
        result.append({
            "evidence_id": ev.evidence_id,
            "artifact_id": ev.artifact_id,
            "artifact_name": artifact.file_name if artifact else None,
            "artifact_type": artifact.artifact_type if artifact else None,
            "start_char": ev.start_char,
            "end_char": ev.end_char,
            "excerpt": ev.excerpt,
            "relevance_score": ev.relevance_score,
            "created_at": ev.created_at.isoformat(),
        })
    
    return {
        "insight_id": insight_id,
        "evidence_count": len(result),
        "evidence": result,
    }


@router.get("/{run_id}/summary")
def get_ledger_summary(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get a summary of the ledger for a run.
    
    Returns counts and key metrics without full insight data.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    insights = db.query(Insight).filter(Insight.run_id == run_id).all()
    
    # Count by kind
    by_kind = {}
    for insight in insights:
        if insight.kind not in by_kind:
            by_kind[insight.kind] = 0
        by_kind[insight.kind] += 1
    
    # Count by status
    by_status = {"proposed": 0, "accepted": 0, "superseded": 0}
    for insight in insights:
        if insight.status in by_status:
            by_status[insight.status] += 1
    
    # Average confidence
    avg_confidence = sum(i.confidence for i in insights) / len(insights) if insights else 0
    
    # Count with user overrides
    user_override_count = sum(1 for i in insights if i.user_confidence is not None)
    
    # Count low confidence (< 0.6)
    low_confidence_count = sum(1 for i in insights if i.confidence < 0.6)
    
    return {
        "run_id": run_id,
        "total_insights": len(insights),
        "by_kind": by_kind,
        "by_status": by_status,
        "avg_confidence": round(avg_confidence, 2),
        "user_override_count": user_override_count,
        "low_confidence_count": low_confidence_count,
    }



