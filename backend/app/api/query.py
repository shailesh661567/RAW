"""API endpoints for querying the knowledge base."""

from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from app.database import get_db
from app.storage.models import Insight, Artifact, Run, Step, Chunk, Edge
from app.config import settings

router = APIRouter()


class QueryRequest(BaseModel):
    """Request for knowledge query."""
    query: str
    run_id: Optional[str] = None  # Scope to specific run
    include_artifacts: bool = True
    include_insights: bool = True
    limit: int = 20


class VectorQueryRequest(BaseModel):
    """Request for semantic vector search."""
    query: str
    run_id: Optional[str] = None
    kind: Optional[str] = None  # Filter by insight kind
    limit: int = 20


class StructuredQueryRequest(BaseModel):
    """Request for structured (SQL-ish) search."""
    run_id: Optional[str] = None
    kinds: Optional[List[str]] = None  # insight kinds to include
    min_confidence: Optional[float] = None
    max_confidence: Optional[float] = None
    status: Optional[str] = None  # proposed, accepted, superseded
    stage: Optional[int] = None  # filter by stage number
    has_evidence: Optional[bool] = None  # only insights with evidence
    tags: Optional[List[str]] = None  # filter by tags
    limit: int = 50


class GraphQueryRequest(BaseModel):
    """Request for graph traversal query."""
    start_node_id: str
    direction: str = "both"  # upstream, downstream, both
    relation_types: Optional[List[str]] = None  # depends_on, supports, etc.
    max_depth: int = 3


class HybridQueryRequest(BaseModel):
    """Request combining semantic, keyword, and structured search."""
    query: str
    run_id: Optional[str] = None
    kinds: Optional[List[str]] = None
    min_confidence: Optional[float] = None
    limit: int = 20
    weights: Optional[dict] = None  # {"vector": 0.5, "keyword": 0.3, "structured": 0.2}


class SearchResult(BaseModel):
    """A single search result."""
    type: str  # insight, artifact, chunk
    id: str
    content: str
    score: float
    metadata: dict


@router.post("/search")
def search_knowledge(
    request: QueryRequest,
    db: Session = Depends(get_db),
):
    """
    Search across all knowledge in the system.
    
    Combines:
    - Keyword search in insights
    - Keyword search in artifacts
    - Vector search (if ChromaDB is configured)
    """
    results = []
    query_lower = request.query.lower()
    query_terms = query_lower.split()
    
    # Search insights
    if request.include_insights:
        insight_query = db.query(Insight)
        
        if request.run_id:
            insight_query = insight_query.filter(Insight.run_id == request.run_id)
        
        # Simple keyword matching
        insights = insight_query.all()
        for insight in insights:
            statement_lower = insight.statement.lower()
            matches = sum(1 for term in query_terms if term in statement_lower)
            if matches > 0:
                score = matches / len(query_terms)
                results.append({
                    "type": "insight",
                    "id": insight.insight_id,
                    "content": insight.statement,
                    "score": score,
                    "metadata": {
                        "run_id": insight.run_id,
                        "step_id": insight.step_id,
                        "kind": insight.kind,
                        "confidence": insight.confidence,
                    },
                })
    
    # Search artifact content (via chunks if available, otherwise skip)
    if request.include_artifacts:
        chunk_query = db.query(Chunk)
        
        if request.run_id:
            chunk_query = chunk_query.join(Artifact).filter(Artifact.run_id == request.run_id)
        
        chunks = chunk_query.limit(500).all()  # Limit for performance
        for chunk in chunks:
            content_lower = chunk.content.lower()
            matches = sum(1 for term in query_terms if term in content_lower)
            if matches > 0:
                score = matches / len(query_terms)
                results.append({
                    "type": "chunk",
                    "id": chunk.chunk_id,
                    "content": chunk.content[:500],  # Truncate for response
                    "score": score,
                    "metadata": {
                        "artifact_id": chunk.artifact_id,
                    },
                })
    
    # Sort by score and limit
    results.sort(key=lambda x: x["score"], reverse=True)
    results = results[:request.limit]
    
    return {
        "query": request.query,
        "result_count": len(results),
        "results": results,
    }


@router.post("/vector")
def vector_search(
    request: VectorQueryRequest,
    db: Session = Depends(get_db),
):
    """
    Semantic search using vector embeddings.
    
    Searches insights and artifact chunks by meaning, not exact keywords.
    """
    from app.storage.vector_store import VectorStore
    
    try:
        vector_store = VectorStore()
        
        results = []
        
        # Search insights
        insight_results = vector_store.search_insights(
            query=request.query,
            run_id=request.run_id,
            kind=request.kind,
            n_results=request.limit,
        )
        
        for r in insight_results:
            # Get full insight from DB
            insight = db.query(Insight).filter(Insight.insight_id == r["id"]).first()
            if insight:
                results.append({
                    "type": "insight",
                    "id": r["id"],
                    "content": insight.statement,
                    "score": 1 - r.get("distance", 0),  # Convert distance to similarity
                    "metadata": {
                        "run_id": insight.run_id,
                        "step_id": insight.step_id,
                        "kind": insight.kind,
                        "confidence": insight.confidence,
                        "status": insight.status,
                    },
                })
        
        # Search artifact chunks
        chunk_results = vector_store.search_artifacts(
            query=request.query,
            run_id=request.run_id,
            n_results=request.limit,
        )
        
        for r in chunk_results:
            results.append({
                "type": "chunk",
                "id": r["id"],
                "content": r.get("content", "")[:500],
                "score": 1 - r.get("distance", 0),
                "metadata": r.get("metadata", {}),
            })
        
        # Sort by score and limit
        results.sort(key=lambda x: x["score"], reverse=True)
        results = results[:request.limit]
        
        return {
            "query": request.query,
            "search_type": "vector",
            "result_count": len(results),
            "results": results,
        }
    except Exception as e:
        # Fallback to keyword search if vector store not available
        return {
            "query": request.query,
            "search_type": "vector_fallback",
            "error": str(e),
            "results": [],
        }


@router.post("/structured")
def structured_query(
    request: StructuredQueryRequest,
    db: Session = Depends(get_db),
):
    """
    Structured query with SQL-like filters.
    
    Filter insights by confidence, kind, status, stage, etc.
    """
    from app.storage.models import Evidence
    
    query = db.query(Insight)
    
    # Apply filters
    if request.run_id:
        query = query.filter(Insight.run_id == request.run_id)
    
    if request.kinds:
        query = query.filter(Insight.kind.in_(request.kinds))
    
    if request.min_confidence is not None:
        query = query.filter(Insight.confidence >= request.min_confidence)
    
    if request.max_confidence is not None:
        query = query.filter(Insight.confidence <= request.max_confidence)
    
    if request.status:
        query = query.filter(Insight.status == request.status)
    
    if request.stage:
        # Filter by step's stage number
        query = query.join(Step, Insight.step_id == Step.step_id)
        query = query.filter(Step.stage_number == request.stage)
    
    # Execute query
    insights = query.order_by(Insight.created_at.desc()).limit(request.limit).all()
    
    # Post-filter for evidence if requested
    if request.has_evidence is not None:
        filtered_insights = []
        for insight in insights:
            evidence_count = db.query(Evidence).filter(
                Evidence.insight_id == insight.insight_id
            ).count()
            has_ev = evidence_count > 0
            if has_ev == request.has_evidence:
                filtered_insights.append(insight)
        insights = filtered_insights
    
    # Post-filter for tags if requested
    if request.tags:
        insights = [
            i for i in insights
            if any(tag in (i.tags or []) for tag in request.tags)
        ]
    
    results = []
    for insight in insights:
        step = db.query(Step).filter(Step.step_id == insight.step_id).first()
        results.append({
            "type": "insight",
            "id": insight.insight_id,
            "content": insight.statement,
            "score": insight.confidence,
            "metadata": {
                "run_id": insight.run_id,
                "step_id": insight.step_id,
                "kind": insight.kind,
                "confidence": insight.confidence,
                "user_confidence": insight.user_confidence,
                "status": insight.status,
                "stage": step.stage_number if step else None,
                "mode": step.mode_name if step else None,
                "tags": insight.tags or [],
            },
        })
    
    return {
        "search_type": "structured",
        "filters_applied": {
            "run_id": request.run_id,
            "kinds": request.kinds,
            "min_confidence": request.min_confidence,
            "max_confidence": request.max_confidence,
            "status": request.status,
            "stage": request.stage,
            "has_evidence": request.has_evidence,
            "tags": request.tags,
        },
        "result_count": len(results),
        "results": results,
    }


