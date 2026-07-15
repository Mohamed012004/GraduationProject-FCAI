"""Thin route layer for pricing endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.pricing import UserPricingCreate, UserPricingRead
from app.services import pricing_service as svc

router = APIRouter(prefix="/pricing", tags=["Pricing"])


@router.post("/CreatePricing", response_model=UserPricingRead)
async def create_pricing(
    user_id: Optional[str] = Form(...),
    username: Optional[str] = Form(None),
    model: Optional[str] = Form("desktop"),
    cpu: str = Form(...),
    gpu: str = Form(...),
    storage: str = Form(...),
    memory: str = Form(...),
    screen: Optional[str] = Form(None),
    usage_duration_months: int = Form(ge=0),
    condition: str = Form(min_length=3, max_length=1000),
    image: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
):
    return await svc.create_pricing(
        user_id=user_id,
        username=username,
        model=model,
        cpu=cpu,
        gpu=gpu,
        storage=storage,
        memory=memory,
        screen=screen,
        usage_duration_months=usage_duration_months,
        condition=condition,
        image=image,
        db=db,
    )


@router.get(
    "/user_id/{user_id}/pricing_id/{pricing_id}",
    response_model=UserPricingRead,
)
async def get_pricing(
    user_id: str,
    pricing_id: int,
    db: AsyncSession = Depends(get_db),
):
    return await svc.get_pricing(user_id, pricing_id, db)


@router.get(
    "/user_id/{user_id}/all_pricing",
    response_model=list[UserPricingCreate],
)
async def list_pricings(
    user_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1),
    db: AsyncSession = Depends(get_db),
):
    return await svc.list_pricings(user_id, page, page_size, db)


@router.delete(
    "/user_id/{user_id}/pricing_id/{pricing_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_pricing(
    user_id: str,
    pricing_id: int,
    db: AsyncSession = Depends(get_db),
):
    await svc.delete_pricing(user_id, pricing_id, db)
    return None
