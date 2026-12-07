from fastapi import APIRouter

router = APIRouter(tags=["Health"])


@router.get("/")
async def root() -> dict[str, str]:
    return {"message": "Service Monitor API"}


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