@router.post("/graph")
def graph_query(
    request: GraphQueryRequest,
    db: Session = Depends(get_db),
):
    """
    Graph traversal query.
    
    Find upstream (what this depends on) or downstream (what depends on this) nodes.
    """
    # Verify start node exists
    insight = db.query(Insight).filter(Insight.insight_id == request.start_node_id).first()
    if not insight:
        raise HTTPException(status_code=404, detail=f"Node {request.start_node_id} not found")
    
    visited = set()
    nodes = []
    edges_found = []
    
    def traverse(node_id: str, depth: int, direction: str):
        if depth > request.max_depth or node_id in visited:
            return
        
        visited.add(node_id)
        
        # Get the node
        node = db.query(Insight).filter(Insight.insight_id == node_id).first()
        if node:
            nodes.append({
                "id": node.insight_id,
                "type": "insight",
                "kind": node.kind,
                "statement": node.statement,
                "confidence": node.confidence,
                "depth": depth,
            })
        
        # Get edges based on direction
        if direction in ["upstream", "both"]:
            # Edges where this node is the source (depends_on points to what we depend on)
            upstream_edges = db.query(Edge).filter(Edge.from_id == node_id)
            if request.relation_types:
                upstream_edges = upstream_edges.filter(Edge.relation_type.in_(request.relation_types))
            
            for edge in upstream_edges.all():
                edges_found.append({
                    "from": edge.from_id,
                    "to": edge.to_id,
                    "relation": edge.relation_type,
                    "direction": "upstream",
                })
                traverse(edge.to_id, depth + 1, "upstream")
        
        if direction in ["downstream", "both"]:
            # Edges where this node is the target (something depends on us)
            downstream_edges = db.query(Edge).filter(Edge.to_id == node_id)
            if request.relation_types:
                downstream_edges = downstream_edges.filter(Edge.relation_type.in_(request.relation_types))
            
            for edge in downstream_edges.all():
                edges_found.append({
                    "from": edge.from_id,
                    "to": edge.to_id,
                    "relation": edge.relation_type,
                    "direction": "downstream",
                })
                traverse(edge.from_id, depth + 1, "downstream")
    
    # Start traversal
    traverse(request.start_node_id, 0, request.direction)
    
    return {
        "search_type": "graph",
        "start_node": request.start_node_id,
        "direction": request.direction,
        "max_depth": request.max_depth,
        "node_count": len(nodes),
        "edge_count": len(edges_found),
        "nodes": nodes,
        "edges": edges_found,
    }


