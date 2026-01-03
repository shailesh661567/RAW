"""API endpoints for mode information."""

from fastapi import APIRouter
from app.modes.registry import ModeRegistry, STAGE_DEFINITIONS

router = APIRouter()


@router.get("/")
def list_modes():
    """List all available modes with their metadata."""
    return {
        "modes": ModeRegistry.get_mode_info(),
        "count": len(ModeRegistry.get_mode_names()),
    }


@router.get("/stages")
def list_stages():
    """Get information about pipeline stages."""
    return {
        "stages": [
            {
                "stage_number": num,
                "name": info["name"],
                "description": info["description"],
                "available_modes": info["modes"],
                "expected_output": info["output"],
            }
            for num, info in STAGE_DEFINITIONS.items()
        ]
    }


@router.get("/{mode_name}")
def get_mode_detail(mode_name: str):
    """Get detailed information about a specific mode."""
    mode = ModeRegistry.get_mode(mode_name)
    
    if not mode:
        return {"error": f"Mode '{mode_name}' not found"}
    
    return {
        "name": mode.name,
        "description": mode.description,
        "identity": mode.identity,
        "use_when": mode.use_when,
        "stages": mode.stages,
        "output_sections": mode.output_sections,
        "negative_constraints": mode.negative_constraints,
        "tone": mode.tone,
        "harshness": mode.harshness,
        "creativity_vs_rigor": mode.creativity_vs_rigor,
    }


@router.get("/by-stage/{stage_number}")
def get_modes_for_stage(stage_number: int):
    """Get all modes available for a specific stage."""
    if stage_number not in STAGE_DEFINITIONS:
        return {"error": f"Invalid stage number: {stage_number}"}
    
    stage_info = STAGE_DEFINITIONS[stage_number]
    modes = ModeRegistry.get_modes_for_stage(stage_number)
    
    return {
        "stage_number": stage_number,
        "stage_name": stage_info["name"],
        "stage_description": stage_info["description"],
        "expected_output": stage_info["output"],
        "modes": [
            {
                "name": mode.name,
                "description": mode.description,
                "identity": mode.identity,
            }
            for mode in modes
        ],
    }



