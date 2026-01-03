"""API endpoints for graph visualization (Map View)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
import uuid
from datetime import datetime

from app.database import get_db
from app.storage.models import Run, Step, Artifact, Insight, Edge, Decision

router = APIRouter()


class NodeData(BaseModel):
    """Data for a graph node."""
    id: str
    type: str  # step, artifact, insight, decision
    label: str
    data: dict


class EdgeData(BaseModel):
    """Data for a graph edge."""
    id: str
    source: str
    target: str
    relation_type: str
    label: Optional[str] = None


class GraphResponse(BaseModel):
    """Full graph response for visualization."""
    run_id: str
    nodes: list[NodeData]
    edges: list[EdgeData]


class NodeDetailResponse(BaseModel):
    """Detailed information about a single node."""
    id: str
    type: str
    label: str
    inputs: list[dict]  # What went into this node
    outputs: list[dict]  # What this node produced
    claims: list[dict]  # Insights created
    decisions: list[dict]  # Decisions locked
    unknowns: list[dict]  # Open questions
    metadata: dict


class ForkRequest(BaseModel):
    """Request to fork from a node."""
    new_title: Optional[str] = None
    modified_constraints: Optional[list[str]] = None


@router.get("/{run_id}", response_model=GraphResponse)
def get_run_graph(
    run_id: str,
    include_artifacts: bool = True,
    include_insights: bool = True,
    include_decisions: bool = True,
    db: Session = Depends(get_db),
):
    """
    Get the full DAG for a run.
    
    Returns nodes (steps, artifacts, insights) and edges (relationships).
    Suitable for visualization with React Flow or similar.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    nodes = []
    edges = []
    
    # Add step nodes
    steps = db.query(Step).filter(Step.run_id == run_id).order_by(Step.started_at).all()
    for i, step in enumerate(steps):
        nodes.append(NodeData(
            id=step.step_id,
            type="step",
            label=step.mode_name.replace(" Mode", ""),
            data={
                "mode_name": step.mode_name,
                "stage_number": step.stage_number,
                "status": step.status,
                "started_at": step.started_at.isoformat() if step.started_at else None,
                "ended_at": step.ended_at.isoformat() if step.ended_at else None,
                "constraints_locked": step.constraints_locked or [],
                "order": i,
            }
        ))
        
        # Add edge from previous step to this step (sequential flow)
        if i > 0:
            edges.append(EdgeData(
                id=f"seq-{steps[i-1].step_id}-{step.step_id}",
                source=steps[i-1].step_id,
                target=step.step_id,
                relation_type="followed_by",
                label="then",
            ))
    
    # Add artifact nodes
    if include_artifacts:
        artifacts = db.query(Artifact).filter(Artifact.run_id == run_id).all()
        for artifact in artifacts:
            nodes.append(NodeData(
                id=artifact.artifact_id,
                type="artifact",
                label=artifact.file_name,
                data={
                    "artifact_type": artifact.artifact_type,
                    "file_path": artifact.file_path,
                    "step_id": artifact.step_id,
                    "sha256": artifact.sha256,
                    "created_at": artifact.created_at.isoformat(),
                }
            ))
            
            # Add edge from step to artifact
            edges.append(EdgeData(
                id=f"produces-{artifact.step_id}-{artifact.artifact_id}",
                source=artifact.step_id,
                target=artifact.artifact_id,
                relation_type="produced",
                label="produced",
            ))
    
    # Add insight nodes
    if include_insights:
        insights = db.query(Insight).filter(Insight.run_id == run_id).all()
        for insight in insights:
            nodes.append(NodeData(
                id=insight.insight_id,
                type="insight",
                label=insight.statement[:50] + "..." if len(insight.statement) > 50 else insight.statement,
                data={
                    "kind": insight.kind,
                    "statement": insight.statement,
                    "confidence": insight.confidence,
                    "user_confidence": insight.user_confidence,
                    "status": insight.status,
                    "impact": insight.impact,
                    "step_id": insight.step_id,
                    "tags": insight.tags or [],
                }
            ))
            
            # Add edge from step to insight
            edges.append(EdgeData(
                id=f"extracted-{insight.step_id}-{insight.insight_id}",
                source=insight.step_id,
                target=insight.insight_id,
                relation_type="extracted",
                label="extracted",
            ))
    
    # Add decision nodes
    if include_decisions:
        decisions = db.query(Decision).filter(Decision.run_id == run_id).all()
        for decision in decisions:
            nodes.append(NodeData(
                id=decision.decision_id,
                type="decision",
                label=decision.title,
                data={
                    "question": decision.question,
                    "chosen_option": decision.chosen_option,
                    "alternatives": decision.alternatives,
                    "rationale": decision.rationale,
                    "status": decision.status,
                    "confidence": decision.confidence,
                    "linked_insight_ids": decision.linked_insight_ids,
                }
            ))
            
            # Add edges from supporting insights to decision
            for insight_id in (decision.linked_insight_ids or []):
                edges.append(EdgeData(
                    id=f"supports-{insight_id}-{decision.decision_id}",
                    source=insight_id,
                    target=decision.decision_id,
                    relation_type="supports",
                    label="supports",
                ))
    
    # Add explicit edges from Edge table
    db_edges = db.query(Edge).filter(Edge.run_id == run_id).all()
    for edge in db_edges:
        edges.append(EdgeData(
            id=edge.edge_id,
            source=edge.from_id,
            target=edge.to_id,
            relation_type=edge.relation_type,
            label=edge.relation_type.replace("_", " "),
        ))
    
    return GraphResponse(
        run_id=run_id,
        nodes=nodes,
        edges=edges,
    )


