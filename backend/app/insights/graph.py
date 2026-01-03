"""Insight Graph - Manage relationships between insights."""

from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_
import uuid

from app.storage.models import Insight, Edge, Run, Step


class InsightGraph:
    """
    Manages the graph of relationships between insights.
    
    Relationship types:
    - supports: Insight A provides evidence for Insight B
    - contradicts: Insight A conflicts with Insight B
    - derived_from: Insight A was derived from Insight B
    - depends_on: Insight A requires Insight B to be true
    - blocks: Insight A prevents Insight B
    - resolves: Insight A addresses/resolves Insight B
    """
    
    VALID_RELATIONSHIPS = [
        "supports",
        "contradicts",
        "derived_from",
        "depends_on",
        "blocks",
        "resolves",
    ]
    
    def __init__(self, db: Session):
        self.db = db
    
    def add_edge(
        self,
        run_id: str,
        from_id: str,
        to_id: str,
        relationship: str,
        from_type: str = "insight",
        to_type: str = "insight",
        metadata: Optional[dict] = None,
    ) -> Edge:
        """
        Add an edge between two entities.
        
        Args:
            run_id: The run this edge belongs to
            from_id: ID of the source entity
            to_id: ID of the target entity
            relationship: Type of relationship
            from_type: Type of source entity (insight, artifact, step, constraint)
            to_type: Type of target entity
            metadata: Optional additional metadata
            
        Returns:
            The created Edge
        """
        if relationship not in self.VALID_RELATIONSHIPS:
            raise ValueError(f"Invalid relationship: {relationship}. Must be one of {self.VALID_RELATIONSHIPS}")
        
        edge = Edge(
            edge_id=f"E-{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            from_type=from_type,
            from_id=from_id,
            to_type=to_type,
            to_id=to_id,
            relationship=relationship,
            extra_metadata=metadata or {},
        )
        
        self.db.add(edge)
        self.db.commit()
        self.db.refresh(edge)
        
        return edge
    
    def get_edges_from(
        self,
        entity_id: str,
        relationship: Optional[str] = None,
    ) -> list[Edge]:
        """Get all edges originating from an entity."""
        query = self.db.query(Edge).filter(Edge.from_id == entity_id)
        if relationship:
            query = query.filter(Edge.relation_type == relationship)
        return query.all()
    
    def get_edges_to(
        self,
        entity_id: str,
        relationship: Optional[str] = None,
    ) -> list[Edge]:
        """Get all edges pointing to an entity."""
        query = self.db.query(Edge).filter(Edge.to_id == entity_id)
        if relationship:
            query = query.filter(Edge.relation_type == relationship)
        return query.all()
    
    def get_supporting_insights(self, insight_id: str) -> list[Insight]:
        """Get all insights that support a given insight."""
        edges = self.get_edges_to(insight_id, "supports")
        insight_ids = [e.from_id for e in edges if e.from_type == "insight"]
        
        if not insight_ids:
            return []
        
        return self.db.query(Insight).filter(Insight.insight_id.in_(insight_ids)).all()
    
    def get_contradicting_insights(self, insight_id: str) -> list[Insight]:
        """Get all insights that contradict a given insight."""
        edges = self.get_edges_to(insight_id, "contradicts")
        insight_ids = [e.from_id for e in edges if e.from_type == "insight"]
        
        if not insight_ids:
            return []
        
        return self.db.query(Insight).filter(Insight.insight_id.in_(insight_ids)).all()
    
    def get_insight_provenance(self, insight_id: str) -> list[dict]:
        """
        Trace the provenance of an insight back through the pipeline.
        
        Returns a chain of insights/steps that led to this insight.
        """
        provenance = []
        visited = set()
        queue = [insight_id]
        
        while queue:
            current_id = queue.pop(0)
            if current_id in visited:
                continue
            visited.add(current_id)
            
            # Get edges pointing to this entity
            edges = self.get_edges_to(current_id, "derived_from")
            edges.extend(self.get_edges_to(current_id, "depends_on"))
            
            for edge in edges:
                provenance.append({
                    "from_type": edge.from_type,
                    "from_id": edge.from_id,
                    "relationship": edge.relation_type,
                    "to_id": edge.to_id,
                })
                
                if edge.from_id not in visited:
                    queue.append(edge.from_id)
        
        return provenance
    
    def get_run_graph(self, run_id: str) -> dict:
        """
        Get the full insight graph for a run.
        
        Returns a dict suitable for visualization:
        {
            "nodes": [{"id": ..., "type": ..., "data": ...}],
            "edges": [{"from": ..., "to": ..., "relationship": ...}]
        }
        """
        # Get all insights for this run
        insights = self.db.query(Insight).filter(Insight.run_id == run_id).all()
        
        # Get all steps for this run
        steps = self.db.query(Step).filter(Step.run_id == run_id).all()
        
        # Get all edges for this run
        edges = self.db.query(Edge).filter(Edge.run_id == run_id).all()
        
        # Build nodes
        nodes = []
        
        for insight in insights:
            nodes.append({
                "id": insight.insight_id,
                "type": "insight",
                "data": {
                    "kind": insight.kind,
                    "statement": insight.statement,
                    "confidence": insight.confidence,
                    "step_id": insight.step_id,
                },
            })
        
        for step in steps:
            nodes.append({
                "id": step.step_id,
                "type": "step",
                "data": {
                    "mode_name": step.mode_name,
                    "stage_number": step.stage_number,
                    "status": step.status,
                },
            })
        
        # Build edges
        edge_list = []
        for edge in edges:
            edge_list.append({
                "from": edge.from_id,
                "to": edge.to_id,
                "relationship": edge.relation_type,
                "from_type": edge.from_type,
                "to_type": edge.to_type,
            })
        
        # Add implicit step -> insight edges
        for insight in insights:
            edge_list.append({
                "from": insight.step_id,
                "to": insight.insight_id,
                "relationship": "produced",
                "from_type": "step",
                "to_type": "insight",
            })
        
        return {
            "nodes": nodes,
            "edges": edge_list,
        }
    
    def find_conflicts(self, run_id: str) -> list[dict]:
        """
        Find conflicting insights within a run.
        
        Returns list of conflict pairs.
        """
        conflicts = []
        
        # Get all contradiction edges
        edges = self.db.query(Edge).filter(
            and_(
                Edge.run_id == run_id,
                Edge.relation_type == "contradicts"
            )
        ).all()
        
        for edge in edges:
            from_insight = self.db.query(Insight).filter(
                Insight.insight_id == edge.from_id
            ).first()
            to_insight = self.db.query(Insight).filter(
                Insight.insight_id == edge.to_id
            ).first()
            
            if from_insight and to_insight:
                conflicts.append({
                    "insight_a": {
                        "id": from_insight.insight_id,
                        "statement": from_insight.statement,
                        "kind": from_insight.kind,
                    },
                    "insight_b": {
                        "id": to_insight.insight_id,
                        "statement": to_insight.statement,
                        "kind": to_insight.kind,
                    },
                })
        
        return conflicts

