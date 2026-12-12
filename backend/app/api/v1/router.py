from fastapi import APIRouter

from app.api.v1 import (
    agent,
    analysis,
    assistant,
    auth,
    circuits,
    eee,
    faults,
    reports,
    simulation,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(circuits.router)
api_router.include_router(simulation.router)
api_router.include_router(faults.router)
api_router.include_router(analysis.router)
api_router.include_router(reports.router)
api_router.include_router(agent.router)
api_router.include_router(assistant.router)
api_router.include_router(eee.router)