@router.post("/hybrid")
def hybrid_search(
    request: HybridQueryRequest,
    db: Session = Depends(get_db),
):
    """
    Hybrid search combining vector, keyword, and structured filtering.
    
    Combines multiple search methods with configurable weights.
    """
    from app.storage.vector_store import VectorStore
    
    weights = request.weights or {"vector": 0.5, "keyword": 0.3, "structured": 0.2}
    
    all_results = {}  # id -> {scores, content, metadata}
    
    # 1. Vector search
    try:
        vector_store = VectorStore()
        vector_results = vector_store.search_insights(
            query=request.query,
            run_id=request.run_id,
            kind=request.kinds[0] if request.kinds and len(request.kinds) == 1 else None,
            n_results=request.limit * 2,
        )
        
        for r in vector_results:
            insight = db.query(Insight).filter(Insight.insight_id == r["id"]).first()
            if insight:
                all_results[r["id"]] = {
                    "id": r["id"],
                    "type": "insight",
                    "content": insight.statement,
                    "vector_score": 1 - r.get("distance", 0),
                    "keyword_score": 0,
                    "structured_score": 0,
                    "metadata": {
                        "run_id": insight.run_id,
                        "kind": insight.kind,
                        "confidence": insight.confidence,
                        "status": insight.status,
                    },
                }
    except Exception:
        pass  # Vector store not available
    
    # 2. Keyword search
    query_terms = request.query.lower().split()
    insight_query = db.query(Insight)
    if request.run_id:
        insight_query = insight_query.filter(Insight.run_id == request.run_id)
    if request.kinds:
        insight_query = insight_query.filter(Insight.kind.in_(request.kinds))
    
    for insight in insight_query.all():
        statement_lower = insight.statement.lower()
        matches = sum(1 for term in query_terms if term in statement_lower)
        if matches > 0:
            keyword_score = matches / len(query_terms)
            
            if insight.insight_id in all_results:
                all_results[insight.insight_id]["keyword_score"] = keyword_score
            else:
                all_results[insight.insight_id] = {
                    "id": insight.insight_id,
                    "type": "insight",
                    "content": insight.statement,
                    "vector_score": 0,
                    "keyword_score": keyword_score,
                    "structured_score": 0,
                    "metadata": {
                        "run_id": insight.run_id,
                        "kind": insight.kind,
                        "confidence": insight.confidence,
                        "status": insight.status,
                    },
                }
    
    # 3. Structured scoring (based on filters match)
    for id, result in all_results.items():
        structured_score = 0
        
        # Higher score for accepted status
        if result["metadata"].get("status") == "accepted":
            structured_score += 0.3
        
        # Higher score for high confidence
        conf = result["metadata"].get("confidence", 0.5)
        if request.min_confidence and conf >= request.min_confidence:
            structured_score += 0.3
        
        # Kind match bonus
        if request.kinds and result["metadata"].get("kind") in request.kinds:
            structured_score += 0.4
        
        result["structured_score"] = min(1.0, structured_score)
    
    # 4. Compute final weighted scores
    results = []
    for id, result in all_results.items():
        final_score = (
            result["vector_score"] * weights.get("vector", 0.5) +
            result["keyword_score"] * weights.get("keyword", 0.3) +
            result["structured_score"] * weights.get("structured", 0.2)
        )
        
        results.append({
            "type": result["type"],
            "id": result["id"],
            "content": result["content"],
            "score": round(final_score, 3),
            "component_scores": {
                "vector": round(result["vector_score"], 3),
                "keyword": round(result["keyword_score"], 3),
                "structured": round(result["structured_score"], 3),
            },
            "metadata": result["metadata"],
        })
    
    # Sort by final score
    results.sort(key=lambda x: x["score"], reverse=True)
    results = results[:request.limit]
    
    return {
        "query": request.query,
        "search_type": "hybrid",
        "weights": weights,
        "result_count": len(results),
        "results": results,
    }


