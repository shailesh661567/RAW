"""Main FastAPI application for Cognitive OS."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.api import api_router
from app.modes.registry import ModeRegistry


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    print("Starting Cognitive OS...")
    init_db()
    ModeRegistry.initialize()
    print(f"Loaded {len(ModeRegistry.get_mode_names())} modes")
    yield
    # Shutdown
    print("Shutting down Cognitive OS...")


app = FastAPI(
    title="Cognitive OS",
    description="""
    A multi-mode AI reasoning system with 12 specialized cognitive modes.
    
    ## Features
    - 12 specialized reasoning modes (Critical MET, Strategic Operator, Product Strategy, etc.)
    - Automated mode routing based on objectives
    - Single-mode isolation with constraint propagation
    - Insight extraction and provenance tracking
    - Knowledge querying across pipeline runs
    
    ## Quick Start
    1. Create a run with POST /api/v1/runs/
    2. Execute steps with POST /api/v1/runs/{run_id}/execute
    3. Query insights with GET /api/v1/insights/run/{run_id}
    """,
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/")
def root():
    """Root endpoint with system info."""
    return {
        "name": "Cognitive OS",
        "version": "0.1.0",
        "modes_available": len(ModeRegistry.get_mode_names()),
        "api_docs": "/docs",
        "openapi": "/openapi.json",
    }


@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "database": "connected",
        "modes_loaded": len(ModeRegistry.get_mode_names()),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )



