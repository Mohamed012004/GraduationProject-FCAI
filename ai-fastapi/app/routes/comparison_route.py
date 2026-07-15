"""Thin route layer for comparison endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.comparison import UserComparisonCreate, UserComparisonRead
from app.services import comparison_service as svc

router = APIRouter(prefix="/comparison", tags=["Comparison"])


@router.post("/CreateComparison", response_model=UserComparisonRead)
async def create_comparison(
    data: UserComparisonCreate,
    db: AsyncSession = Depends(get_db),
):
    return await svc.create_comparison(data, db)


@router.get(
    "/user_id/{user_id}/comparison_id/{comparison_id}",
    response_model=UserComparisonRead,
)
async def get_comparison(
    user_id: str,
    comparison_id: int,
    db: AsyncSession = Depends(get_db),
):
    return await svc.get_comparison(user_id, comparison_id, db)


@router.get(
    "/user_id/{user_id}/all_comparisons",
    response_model=list[UserComparisonCreate],
)
async def list_comparisons(
    user_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    return await svc.list_comparisons(user_id, page, page_size, db)


@router.delete(
    "/user_id/{user_id}/comparison_id/{comparison_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_comparison(
    user_id: str,
    comparison_id: int,
    db: AsyncSession = Depends(get_db),
):
    await svc.delete_comparison(user_id, comparison_id, db)
    return None