@router.post("/ask")
def ask_question(
    request: QueryRequest,
    db: Session = Depends(get_db),
):
    """
    Ask a question and get an AI-generated answer with citations.
    
    Enhanced with:
    - Synthesized answer from multiple sources
    - Follow-up questions to explore further
    - Conflict detection when sources disagree
    - Confidence summary of cited sources
    """
    # First, search for relevant content using hybrid search
    hybrid_request = HybridQueryRequest(
        query=request.query,
        run_id=request.run_id,
        limit=20,
    )
    search_results = hybrid_search(hybrid_request, db)
    
    if not search_results.get("results"):
        return {
            "query": request.query,
            "answer": "No relevant information found in the knowledge base.",
            "citations": [],
            "follow_up_questions": [],
            "conflicts": [],
            "confidence_summary": {"high": 0, "medium": 0, "low": 0},
        }
    
    results = search_results["results"][:15]
    
    # Build context from search results with metadata
    context_parts = []
    for i, result in enumerate(results):
        kind = result.get("metadata", {}).get("kind", "insight")
        confidence = result.get("metadata", {}).get("confidence", 0.5)
        conf_label = "HIGH" if confidence >= 0.8 else "MEDIUM" if confidence >= 0.5 else "LOW"
        context_parts.append(f"[{i+1}] ({kind}, {conf_label} confidence) {result['content']}")
    
    context = "\n\n".join(context_parts)
    
    # Detect potential conflicts (contradicting edges between cited insights)
    cited_ids = [r["id"] for r in results]
    conflicts = _detect_conflicts(db, cited_ids)
    
    # Calculate confidence summary
    confidence_summary = {"high": 0, "medium": 0, "low": 0}
    for r in results:
        conf = r.get("metadata", {}).get("confidence", 0.5)
        if conf >= 0.8:
            confidence_summary["high"] += 1
        elif conf >= 0.5:
            confidence_summary["medium"] += 1
        else:
            confidence_summary["low"] += 1
    
    # Generate answer using LLM with enhanced prompt
    try:
        from openai import OpenAI
        client = OpenAI(api_key=settings.openai_api_key)
        
        conflict_context = ""
        if conflicts:
            conflict_context = "\n\nNOTE: Some sources may conflict:\n" + "\n".join(
                f"- {c['insight_a_statement'][:80]}... vs {c['insight_b_statement'][:80]}..."
                for c in conflicts[:3]
            )
        
        response = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {
                    "role": "system",
                    "content": """You are a knowledge synthesis assistant. Your job is to:
1. Synthesize information from multiple sources into a coherent answer
2. Always cite sources using [1], [2], etc. format
3. Highlight any uncertainties or disagreements between sources
4. Be direct and actionable

After your answer, provide:
- 2-3 follow-up questions the user might want to explore
- Note if you couldn't fully answer from the available context"""
                },
                {
                    "role": "user",
                    "content": f"""Context from knowledge base:
{context}
{conflict_context}

Question: {request.query}

Provide:
1. A synthesized answer with citations [1], [2], etc.
2. Note any conflicting information
3. Suggest 2-3 follow-up questions

Format your response as:
## Answer
[Your synthesized answer with citations]

## Conflicts (if any)
[Note any disagreements between sources]

## Follow-up Questions
1. [Question 1]
2. [Question 2]
3. [Question 3]"""
                },
            ],
            temperature=0.3,
            max_tokens=1500,
        )
        
        full_response = response.choices[0].message.content or ""
        
        # Parse the response to extract sections
        answer = full_response
        follow_up_questions = []
        detected_conflicts_from_llm = []
        
        if "## Answer" in full_response:
            parts = full_response.split("##")
            for part in parts:
                part = part.strip()
                if part.startswith("Answer"):
                    answer = part[6:].strip()
                elif part.startswith("Follow-up Questions") or part.startswith("Follow-Up Questions"):
                    lines = part.split("\n")[1:]
                    for line in lines:
                        line = line.strip()
                        if line and line[0].isdigit():
                            # Remove the leading number and punctuation
                            q = line.lstrip("0123456789.)-").strip()
                            if q and len(q) > 10:
                                follow_up_questions.append(q)
                elif part.startswith("Conflicts"):
                    conflict_text = part[9:].strip()
                    if conflict_text and conflict_text.lower() not in ["none", "n/a", "no conflicts"]:
                        detected_conflicts_from_llm.append(conflict_text)
        
        # Build citation objects with more metadata
        citations = []
        for i, r in enumerate(results[:10]):
            citations.append({
                "index": i + 1,
                "type": r["type"],
                "id": r["id"],
                "content": r["content"][:200],
                "kind": r.get("metadata", {}).get("kind", "insight"),
                "confidence": r.get("metadata", {}).get("confidence", 0.5),
                "score": r.get("score", 0),
            })
        
        # Combine detected conflicts
        all_conflicts = conflicts + [
            {"description": c} for c in detected_conflicts_from_llm
        ]
        
        return {
            "query": request.query,
            "answer": answer,
            "citations": citations,
            "follow_up_questions": follow_up_questions[:5],
            "conflicts": all_conflicts,
            "confidence_summary": confidence_summary,
            "source_count": len(results),
        }
        
    except Exception as e:
        # Fallback to just returning search results
        return {
            "query": request.query,
            "answer": f"Could not generate answer: {str(e)}. See citations below for relevant information.",
            "citations": [
                {
                    "index": i + 1,
                    "type": r["type"],
                    "id": r["id"],
                    "content": r["content"][:200],
                    "kind": r.get("metadata", {}).get("kind", "insight"),
                    "confidence": r.get("metadata", {}).get("confidence", 0.5),
                }
                for i, r in enumerate(results[:10])
            ],
            "follow_up_questions": [],
            "conflicts": conflicts,
            "confidence_summary": confidence_summary,
        }


def _detect_conflicts(db: Session, insight_ids: list[str]) -> list[dict]:
    """
    Detect conflicting insights among the provided IDs.
    
    Looks for 'contradicts' edges between any of the cited insights.
    """
    if not insight_ids or len(insight_ids) < 2:
        return []
    
    conflicts = []
    
    # Query for contradiction edges between any of the cited insights
    contradiction_edges = db.query(Edge).filter(
        Edge.relation_type == "contradicts",
        or_(
            and_(Edge.from_id.in_(insight_ids), Edge.to_id.in_(insight_ids)),
        )
    ).all()
    
    for edge in contradiction_edges:
        # Get both insights
        insight_a = db.query(Insight).filter(Insight.insight_id == edge.from_id).first()
        insight_b = db.query(Insight).filter(Insight.insight_id == edge.to_id).first()
        
        if insight_a and insight_b:
            conflicts.append({
                "type": "contradiction",
                "insight_a_id": insight_a.insight_id,
                "insight_a_statement": insight_a.statement[:150],
                "insight_b_id": insight_b.insight_id,
                "insight_b_statement": insight_b.statement[:150],
                "edge_id": edge.edge_id,
            })
    
    return conflicts


@router.get("/runs/{run_id}/summary")
def get_run_summary(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Get a summary of insights and decisions from a run."""
    run = db.query(Run).filter(Run.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    
    insights = db.query(Insight).filter(Insight.run_id == run_id).all()
    
    # Group by kind
    by_kind = {}
    for insight in insights:
        if insight.kind not in by_kind:
            by_kind[insight.kind] = []
        by_kind[insight.kind].append(insight.statement)
    
    # Get step summaries
    steps = db.query(Step).filter(Step.run_id == run_id).order_by(Step.started_at).all()
    step_summaries = []
    for step in steps:
        step_summaries.append({
            "mode": step.mode_name,
            "stage": step.stage_number,
            "constraints_locked": step.constraints_locked or [],
        })
    
    return {
        "run_id": run_id,
        "title": run.title,
        "status": run.status,
        "current_stage": run.current_stage,
        "total_insights": len(insights),
        "insights_by_kind": by_kind,
        "locked_constraints": run.locked_constraints or [],
        "step_progression": step_summaries,
    }


@router.get("/cross-run/constraints")
def get_all_constraints(
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """Get constraints across all runs for reuse."""
    constraints = db.query(Insight).filter(
        Insight.kind == "constraint"
    ).order_by(Insight.created_at.desc()).limit(limit).all()
    
    return {
        "count": len(constraints),
        "constraints": [
            {
                "insight_id": c.insight_id,
                "run_id": c.run_id,
                "statement": c.statement,
                "created_at": c.created_at.isoformat(),
            }
            for c in constraints
        ],
    }


@router.get("/cross-run/decisions")
def get_all_decisions(
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """Get decisions across all runs."""
    decisions = db.query(Insight).filter(
        Insight.kind == "decision"
    ).order_by(Insight.created_at.desc()).limit(limit).all()
    
    return {
        "count": len(decisions),
        "decisions": [
            {
                "insight_id": d.insight_id,
                "run_id": d.run_id,
                "statement": d.statement,
                "confidence": d.confidence,
                "created_at": d.created_at.isoformat(),
            }
            for d in decisions
        ],
    }

