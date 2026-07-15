"""Business logic for the comparison domain."""

from fastapi import HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.schemas.common import UsageCategory
from app.schemas.comparison import (
    UserComparisonBase,
    UserComparisonCreate,
    UserComparisonRead,
    AIComparison,
    AIComparisonCreate,
)
from agents.comparison_agent import compare_devices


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


async def create_comparison(
    data: UserComparisonCreate, db: AsyncSession
) -> UserComparisonRead:
    user = await _get_user_or_404(db, data.user_id)
    category = ",".join(data.category) if data.category else None

    max_req = (
        await db.execute(
            select(func.max(models.UserComparisonModel.user_req_number)).where(
                models.UserComparisonModel.user_id == data.user_id
            )
        )
    ).scalar()
    new_req = (max_req or 0) + 1

    try:
        new_a = models.UserComparisonModel(
            user_id=data.user_id,
            user_req_number=new_req,
            model=data.device_a.model,
            cpu=data.device_a.cpu,
            gpu=data.device_a.gpu,
            screen=data.device_a.screen,
            storage=data.device_a.storage,
            memory=data.device_a.memory,
            price=data.device_a.price,
            category=category,
        )
        new_b = models.UserComparisonModel(
            user_id=data.user_id,
            user_req_number=new_req,
            model=data.device_b.model,
            cpu=data.device_b.cpu,
            gpu=data.device_b.gpu,
            screen=data.device_b.screen,
            storage=data.device_b.storage,
            memory=data.device_b.memory,
            price=data.device_b.price,
            category=category,
        )
        db.add(new_a)
        db.add(new_b)
        await db.flush()

        ai = compare_devices(data)
        if not ai:
            raise Exception("AI Comparison failed to generate data")

        ai_a = models.AIComparisonModel(
            comp_id=new_a.id,
            user_req_number=new_req,
            comp_result=ai.comp_result,
            **ai.device_a.model_dump(),
        )
        ai_b = models.AIComparisonModel(
            comp_id=new_b.id,
            user_req_number=new_req,
            comp_result=ai.comp_result,
            **ai.device_b.model_dump(),
        )
        db.add(ai_a)
        db.add(ai_b)
        await db.commit()

    except Exception as e:
        await db.rollback()
        print(f"DEBUG ERROR: {e}")
        raise HTTPException(status_code=500, detail=f"Transaction failed: {e}")

    return UserComparisonRead(
        user_id=data.user_id,
        username=data.username,
        user_req_number=new_req,
        device_a=UserComparisonBase(**vars(new_a)),
        device_b=UserComparisonBase(**vars(new_b)),
        ai_comparison=AIComparison(
            device_a=AIComparisonCreate(**vars(ai_a)),
            device_b=AIComparisonCreate(**vars(ai_b)),
            comp_result=ai.comp_result,
        ),
        category=data.category,
        created_at=new_a.created_at,
    )


async def get_comparison(
    user_id: str, comparison_id: int, db: AsyncSession
) -> UserComparisonRead:
    user = await _get_user_or_404(db, user_id)

    result = await db.execute(
        select(models.UserComparisonModel)
        .where(models.UserComparisonModel.user_id == user_id)
        .where(models.UserComparisonModel.user_req_number == comparison_id)
        .options(selectinload(models.UserComparisonModel.ai_comparison))
    )
    comparisons = result.scalars().all()

    if len(comparisons) != 2:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comparison {comparison_id} for user {user_id} not found or incomplete",
        )

    ai_a = comparisons[0].ai_comparison
    ai_b = comparisons[1].ai_comparison

    ai_data = None
    if ai_a and ai_b:
        ai_data = AIComparison(
            device_a=AIComparisonCreate(**vars(ai_a)),
            device_b=AIComparisonCreate(**vars(ai_b)),
            comp_result=ai_a.comp_result,
        )

    cat_list = comparisons[0].category.split(
        ",") if comparisons[0].category else []

    return UserComparisonRead(
        user_id=user.id,
        username=user.username,
        user_req_number=comparisons[0].user_req_number,
        device_a=UserComparisonBase(**vars(comparisons[0])),
        device_b=UserComparisonBase(**vars(comparisons[1])),
        ai_comparison=ai_data,
        category=cat_list,
        created_at=comparisons[0].created_at,
    )


async def list_comparisons(
    user_id: str, page: int, page_size: int, db: AsyncSession
) -> list:
    user = await _get_user_or_404(db, user_id)

    offset = (page - 1) * page_size
    result = await db.execute(
        select(models.UserComparisonModel.user_req_number)
        .where(models.UserComparisonModel.user_id == user_id)
        .distinct()
        .order_by(models.UserComparisonModel.user_req_number)
        .offset(offset)
        .limit(page_size)
    )
    req_numbers = result.scalars().all()
    if not req_numbers:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No comparisons found for user {user_id} on page {page}",
        )

    comp_result = await db.execute(
        select(models.UserComparisonModel)
        .where(models.UserComparisonModel.user_id == user_id)
        .where(models.UserComparisonModel.user_req_number.in_(req_numbers))
        .order_by(
            models.UserComparisonModel.user_req_number,
            models.UserComparisonModel.id,
        )
    )
    all_comps = comp_result.scalars().all()

    grouped: dict[int, list] = {}
    for c in all_comps:
        grouped.setdefault(c.user_req_number, []).append(c)

    response = []
    for req_num, comps in grouped.items():
        if len(comps) >= 2:
            cat_list = comps[0].category.split(
                ",") if comps[0].category else None
            cat_enum = [UsageCategory(c)
                        for c in cat_list] if cat_list else None
            response.append(
                UserComparisonCreate(
                    user_id=user.id,
                    username=user.username,
                    user_req_number=req_num,
                    device_a=UserComparisonBase(**vars(comps[0])),
                    device_b=UserComparisonBase(**vars(comps[1])),
                    category=cat_enum,
                )
            )
    return response


async def delete_comparison(
    user_id: str, comparison_id: int, db: AsyncSession
) -> None:
    result = await db.execute(
        select(models.UserComparisonModel)
        .where(models.UserComparisonModel.user_id == user_id)
        .where(models.UserComparisonModel.user_req_number == comparison_id)
    )
    comparisons = result.scalars().all()
    if not comparisons:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comparison {comparison_id} for user {user_id} not found",
        )
    for c in comparisons:
        await db.delete(c)
    await db.commit()
