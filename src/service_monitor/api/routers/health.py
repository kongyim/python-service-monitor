import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from service_monitor.api.dependencies import SessionDep

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


@router.get("/")
async def root() -> dict[str, str]:
    return {"message": "Service Monitor API"}


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/live")
async def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/health/ready")
async def readiness(
    session: SessionDep,
) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))

    except SQLAlchemyError as exc:
        logger.warning(
            "Readiness database check failed: %s",
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    return {"status": "ready"}
