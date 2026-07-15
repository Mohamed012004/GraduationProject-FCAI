"""Business logic for the pricing domain (includes Cloudinary upload)."""

from typing import Optional

import cloudinary
import cloudinary.uploader
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.config import CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET
from app.schemas.pricing import AIPricing, UserPricingCreate, UserPricingRead
from agents.pricing_agent import run_pricing_pipeline

# ── Cloudinary one-time config ──────────────────────────────
cloudinary.config(
    cloud_name=CLOUD_NAME,
    api_key=CLOUDINARY_API_KEY,
    api_secret=CLOUDINARY_API_SECRET,
    secure=True,
)


async def _get_user_or_404(db: AsyncSession, user_id: str) -> models.User:
    result = await db.execute(
        select(models.User).where(models.User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with id {user_id} not found",
        )
    return user


async def upload_image_to_cloudinary(file: UploadFile) -> str:
    """Upload an image to Cloudinary and return the secure URL."""
    try:
        contents = await file.read()
        result = cloudinary.uploader.upload(
            contents,
            folder="device_pricing",
            resource_type="image",
            allowed_formats=["jpg", "jpeg", "png", "gif", "webp"],
            transformation=[
                {"width": 1000, "height": 1000, "crop": "limit"},
                {"quality": "auto:good"},
            ],
        )
        return result.get("secure_url")
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload image to Cloudinary: {e}",
        )


async def create_pricing(
    *,
    user_id: str,
    username: Optional[str],
    model: Optional[str],
    cpu: str,
    gpu: str,
    storage: str,
    memory: str,
    screen: Optional[str],
    usage_duration_months: int,
    condition: str,
    image: Optional[UploadFile],
    db: AsyncSession,
) -> UserPricingRead:
    """Run end-to-end pricing: validate user, upload, AI, persist."""
    user = await _get_user_or_404(db, user_id)

    max_req = (
        await db.execute(
            select(func.max(models.UserPricingModel.user_req_number)).where(
                models.UserPricingModel.user_id == user_id
            )
        )
    ).scalar()
    new_req = (max_req or 0) + 1

    img_url = None
    if image and image.filename:
        img_url = await upload_image_to_cloudinary(image)

    try:
        new_pricing = models.UserPricingModel(
            user_id=user_id,
            user_req_number=new_req,
            model=model,
            cpu=cpu,
            gpu=gpu,
            screen=screen,
            storage=storage,
            memory=memory,
            usage_duration_months=usage_duration_months,
            condition=condition,
            img_url=img_url,
        )
        db.add(new_pricing)
        await db.flush()

        pricing_input = UserPricingCreate(
            user_id=user_id,
            username=username,
            user_req_number=new_req,
            model=model,
            cpu=cpu,
            gpu=gpu,
            screen=screen,
            storage=storage,
            memory=memory,
            usage_duration_months=usage_duration_months,
            condition=condition,
            img_url=img_url,
        )

        ai_pricing = run_pricing_pipeline(pricing_input, image_url=img_url)
        if not ai_pricing:
            raise Exception("AI pricing analysis failed to generate data")

        ai_model = models.AIPricingModel(
            pricing_id=new_pricing.id,
            user_req_number=new_req,
            price=ai_pricing.price,
            market_status=ai_pricing.market_status,
            deprecation=ai_pricing.deprecation,
            cpu_score=ai_pricing.cpu_score,
            gpu_score=ai_pricing.gpu_score,
            ram_score=ai_pricing.ram_score,
            storage_score=ai_pricing.storage_score,
            pricing_result=ai_pricing.pricing_result,
        )
        db.add(ai_model)
        await db.commit()
        await db.refresh(new_pricing)
        await db.refresh(ai_model)

    except Exception as e:
        await db.rollback()
        print(f"DEBUG ERROR: {e}")
        raise HTTPException(status_code=500, detail=f"Transaction failed: {e}")

    return UserPricingRead(
        user_id=user_id,
        username=username,
        user_req_number=new_req,
        model=new_pricing.model,
        cpu=new_pricing.cpu,
        gpu=new_pricing.gpu,
        screen=new_pricing.screen,
        storage=new_pricing.storage,
        memory=new_pricing.memory,
        usage_duration_months=new_pricing.usage_duration_months,
        condition=new_pricing.condition,
        img_url=new_pricing.img_url,
        created_at=new_pricing.created_at,
        ai_pricing=AIPricing(
            price=ai_model.price,
            market_status=ai_model.market_status,
            deprecation=ai_model.deprecation,
            cpu_score=ai_model.cpu_score,
            gpu_score=ai_model.gpu_score,
            ram_score=ai_model.ram_score,
            storage_score=ai_model.storage_score,
            pricing_result=ai_model.pricing_result,
        ),
    )


async def get_pricing(
    user_id: str, pricing_id: int, db: AsyncSession
) -> UserPricingRead:
    user = await _get_user_or_404(db, user_id)

    result = await db.execute(
        select(models.UserPricingModel)
        .where(models.UserPricingModel.user_id == user_id)
        .where(models.UserPricingModel.user_req_number == pricing_id)
        .options(selectinload(models.UserPricingModel.ai_pricing))
    )
    pricing = result.scalar_one_or_none()
    if not pricing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pricing {pricing_id} for user {user_id} not found",
        )

    ai = pricing.ai_pricing
    ai_data = ai_pricing = AIPricing(
        price=ai.price,
        market_status=ai.market_status,
        deprecation=ai.deprecation,
        cpu_score=ai.cpu_score,
        gpu_score=ai.gpu_score,
        ram_score=ai.ram_score,
        storage_score=ai.storage_score,
        pricing_result=ai.pricing_result,
    ) if ai else None

    return UserPricingRead(
        user_id=user_id,
        username=user.username,
        user_req_number=pricing.user_req_number,
        model=pricing.model,
        cpu=pricing.cpu,
        gpu=pricing.gpu,
        screen=pricing.screen,
        storage=pricing.storage,
        memory=pricing.memory,
        usage_duration_months=pricing.usage_duration_months,
        condition=pricing.condition,
        img_url=pricing.img_url,
        created_at=pricing.created_at,
        ai_pricing=ai_data,
    )


async def list_pricings(
    user_id: str, page: int, page_size: int, db: AsyncSession
) -> list:
    user = await _get_user_or_404(db, user_id)

    offset = (page - 1) * page_size
    result = await db.execute(
        select(models.UserPricingModel)
        .where(models.UserPricingModel.user_id == user_id)
        .order_by(models.UserPricingModel.id)
        .offset(offset)
        .limit(page_size)
    )
    items = result.scalars().all()
    if not items:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No pricing requests found for user {user_id} on page {page}",
        )

    return [
        UserPricingCreate(
            user_id=user_id,
            username=user.username,
            user_req_number=p.user_req_number,
            model=p.model,
            cpu=p.cpu,
            gpu=p.gpu,
            screen=p.screen,
            storage=p.storage,
            memory=p.memory,
            usage_duration_months=p.usage_duration_months,
            condition=p.condition,
            img_url=p.img_url,
        )
        for p in items
    ]


async def delete_pricing(
    user_id: str, pricing_id: int, db: AsyncSession
) -> None:
    result = await db.execute(
        select(models.UserPricingModel)
        .where(models.UserPricingModel.user_id == user_id)
        .where(models.UserPricingModel.user_req_number == pricing_id)
    )
    pricing = result.scalar_one_or_none()
    if not pricing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pricing {pricing_id} for user {user_id} not found",
        )
    await db.delete(pricing)
    await db.commit()
