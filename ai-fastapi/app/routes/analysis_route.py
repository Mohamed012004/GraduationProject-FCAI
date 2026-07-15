"""Thin route layer for performance analysis endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.analysis import UserAnalysisCreate, UserAnalysisRead
from app.services import analysis_service as svc

router = APIRouter(prefix="/analysis", tags=["Analysis"])


@router.post("/CreateAnalysis", response_model=UserAnalysisRead)
async def create_analysis(
    data: UserAnalysisCreate,
    db: AsyncSession = Depends(get_db),
):
    return await svc.create_analysis(data, db)


@router.get(
    "/user_id/{user_id}/analysis_id/{analysis_id}",
    response_model=UserAnalysisRead,
)
async def get_analysis(
    user_id: str,
    analysis_id: int,
    db: AsyncSession = Depends(get_db),
):
    return await svc.get_analysis(user_id, analysis_id, db)


@router.get(
    "/user_id/{user_id}/all_analysis",
    response_model=list[UserAnalysisCreate],
)
async def list_analyses(
    user_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1),
    db: AsyncSession = Depends(get_db),
):
    return await svc.list_analyses(user_id, page, page_size, db)


@router.delete(
    "/user_id/{user_id}/analysis_id/{analysis_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_analysis(
    user_id: str,
    analysis_id: int,
    db: AsyncSession = Depends(get_db),
):
    await svc.delete_analysis(user_id, analysis_id, db)
    return None
