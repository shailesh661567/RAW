"""SQLAlchemy models for Cognitive OS."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, Text, JSON, Float, Integer, ForeignKey, DateTime, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Run(Base):
    """A pipeline run - one complete execution on a topic."""
    
    __tablename__ = "runs"
    
    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # User input (Step 0)
    title: Mapped[str] = mapped_column(String(256))
    context_dump: Mapped[str] = mapped_column(Text)
    objective: Mapped[list] = mapped_column(JSON)  # List of objectives
    risk_profile: Mapped[dict] = mapped_column(JSON)  # {stakes: [...], failure_definition: "..."}
    
    # State
    status: Mapped[str] = mapped_column(String(32), default="pending")  # pending, running, completed, failed
    current_stage: Mapped[int] = mapped_column(Integer, default=1)
    locked_constraints: Mapped[list] = mapped_column(JSON, default=list)
    
    # Relationships
    steps: Mapped[list["Step"]] = relationship("Step", back_populates="run", cascade="all, delete-orphan")
    artifacts: Mapped[list["Artifact"]] = relationship("Artifact", back_populates="run", cascade="all, delete-orphan")
    insights: Mapped[list["Insight"]] = relationship("Insight", back_populates="run", cascade="all, delete-orphan")
    edges: Mapped[list["Edge"]] = relationship("Edge", back_populates="run", cascade="all, delete-orphan")
    decisions: Mapped[list["Decision"]] = relationship("Decision", back_populates="run", cascade="all, delete-orphan")
    reports: Mapped[list["Report"]] = relationship("Report", back_populates="run", cascade="all, delete-orphan")
    state: Mapped[Optional["RunState"]] = relationship("RunState", back_populates="run", uselist=False, cascade="all, delete-orphan")
    events: Mapped[list["Event"]] = relationship("Event", back_populates="run", cascade="all, delete-orphan")
    tripwires: Mapped[list["Tripwire"]] = relationship("Tripwire", back_populates="run", cascade="all, delete-orphan")


class Step(Base):
    """A single mode execution within a run."""
    
    __tablename__ = "steps"
    
    step_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"))
    
    # Execution info
    stage_number: Mapped[int] = mapped_column(Integer)
    mode_name: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Input/Output
    input_context: Mapped[dict] = mapped_column(JSON)  # Context passed to this mode
    output_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # Structured output
    raw_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Raw LLM response
    
    # State
    status: Mapped[str] = mapped_column(String(32), default="pending")  # pending, running, completed, failed
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Constraints locked by this step
    constraints_locked: Mapped[list] = mapped_column(JSON, default=list)
    
    # Orchestrator Reflection (NEW)
    reflection_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # What orchestrator learned from this step
    
    # Relationships
    run: Mapped["Run"] = relationship("Run", back_populates="steps")
    artifacts: Mapped[list["Artifact"]] = relationship("Artifact", back_populates="step", cascade="all, delete-orphan")
    insights: Mapped[list["Insight"]] = relationship("Insight", back_populates="step", cascade="all, delete-orphan")


class Artifact(Base):
    """A document or file produced during a run."""
    
    __tablename__ = "artifacts"
    
    artifact_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"))
    step_id: Mapped[str] = mapped_column(String(64), ForeignKey("steps.step_id"))
    
    # File info
    artifact_type: Mapped[str] = mapped_column(String(32))  # report, output_json, handoff, summary
    file_path: Mapped[str] = mapped_column(String(512))  # Relative path within run directory
    file_name: Mapped[str] = mapped_column(String(256))
    sha256: Mapped[str] = mapped_column(String(64))
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    extra_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    
    # Relationships
    run: Mapped["Run"] = relationship("Run", back_populates="artifacts")
    step: Mapped["Step"] = relationship("Step", back_populates="artifacts")
    chunks: Mapped[list["Chunk"]] = relationship("Chunk", back_populates="artifact", cascade="all, delete-orphan")


class Insight(Base):
    """An atomic insight extracted from mode outputs."""
    
    __tablename__ = "insights"
    
    insight_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"))
    step_id: Mapped[str] = mapped_column(String(64), ForeignKey("steps.step_id"))
    
    # Content
    kind: Mapped[str] = mapped_column(String(32))  # decision, constraint, hypothesis, risk, unknown, action
    statement: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0.8)
    
    # Ledger workflow fields
    status: Mapped[str] = mapped_column(String(32), default="proposed")  # proposed, accepted, superseded
    impact: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # What this insight changes
    user_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # User override
    superseded_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # Link to newer insight
    
    # Metadata
    tags: Mapped[list] = mapped_column(JSON, default=list)
    source_section: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)  # Which part of output
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    run: Mapped["Run"] = relationship("Run", back_populates="insights")
    step: Mapped["Step"] = relationship("Step", back_populates="insights")
    evidence_items: Mapped[list["Evidence"]] = relationship("Evidence", back_populates="insight", cascade="all, delete-orphan")


class Edge(Base):
    """A relationship between insights, artifacts, or other entities."""
    
    __tablename__ = "edges"
    
    edge_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"))
    
    # Connection
    from_type: Mapped[str] = mapped_column(String(32))  # insight, artifact, step, constraint
    from_id: Mapped[str] = mapped_column(String(64))
    to_type: Mapped[str] = mapped_column(String(32))
    to_id: Mapped[str] = mapped_column(String(64))
    
    # Relationship type
    relation_type: Mapped[str] = mapped_column(String(32))  # supports, contradicts, derived_from, depends_on, blocks, resolves
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    extra_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    
    # Relationships
    run: Mapped["Run"] = relationship("Run", back_populates="edges")


class Chunk(Base):
    """A chunk of an artifact for vector search."""
    
    __tablename__ = "chunks"
    
    chunk_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    artifact_id: Mapped[str] = mapped_column(String(64), ForeignKey("artifacts.artifact_id"))
    
    # Content
    ordinal: Mapped[int] = mapped_column(Integer)  # Position in artifact
    content: Mapped[str] = mapped_column(Text)
    
    # Vector (stored in ChromaDB, but we keep reference here)
    embedding_stored: Mapped[bool] = mapped_column(default=False)
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    artifact: Mapped["Artifact"] = relationship("Artifact", back_populates="chunks")


class Evidence(Base):
    """Links an insight to a specific span in an artifact."""
    
    __tablename__ = "evidence"
    
    evidence_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    insight_id: Mapped[str] = mapped_column(String(64), ForeignKey("insights.insight_id"))
    artifact_id: Mapped[str] = mapped_column(String(64), ForeignKey("artifacts.artifact_id"))
    
    # Span location in artifact
    start_char: Mapped[int] = mapped_column(Integer, default=0)
    end_char: Mapped[int] = mapped_column(Integer, default=0)
    excerpt: Mapped[str] = mapped_column(Text)  # The actual text excerpt
    
    # Metadata
    relevance_score: Mapped[float] = mapped_column(Float, default=1.0)  # How relevant is this evidence
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    insight: Mapped["Insight"] = relationship("Insight", back_populates="evidence_items")
    artifact: Mapped["Artifact"] = relationship("Artifact")


class Decision(Base):
    """A formal decision record with chosen option and rationale."""
    
    __tablename__ = "decisions"
    
    decision_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"))
    step_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("steps.step_id"), nullable=True)
    
    # Decision content
    title: Mapped[str] = mapped_column(String(256))
    question: Mapped[str] = mapped_column(Text)  # What was being decided
    chosen_option: Mapped[str] = mapped_column(Text)  # The chosen path
    alternatives: Mapped[list] = mapped_column(JSON, default=list)  # Other options considered
    rationale: Mapped[str] = mapped_column(Text)  # Why this was chosen
    
    # Links to supporting insights
    linked_insight_ids: Mapped[list] = mapped_column(JSON, default=list)
    
    # EV Math (for Decision Room)
    ev_analysis: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # {option: {probability, value, ev}}
    regret_analysis: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # Regret minimization notes
    
    # Status
    status: Mapped[str] = mapped_column(String(32), default="active")  # active, revised, superseded
    confidence: Mapped[float] = mapped_column(Float, default=0.8)
    locked: Mapped[bool] = mapped_column(default=False)
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    locked_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # step_id or user
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    run: Mapped["Run"] = relationship("Run", back_populates="decisions")
    tripwires: Mapped[list["Tripwire"]] = relationship("Tripwire", back_populates="decision", cascade="all, delete-orphan")


class ReportTemplate(Base):
    """A reusable template for generating reports."""
    
    __tablename__ = "report_templates"
    
    template_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    
    # Template definition
    name: Mapped[str] = mapped_column(String(128))  # e.g., "Board Memo", "PRD", "Decision Brief"
    description: Mapped[str] = mapped_column(Text)
    
    # Structure
    sections: Mapped[list] = mapped_column(JSON, default=list)  # [{name, insight_kinds, artifact_types, prompt}]
    filters: Mapped[dict] = mapped_column(JSON, default=dict)  # Default filters for content selection
    
    # Output settings
    output_format: Mapped[str] = mapped_column(String(32), default="markdown")  # markdown, html, json
    
    # Metadata
    is_builtin: Mapped[bool] = mapped_column(default=False)  # System-provided vs user-created
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Report(Base):
    """A generated report from a template and run data."""
    
    __tablename__ = "reports"
    
    report_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"))
    template_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("report_templates.template_id"), nullable=True)
    
    # Report content
    title: Mapped[str] = mapped_column(String(256))
    content: Mapped[str] = mapped_column(Text)  # The generated report content
    
    # Source tracking
    artifact_ids: Mapped[list] = mapped_column(JSON, default=list)  # Artifacts included
    insight_ids: Mapped[list] = mapped_column(JSON, default=list)  # Insights included
    
    # Output format
    output_format: Mapped[str] = mapped_column(String(32), default="markdown")
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    run: Mapped["Run"] = relationship("Run", back_populates="reports")


class RunState(Base):
    """
    The continuously updated state of understanding for a run.
    
    This is the "brain" of Insight OS - tracking what we know,
    what we need to know, and what decisions are pending.
    """
    
    __tablename__ = "run_states"
    
    state_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"), unique=True)
    
    # Problem Understanding
    current_problem_statement: Mapped[str] = mapped_column(Text, default="")
    problem_clarity_score: Mapped[float] = mapped_column(Float, default=0.0)  # 0-1
    
    # Binding Constraints [{statement, source_insight_id, locked_at, confidence}]
    binding_constraints: Mapped[list] = mapped_column(JSON, default=list)
    
    # Open Questions ranked by VOI [{question, voi_score, blocking_decisions, source_step_id, kind}]
    open_questions: Mapped[list] = mapped_column(JSON, default=list)
    
    # Decision Queue [{question, urgency, options, dependencies, blocking}]
    decision_queue: Mapped[list] = mapped_column(JSON, default=list)
    
    # Artifact Inventory {artifact_id: {stale, last_validated, depends_on_insights}}
    artifact_staleness: Mapped[dict] = mapped_column(JSON, default=dict)
    
    # Deliverables Status {deliverable_name: "pending"|"draft"|"final"}
    deliverables_status: Mapped[dict] = mapped_column(JSON, default=dict)
    
    # Termination Tracking
    termination_ready: Mapped[bool] = mapped_column(default=False)
    termination_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Uncertainty Tracking for VOI [{mode, timestamp, uncertainty_before, uncertainty_after, delta}]
    uncertainty_log: Mapped[list] = mapped_column(JSON, default=list)
    
    # Key Findings summary (for quick context)
    key_findings: Mapped[list] = mapped_column(JSON, default=list)
    
    # Unknown Unknowns flagged
    unknown_unknowns: Mapped[list] = mapped_column(JSON, default=list)
    
    # Orchestrator Reflection Data (NEW)
    goal_progress: Mapped[float] = mapped_column(Float, default=0.0)  # 0-100% progress toward goal
    resolved_questions: Mapped[list] = mapped_column(JSON, default=list)  # Questions that were answered
    last_reflection: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # Most recent reflection
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    version: Mapped[int] = mapped_column(Integer, default=1)  # For optimistic locking
    
    # Relationship
    run: Mapped["Run"] = relationship("Run", back_populates="state")


class Event(Base):
    """
    Event log for full audit trail.
    
    Every significant action in the system is logged as an event,
    enabling replay, debugging, and provenance tracking.
    """
    
    __tablename__ = "events"
    
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"), index=True)
    
    # Event info
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    # Types: run_created, mode_started, mode_completed, insight_created, 
    #        constraint_locked, decision_made, question_added, question_resolved,
    #        artifact_created, artifact_stale, state_updated, termination_check
    
    # Actor
    actor_type: Mapped[str] = mapped_column(String(32))  # mode, user, system
    actor_id: Mapped[str] = mapped_column(String(64))  # mode_name or user_id or "orchestrator"
    
    # Payload (event-specific data)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    
    # Optional references
    step_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    insight_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    decision_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    
    # For linking related events
    parent_event_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    
    # Relationship
    run: Mapped["Run"] = relationship("Run", back_populates="events")


class Tripwire(Base):
    """
    Tripwire for decision monitoring.
    
    Defines conditions that, if met, should trigger re-evaluation
    of a decision. "What would change this decision?"
    """
    
    __tablename__ = "tripwires"
    
    tripwire_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    decision_id: Mapped[str] = mapped_column(String(64), ForeignKey("decisions.decision_id"))
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"))
    
    # Condition
    condition_type: Mapped[str] = mapped_column(String(32))
    # Types: insight_confidence_drops, assumption_invalidated, new_evidence, 
    #        constraint_violated, deadline_passed, metric_threshold
    
    condition_description: Mapped[str] = mapped_column(Text)  # Human-readable
    
    # Threshold (structured definition)
    threshold: Mapped[dict] = mapped_column(JSON, default=dict)
    # e.g., {"insight_id": "I-xxx", "min_confidence": 0.7}
    # e.g., {"metric": "market_size", "change_percent": 20}
    
    # Linked insights to monitor
    monitored_insight_ids: Mapped[list] = mapped_column(JSON, default=list)
    
    # Status
    status: Mapped[str] = mapped_column(String(32), default="active")  # active, triggered, dismissed
    triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    triggered_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    decision: Mapped["Decision"] = relationship("Decision", back_populates="tripwires")
    run: Mapped["Run"] = relationship("Run", back_populates="tripwires")