@router.get("/{run_id}/node/{node_id}", response_model=NodeDetailResponse)
def get_node_detail(
    run_id: str,
    node_id: str,
    db: Session = Depends(get_db),
):
    """
    Get detailed information about a specific node.
    
    Returns inputs, outputs, claims, decisions, and unknowns.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    # Determine node type and fetch data
    step = db.query(Step).filter(Step.step_id == node_id).first()
    if step:
        return _get_step_detail(step, db)
    
    artifact = db.query(Artifact).filter(Artifact.artifact_id == node_id).first()
    if artifact:
        return _get_artifact_detail(artifact, db)
    
    insight = db.query(Insight).filter(Insight.insight_id == node_id).first()
    if insight:
        return _get_insight_detail(insight, db)
    
    decision = db.query(Decision).filter(Decision.decision_id == node_id).first()
    if decision:
        return _get_decision_detail(decision, db)
    
    raise HTTPException(status_code=404, detail=f"Node {node_id} not found")


def _get_step_detail(step: Step, db: Session) -> NodeDetailResponse:
    """Get detailed info for a step node."""
    # Get artifacts produced by this step
    artifacts = db.query(Artifact).filter(Artifact.step_id == step.step_id).all()
    outputs = [
        {"id": a.artifact_id, "type": "artifact", "name": a.file_name}
        for a in artifacts
    ]
    
    # Get insights extracted in this step
    insights = db.query(Insight).filter(Insight.step_id == step.step_id).all()
    claims = [
        {"id": i.insight_id, "kind": i.kind, "statement": i.statement, "confidence": i.confidence}
        for i in insights
    ]
    
    # Get decisions made based on insights from this step
    decisions = []
    for insight in insights:
        related_decisions = db.query(Decision).filter(
            Decision.linked_insight_ids.contains([insight.insight_id])
        ).all()
        for d in related_decisions:
            if d.decision_id not in [x["id"] for x in decisions]:
                decisions.append({
                    "id": d.decision_id,
                    "title": d.title,
                    "chosen_option": d.chosen_option,
                })
    
    # Get unknowns (insights of kind 'unknown')
    unknowns = [
        {"id": i.insight_id, "statement": i.statement}
        for i in insights if i.kind == "unknown"
    ]
    
    # Get inputs (context from previous step)
    inputs = []
    if step.input_context:
        inputs.append({
            "type": "context",
            "data": {
                "context_dump": step.input_context.get("context_dump", "")[:200] + "...",
                "objectives": step.input_context.get("objective", []),
            }
        })
    
    return NodeDetailResponse(
        id=step.step_id,
        type="step",
        label=step.mode_name,
        inputs=inputs,
        outputs=outputs,
        claims=claims,
        decisions=decisions,
        unknowns=unknowns,
        metadata={
            "mode_name": step.mode_name,
            "stage_number": step.stage_number,
            "status": step.status,
            "constraints_locked": step.constraints_locked or [],
        }
    )


def _get_artifact_detail(artifact: Artifact, db: Session) -> NodeDetailResponse:
    """Get detailed info for an artifact node."""
    # Get the step that produced this artifact
    step = db.query(Step).filter(Step.step_id == artifact.step_id).first()
    inputs = [{
        "id": step.step_id,
        "type": "step",
        "name": step.mode_name,
    }] if step else []
    
    # No direct outputs from artifacts
    outputs = []
    
    # Get insights that reference this artifact (via evidence)
    from app.storage.models import Evidence
    evidence_items = db.query(Evidence).filter(Evidence.artifact_id == artifact.artifact_id).all()
    claims = []
    for ev in evidence_items:
        insight = db.query(Insight).filter(Insight.insight_id == ev.insight_id).first()
        if insight:
            claims.append({
                "id": insight.insight_id,
                "kind": insight.kind,
                "statement": insight.statement,
                "excerpt": ev.excerpt[:100] if ev.excerpt else "",
            })
    
    return NodeDetailResponse(
        id=artifact.artifact_id,
        type="artifact",
        label=artifact.file_name,
        inputs=inputs,
        outputs=outputs,
        claims=claims,
        decisions=[],
        unknowns=[],
        metadata={
            "artifact_type": artifact.artifact_type,
            "file_path": artifact.file_path,
            "sha256": artifact.sha256,
        }
    )


def _get_insight_detail(insight: Insight, db: Session) -> NodeDetailResponse:
    """Get detailed info for an insight node."""
    # Get the step that produced this insight
    step = db.query(Step).filter(Step.step_id == insight.step_id).first()
    inputs = [{
        "id": step.step_id,
        "type": "step",
        "name": step.mode_name,
    }] if step else []
    
    # Get evidence for this insight
    from app.storage.models import Evidence
    evidence_items = db.query(Evidence).filter(Evidence.insight_id == insight.insight_id).all()
    for ev in evidence_items:
        inputs.append({
            "id": ev.artifact_id,
            "type": "evidence",
            "excerpt": ev.excerpt[:100] if ev.excerpt else "",
        })
    
    # Get decisions that rely on this insight
    decisions = db.query(Decision).all()
    related_decisions = [
        {"id": d.decision_id, "title": d.title, "chosen_option": d.chosen_option}
        for d in decisions
        if insight.insight_id in (d.linked_insight_ids or [])
    ]
    
    # Get insights that depend on this one
    edges = db.query(Edge).filter(
        Edge.to_id == insight.insight_id,
        Edge.relation_type.in_(["depends_on", "derived_from"])
    ).all()
    outputs = [
        {"id": e.from_id, "relation": e.relation_type}
        for e in edges
    ]
    
    return NodeDetailResponse(
        id=insight.insight_id,
        type="insight",
        label=insight.statement[:50],
        inputs=inputs,
        outputs=outputs,
        claims=[{
            "id": insight.insight_id,
            "kind": insight.kind,
            "statement": insight.statement,
            "confidence": insight.confidence,
        }],
        decisions=related_decisions,
        unknowns=[],
        metadata={
            "kind": insight.kind,
            "status": insight.status,
            "confidence": insight.confidence,
            "user_confidence": insight.user_confidence,
            "impact": insight.impact,
            "tags": insight.tags or [],
        }
    )


def _get_decision_detail(decision: Decision, db: Session) -> NodeDetailResponse:
    """Get detailed info for a decision node."""
    # Get linked insights
    insights = []
    for insight_id in (decision.linked_insight_ids or []):
        insight = db.query(Insight).filter(Insight.insight_id == insight_id).first()
        if insight:
            insights.append({
                "id": insight.insight_id,
                "kind": insight.kind,
                "statement": insight.statement,
            })
    
    return NodeDetailResponse(
        id=decision.decision_id,
        type="decision",
        label=decision.title,
        inputs=insights,
        outputs=[],
        claims=[],
        decisions=[{
            "id": decision.decision_id,
            "title": decision.title,
            "question": decision.question,
            "chosen_option": decision.chosen_option,
            "alternatives": decision.alternatives,
            "rationale": decision.rationale,
        }],
        unknowns=[],
        metadata={
            "status": decision.status,
            "confidence": decision.confidence,
        }
    )


@router.post("/{run_id}/fork/{node_id}")
def fork_from_node(
    run_id: str,
    node_id: str,
    request: ForkRequest,
    db: Session = Depends(get_db),
):
    """
    Fork a run from a specific node.
    
    Creates a new run that starts from the state at that node,
    allowing re-exploration with different constraints.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    # Find the step to fork from
    step = db.query(Step).filter(Step.step_id == node_id).first()
    if not step:
        raise HTTPException(status_code=404, detail=f"Step {node_id} not found")
    
    # Create new run
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    new_run_id = f"R-{timestamp}-{uuid.uuid4().hex[:8]}"
    
    # Gather constraints up to this step
    previous_steps = db.query(Step).filter(
        Step.run_id == run_id,
        Step.started_at <= step.started_at
    ).all()
    
    locked_constraints = []
    for s in previous_steps:
        locked_constraints.extend(s.constraints_locked or [])
    
    # Apply modified constraints if provided
    if request.modified_constraints:
        locked_constraints = request.modified_constraints
    
    new_run = Run(
        run_id=new_run_id,
        title=request.new_title or f"Fork of {run.title} from {step.mode_name}",
        context_dump=run.context_dump,
        objective=run.objective,
        risk_profile=run.risk_profile,
        status="pending",
        current_stage=step.stage_number,
        locked_constraints=locked_constraints,
    )
    
    db.add(new_run)
    db.commit()
    db.refresh(new_run)
    
    return {
        "forked_run_id": new_run_id,
        "forked_from_step": node_id,
        "starting_stage": step.stage_number,
        "inherited_constraints": locked_constraints,
    }


