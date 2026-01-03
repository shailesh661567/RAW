"""Artifact storage - file-based storage for run outputs."""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Optional
import uuid

from app.config import settings


class ArtifactStore:
    """Manages file-based artifact storage."""
    
    def __init__(self, runs_dir: Optional[Path] = None):
        self.runs_dir = runs_dir or settings.runs_dir
        self.runs_dir.mkdir(parents=True, exist_ok=True)
    
    def get_run_dir(self, run_id: str) -> Path:
        """Get the directory for a specific run."""
        run_dir = self.runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir
    
    def write_artifact(
        self,
        run_id: str,
        step_id: str,
        artifact_type: str,
        content: str | dict,
        file_name: Optional[str] = None,
    ) -> dict:
        """
        Write an artifact to the filesystem.
        
        Returns dict with artifact metadata:
        {artifact_id, file_path, file_name, sha256, artifact_type}
        """
        run_dir = self.get_run_dir(run_id)
        step_dir = run_dir / step_id
        step_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate artifact ID
        artifact_id = f"A-{uuid.uuid4().hex[:12]}"
        
        # Determine file extension and content
        if isinstance(content, dict):
            extension = ".json"
            content_str = json.dumps(content, indent=2, default=str)
        else:
            extension = ".md"
            content_str = content
        
        # Generate filename
        if file_name is None:
            timestamp = datetime.utcnow().strftime("%H%M%S")
            file_name = f"{artifact_type}_{timestamp}{extension}"
        
        # Write file
        file_path = step_dir / file_name
        file_path.write_text(content_str, encoding="utf-8")
        
        # Calculate hash
        sha256 = hashlib.sha256(content_str.encode()).hexdigest()
        
        # Relative path from runs dir
        relative_path = str(file_path.relative_to(self.runs_dir))
        
        return {
            "artifact_id": artifact_id,
            "file_path": relative_path,
            "file_name": file_name,
            "sha256": sha256,
            "artifact_type": artifact_type,
        }
    
    def read_artifact(self, run_id: str, relative_path: str) -> str:
        """Read an artifact's content."""
        full_path = self.runs_dir / relative_path
        if not full_path.exists():
            raise FileNotFoundError(f"Artifact not found: {relative_path}")
        return full_path.read_text(encoding="utf-8")
    
    def write_manifest(self, run_id: str, manifest: dict) -> None:
        """Write the run manifest."""
        run_dir = self.get_run_dir(run_id)
        manifest_path = run_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2, default=str),
            encoding="utf-8"
        )
    
    def read_manifest(self, run_id: str) -> dict:
        """Read the run manifest."""
        manifest_path = self.runs_dir / run_id / "manifest.json"
        if not manifest_path.exists():
            return {}
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    
    def write_report(
        self,
        run_id: str,
        step_id: str,
        mode_name: str,
        output_data: dict,
        raw_response: str,
    ) -> dict:
        """
        Generate and write a human-readable report for a step.
        
        Returns artifact metadata.
        """
        # Build markdown report
        report_lines = [
            f"# {mode_name} Report",
            f"",
            f"**Run ID:** {run_id}",
            f"**Step ID:** {step_id}",
            f"**Generated:** {datetime.utcnow().isoformat()}",
            f"",
            "---",
            "",
        ]
        
        # Add structured output sections
        if output_data:
            for key, value in output_data.items():
                section_title = key.replace("_", " ").title()
                report_lines.append(f"## {section_title}")
                report_lines.append("")
                
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict):
                            for k, v in item.items():
                                report_lines.append(f"- **{k}:** {v}")
                            report_lines.append("")
                        else:
                            report_lines.append(f"- {item}")
                    report_lines.append("")
                elif isinstance(value, dict):
                    for k, v in value.items():
                        report_lines.append(f"- **{k}:** {v}")
                    report_lines.append("")
                else:
                    report_lines.append(str(value))
                    report_lines.append("")
        
        # Add raw response section
        report_lines.extend([
            "---",
            "",
            "## Raw Response",
            "",
            "```",
            raw_response,
            "```",
        ])
        
        report_content = "\n".join(report_lines)
        
        return self.write_artifact(
            run_id=run_id,
            step_id=step_id,
            artifact_type="report",
            content=report_content,
            file_name=f"{mode_name.lower().replace(' ', '_')}_report.md",
        )
    
    def write_handoff(
        self,
        run_id: str,
        step_id: str,
        mode_name: str,
        key_findings: list[str],
        constraints_locked: list[str],
        decisions_made: list[str],
        open_questions: list[str],
        next_mode: Optional[str] = None,
    ) -> dict:
        """
        Write a handoff document for cross-mode memory.
        
        Returns artifact metadata.
        """
        handoff_lines = [
            f"# Handoff: {mode_name}",
            "",
            f"**Step ID:** {step_id}",
            f"**Generated:** {datetime.utcnow().isoformat()}",
            "",
            "---",
            "",
            "## Key Findings",
            "",
        ]
        
        for finding in key_findings:
            handoff_lines.append(f"- {finding}")
        
        handoff_lines.extend([
            "",
            "## Hard Constraints (Locked)",
            "",
        ])
        
        for constraint in constraints_locked:
            handoff_lines.append(f"- {constraint}")
        
        handoff_lines.extend([
            "",
            "## Decisions Made",
            "",
        ])
        
        for decision in decisions_made:
            handoff_lines.append(f"- {decision}")
        
        handoff_lines.extend([
            "",
            "## Open Questions",
            "",
        ])
        
        for question in open_questions:
            handoff_lines.append(f"- {question}")
        
        if next_mode:
            handoff_lines.extend([
                "",
                "## Recommended Next Mode",
                "",
                f"**{next_mode}**",
            ])
        
        handoff_content = "\n".join(handoff_lines)
        
        return self.write_artifact(
            run_id=run_id,
            step_id=step_id,
            artifact_type="handoff",
            content=handoff_content,
            file_name="handoff.md",
        )



