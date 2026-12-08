"""Assemble the Teams API under /teams."""
from fastapi import APIRouter

from app.routers.teams_core import router as teams_core_router

router = APIRouter(tags=["teams"])
router.include_router(teams_core_router, prefix="/teams")
