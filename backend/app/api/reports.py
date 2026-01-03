"""API endpoints for Report generation and management."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
import uuid
from datetime import datetime

from app.database import get_db
from app.storage.models import Run, Step, Artifact, Insight, Decision, Report, ReportTemplate
from app.config import settings

router = APIRouter()


# Built-in report templates
BUILTIN_TEMPLATES = [
    {
        "template_id": "board-memo",
        "name": "Board Memo",
        "description": "Executive summary for board meetings - strategic overview with key decisions and risks",
        "sections": [
            {"name": "Executive Summary", "insight_kinds": ["decision", "constraint"], "prompt": "Summarize the key strategic direction"},
            {"name": "Key Decisions Made", "insight_kinds": ["decision"], "prompt": "List major decisions with rationale"},
            {"name": "Critical Assumptions", "insight_kinds": ["hypothesis"], "prompt": "List key assumptions underlying the strategy"},
            {"name": "Risks & Mitigations", "insight_kinds": ["risk"], "prompt": "Outline major risks and mitigation plans"},
            {"name": "Open Questions", "insight_kinds": ["unknown"], "prompt": "List unresolved questions requiring board input"},
        ],
        "filters": {"min_confidence": 0.5},
        "output_format": "markdown",
    },
    {
        "template_id": "prd",
        "name": "Product Requirements Document",
        "description": "Detailed product spec with user stories, requirements, and technical constraints",
        "sections": [
            {"name": "Problem Statement", "insight_kinds": ["constraint"], "prompt": "Define the problem being solved"},
            {"name": "Goals & Success Metrics", "insight_kinds": ["decision"], "prompt": "List measurable goals"},
            {"name": "User Stories", "insight_kinds": ["hypothesis"], "prompt": "Define user needs and scenarios"},
            {"name": "Requirements", "insight_kinds": ["constraint", "decision"], "prompt": "List functional and non-functional requirements"},
            {"name": "Technical Constraints", "insight_kinds": ["constraint"], "prompt": "Document technical limitations"},
            {"name": "Open Issues", "insight_kinds": ["unknown", "risk"], "prompt": "List unresolved issues"},
        ],
        "filters": {},
        "output_format": "markdown",
    },
    {
        "template_id": "decision-brief",
        "name": "Decision Brief",
        "description": "Focused document for a specific decision with options analysis",
        "sections": [
            {"name": "Decision Required", "insight_kinds": ["decision"], "prompt": "State the decision clearly"},
            {"name": "Context", "insight_kinds": ["constraint", "hypothesis"], "prompt": "Provide relevant background"},
            {"name": "Options Considered", "insight_kinds": ["hypothesis"], "prompt": "List alternatives evaluated"},
            {"name": "Recommendation", "insight_kinds": ["decision"], "prompt": "State the recommended choice"},
            {"name": "Rationale", "insight_kinds": ["hypothesis", "constraint"], "prompt": "Explain why this is recommended"},
            {"name": "Risks", "insight_kinds": ["risk"], "prompt": "Note key risks of this decision"},
        ],
        "filters": {"insight_kinds": ["decision"]},
        "output_format": "markdown",
    },
    {
        "template_id": "system-design",
        "name": "System Design Document",
        "description": "Technical architecture document with components and interfaces",
        "sections": [
            {"name": "Overview", "insight_kinds": ["decision"], "prompt": "High-level system description"},
            {"name": "Architecture", "insight_kinds": ["decision", "constraint"], "prompt": "Component diagram and relationships"},
            {"name": "Key Components", "insight_kinds": ["decision"], "prompt": "Detailed component descriptions"},
            {"name": "Data Model", "insight_kinds": ["constraint"], "prompt": "Core data structures"},
            {"name": "APIs & Interfaces", "insight_kinds": ["constraint"], "prompt": "Interface definitions"},
            {"name": "Technical Decisions", "insight_kinds": ["decision"], "prompt": "Key technical choices made"},
            {"name": "Trade-offs", "insight_kinds": ["hypothesis", "risk"], "prompt": "Acknowledged trade-offs"},
        ],
        "filters": {},
        "output_format": "markdown",
    },
]


class GenerateReportRequest(BaseModel):
    """Request to generate a report."""
    run_id: str
    template_id: str
    title: Optional[str] = None
    include_artifact_ids: Optional[list[str]] = None  # Specific artifacts to include
    include_insight_ids: Optional[list[str]] = None   # Specific insights to include
    custom_filters: Optional[dict] = None


class CreateTemplateRequest(BaseModel):
    """Request to create a custom template."""
    name: str
    description: str
    sections: list[dict]
    filters: Optional[dict] = None
    output_format: str = "markdown"


@router.get("/templates")
def list_templates(
    db: Session = Depends(get_db),
):
    """
    List all available report templates.
    
    Includes both built-in and user-created templates.
    """
    # Get built-in templates
    templates = [
        {
            "template_id": t["template_id"],
            "name": t["name"],
            "description": t["description"],
            "section_count": len(t["sections"]),
            "is_builtin": True,
        }
        for t in BUILTIN_TEMPLATES
    ]
    
    # Get user-created templates
    user_templates = db.query(ReportTemplate).filter(ReportTemplate.is_builtin == False).all()
    for t in user_templates:
        templates.append({
            "template_id": t.template_id,
            "name": t.name,
            "description": t.description,
            "section_count": len(t.sections or []),
            "is_builtin": False,
        })
    
    return {
        "count": len(templates),
        "templates": templates,
    }


@router.get("/templates/{template_id}")
def get_template(
    template_id: str,
    db: Session = Depends(get_db),
):
    """Get details of a specific template."""
    # Check built-in templates
    for t in BUILTIN_TEMPLATES:
        if t["template_id"] == template_id:
            return {**t, "is_builtin": True}
    
    # Check user templates
    template = db.query(ReportTemplate).filter(ReportTemplate.template_id == template_id).first()
    if template:
        return {
            "template_id": template.template_id,
            "name": template.name,
            "description": template.description,
            "sections": template.sections,
            "filters": template.filters,
            "output_format": template.output_format,
            "is_builtin": False,
        }
    
    raise HTTPException(status_code=404, detail=f"Template {template_id} not found")


@router.post("/templates")
def create_template(
    request: CreateTemplateRequest,
    db: Session = Depends(get_db),
):
    """Create a custom report template."""
    template = ReportTemplate(
        template_id=f"T-{uuid.uuid4().hex[:12]}",
        name=request.name,
        description=request.description,
        sections=request.sections,
        filters=request.filters or {},
        output_format=request.output_format,
        is_builtin=False,
    )
    
    db.add(template)
    db.commit()
    db.refresh(template)
    
    return {
        "template_id": template.template_id,
        "name": template.name,
        "message": "Template created successfully",
    }


@router.post("/generate")
def generate_report(
    request: GenerateReportRequest,
    db: Session = Depends(get_db),
):
    """
    Generate a report from a template and run data.
    
    Uses LLM to compose sections based on insights and artifacts.
    """
    # Get run
    run = db.query(Run).filter(Run.run_id == request.run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {request.run_id} not found")
    
    # Get template
    template = None
    for t in BUILTIN_TEMPLATES:
        if t["template_id"] == request.template_id:
            template = t
            break
    
    if not template:
        db_template = db.query(ReportTemplate).filter(
            ReportTemplate.template_id == request.template_id
        ).first()
        if db_template:
            template = {
                "template_id": db_template.template_id,
                "name": db_template.name,
                "sections": db_template.sections,
                "filters": db_template.filters,
            }
    
    if not template:
        raise HTTPException(status_code=404, detail=f"Template {request.template_id} not found")
    
    # Gather insights
    insights_query = db.query(Insight).filter(Insight.run_id == request.run_id)
    
    # Apply filters
    filters = {**(template.get("filters") or {}), **(request.custom_filters or {})}
    if "min_confidence" in filters:
        insights_query = insights_query.filter(Insight.confidence >= filters["min_confidence"])
    if "insight_kinds" in filters:
        insights_query = insights_query.filter(Insight.kind.in_(filters["insight_kinds"]))
    if request.include_insight_ids:
        insights_query = insights_query.filter(Insight.insight_id.in_(request.include_insight_ids))
    
    insights = insights_query.all()
    
    # Group insights by kind
    insights_by_kind = {}
    for insight in insights:
        if insight.kind not in insights_by_kind:
            insights_by_kind[insight.kind] = []
        insights_by_kind[insight.kind].append(insight)
    
    # Get decisions
    decisions = db.query(Decision).filter(Decision.run_id == request.run_id).all()
    
    # Get artifacts
    artifacts_query = db.query(Artifact).filter(Artifact.run_id == request.run_id)
    if request.include_artifact_ids:
        artifacts_query = artifacts_query.filter(Artifact.artifact_id.in_(request.include_artifact_ids))
    artifacts = artifacts_query.all()
    
    # Generate report content
    report_content = _generate_report_content(
        template=template,
        run=run,
        insights_by_kind=insights_by_kind,
        decisions=decisions,
        artifacts=artifacts,
        db=db,
    )
    
    # Save report
    report = Report(
        report_id=f"RPT-{uuid.uuid4().hex[:12]}",
        run_id=request.run_id,
        template_id=request.template_id,
        title=request.title or f"{template['name']} - {run.title}",
        content=report_content,
        artifact_ids=[a.artifact_id for a in artifacts],
        insight_ids=[i.insight_id for i in insights],
        output_format=template.get("output_format", "markdown"),
    )
    
    db.add(report)
    db.commit()
    db.refresh(report)
    
    return {
        "report_id": report.report_id,
        "title": report.title,
        "content": report.content,
        "artifact_count": len(report.artifact_ids),
        "insight_count": len(report.insight_ids),
    }


def _generate_report_content(
    template: dict,
    run: Run,
    insights_by_kind: dict,
    decisions: list,
    artifacts: list,
    db: Session,
) -> str:
    """Generate the report content using LLM."""
    sections = template.get("sections", [])
    
    content_parts = []
    content_parts.append(f"# {template['name']}: {run.title}\n")
    content_parts.append(f"*Generated on {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC*\n")
    content_parts.append(f"*Run ID: {run.run_id}*\n\n")
    content_parts.append("---\n\n")
    
    for section in sections:
        section_name = section["name"]
        insight_kinds = section.get("insight_kinds", [])
        
        # Gather relevant insights for this section
        section_insights = []
        for kind in insight_kinds:
            section_insights.extend(insights_by_kind.get(kind, []))
        
        content_parts.append(f"## {section_name}\n\n")
        
        if not section_insights:
            content_parts.append("*No relevant insights found for this section.*\n\n")
            continue
        
        # Try to generate section with LLM
        try:
            section_content = _generate_section_with_llm(
                section_name=section_name,
                section_prompt=section.get("prompt", ""),
                insights=section_insights,
                decisions=[d for d in decisions if section_name.lower() in ["key decisions", "recommendation", "technical decisions"]],
                context=run.context_dump[:500],
            )
            content_parts.append(section_content)
        except Exception as e:
            # Fallback to simple listing
            content_parts.append(_format_insights_simple(section_insights))
        
        content_parts.append("\n\n")
    
    # Add sources section
    content_parts.append("## Sources\n\n")
    content_parts.append("### Insights Referenced\n\n")
    for kind, insights in insights_by_kind.items():
        if insights:
            content_parts.append(f"**{kind.title()}s:** {len(insights)}\n")
    
    content_parts.append("\n### Artifacts\n\n")
    for artifact in artifacts[:10]:  # Limit to 10
        content_parts.append(f"- {artifact.file_name} ({artifact.artifact_type})\n")
    
    return "".join(content_parts)


def _generate_section_with_llm(
    section_name: str,
    section_prompt: str,
    insights: list,
    decisions: list,
    context: str,
) -> str:
    """Generate a section using the LLM."""
    from openai import OpenAI
    
    client = OpenAI(api_key=settings.openai_api_key)
    
    # Build context from insights
    insights_text = "\n".join([
        f"- [{i.kind}] {i.statement} (confidence: {i.confidence})"
        for i in insights[:20]  # Limit for token management
    ])
    
    decisions_text = "\n".join([
        f"- {d.title}: {d.chosen_option}"
        for d in decisions[:5]
    ]) if decisions else "No explicit decisions"
    
    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {
                "role": "system",
                "content": f"""You are writing a section of a business report.
Section: {section_name}
Task: {section_prompt}

Write clear, professional prose. Use bullet points where appropriate.
Do not add headers (the section header is already added).
Be concise but thorough."""
            },
            {
                "role": "user",
                "content": f"""Context: {context}

Key insights:
{insights_text}

Decisions made:
{decisions_text}

Write the "{section_name}" section:"""
            },
        ],
        temperature=0.3,
        max_tokens=1024,
    )
    
    return response.choices[0].message.content or ""


def _format_insights_simple(insights: list) -> str:
    """Format insights as a simple bullet list."""
    lines = []
    for insight in insights[:15]:
        conf_str = f" ({insight.confidence*100:.0f}% confidence)" if insight.confidence < 0.9 else ""
        lines.append(f"- {insight.statement}{conf_str}")
    return "\n".join(lines)


@router.get("/{report_id}")
def get_report(
    report_id: str,
    db: Session = Depends(get_db),
):
    """Get a generated report by ID."""
    report = db.query(Report).filter(Report.report_id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")
    
    return {
        "report_id": report.report_id,
        "run_id": report.run_id,
        "template_id": report.template_id,
        "title": report.title,
        "content": report.content,
        "artifact_ids": report.artifact_ids,
        "insight_ids": report.insight_ids,
        "output_format": report.output_format,
        "created_at": report.created_at.isoformat(),
    }


@router.get("/run/{run_id}")
def list_run_reports(
    run_id: str,
    db: Session = Depends(get_db),
):
    """List all reports generated for a run."""
    reports = db.query(Report).filter(Report.run_id == run_id).order_by(Report.created_at.desc()).all()
    
    return {
        "run_id": run_id,
        "count": len(reports),
        "reports": [
            {
                "report_id": r.report_id,
                "title": r.title,
                "template_id": r.template_id,
                "created_at": r.created_at.isoformat(),
            }
            for r in reports
        ],
    }


@router.delete("/{report_id}")
def delete_report(
    report_id: str,
    db: Session = Depends(get_db),
):
    """Delete a report."""
    report = db.query(Report).filter(Report.report_id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")
    
    db.delete(report)
    db.commit()
    
    return {"message": f"Report {report_id} deleted"}



