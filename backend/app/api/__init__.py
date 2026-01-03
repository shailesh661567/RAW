"""API endpoints for Cognitive OS."""

from fastapi import APIRouter

from app.api import runs, modes, insights, query, graph, ledger, reports, state, analytics

api_router = APIRouter()

api_router.include_router(runs.router, prefix="/runs", tags=["runs"])
api_router.include_router(modes.router, prefix="/modes", tags=["modes"])
api_router.include_router(insights.router, prefix="/insights", tags=["insights"])
api_router.include_router(query.router, prefix="/query", tags=["query"])
api_router.include_router(graph.router, prefix="/graph", tags=["graph"])
api_router.include_router(ledger.router, prefix="/ledger", tags=["ledger"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(state.router, prefix="/state", tags=["state"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])