@router.get("/{run_id}/layout")
def get_suggested_layout(
    run_id: str,
    db: Session = Depends(get_db),
):
    """
    Get suggested node positions for layout.
    
    Returns x,y coordinates for each node suitable for dagre layout.
    """
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    positions = {}
    
    # Layout steps vertically by stage, horizontally by order within stage
    steps = db.query(Step).filter(Step.run_id == run_id).order_by(Step.started_at).all()
    
    stage_counts = {}
    for step in steps:
        stage = step.stage_number
        if stage not in stage_counts:
            stage_counts[stage] = 0
        
        x = stage_counts[stage] * 300
        y = stage * 200
        
        positions[step.step_id] = {"x": x, "y": y}
        stage_counts[stage] += 1
    
    # Layout artifacts below their steps
    artifacts = db.query(Artifact).filter(Artifact.run_id == run_id).all()
    artifact_counts = {}
    for artifact in artifacts:
        if artifact.step_id in positions:
            step_pos = positions[artifact.step_id]
            if artifact.step_id not in artifact_counts:
                artifact_counts[artifact.step_id] = 0
            
            x = step_pos["x"] + artifact_counts[artifact.step_id] * 150
            y = step_pos["y"] + 100
            
            positions[artifact.artifact_id] = {"x": x, "y": y}
            artifact_counts[artifact.step_id] += 1
    
    # Layout insights further below
    insights = db.query(Insight).filter(Insight.run_id == run_id).all()
    insight_counts = {}
    for insight in insights:
        if insight.step_id in positions:
            step_pos = positions[insight.step_id]
            if insight.step_id not in insight_counts:
                insight_counts[insight.step_id] = 0
            
            x = step_pos["x"] + insight_counts[insight.step_id] * 150
            y = step_pos["y"] + 200
            
            positions[insight.insight_id] = {"x": x, "y": y}
            insight_counts[insight.step_id] += 1
    
    return {"positions": positions}



