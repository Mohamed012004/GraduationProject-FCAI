"""Business logic for the analysis domain."""

from fastapi import HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.schemas.analysis import (
    UserAnalysisCreate,
    UserAnalysisRead,
    UserAnalysisBase,
    AIAnalysis,
)
from agents.analysis_agent import analyze_pc


async def _get_user_or_404(db: AsyncSession, user_id: str) -> models.User:
    """Return the User row or raise 404."""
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


async def create_analysis(
    data: UserAnalysisCreate, db: AsyncSession
) -> UserAnalysisRead:
    """Create a user analysis + run AI agent + persist both."""
    user = await _get_user_or_404(db, data.user_id)

    max_req = (
        await db.execute(
            select(func.max(models.UserAnalysisModel.user_req_number)).where(
                models.UserAnalysisModel.user_id == data.user_id
            )
        )
    ).scalar()

    new_req = (max_req or 0) + 1

    try:
        new_analysis = models.UserAnalysisModel(
            user_id=data.user_id,
            user_req_number=new_req,
            model=data.model,
            cpu=data.cpu,
            gpu=data.gpu,
            screen=data.screen,
            storage=data.storage,
            memory=data.memory,
        )
        db.add(new_analysis)
        await db.flush()

        ai_result = analyze_pc(new_analysis)
        if not ai_result:
            raise Exception("AI analysis failed to generate data")

        ai_model = models.AIAnalysisModel(
            perf_id=new_analysis.id,
            user_req_number=new_req,
            **ai_result.model_dump(),
        )
        db.add(ai_model)
        await db.commit()
        await db.refresh(new_analysis)
        await db.refresh(ai_model)

    except Exception as e:
        await db.rollback()
        print(f"DEBUG ERROR: {e}")
        raise HTTPException(status_code=500, detail=f"Transaction failed: {e}")

    return UserAnalysisRead(
        user_id=data.user_id,
        username=data.username,
        user_req_number=new_req,
        device=UserAnalysisBase(**vars(new_analysis)),
        created_at=new_analysis.created_at,
        ai_analysis=AIAnalysis(**vars(ai_model)),
    )


async def get_analysis(
    user_id: str, analysis_id: int, db: AsyncSession
) -> UserAnalysisRead:
    """Fetch a single analysis for a user by request number."""
    user = await _get_user_or_404(db, user_id)

    result = await db.execute(
        select(models.UserAnalysisModel)
        .where(models.UserAnalysisModel.user_id == user_id)
        .where(models.UserAnalysisModel.user_req_number == analysis_id)
        .options(selectinload(models.UserAnalysisModel.ai_analysis))
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis {analysis_id} for user {user_id} not found",
        )

    ai = analysis.ai_analysis
    return UserAnalysisRead(
        username=user.username,
        user_id=user.id,
        user_req_number=analysis.user_req_number,
        device=UserAnalysisBase(**vars(analysis)),
        created_at=analysis.created_at,
        ai_analysis=AIAnalysis(**vars(ai)) if ai else None,
    )


async def list_analyses(
    user_id: str, page: int, page_size: int, db: AsyncSession
) -> list:
    """Return a paginated list of analyses for a user."""
    user = await _get_user_or_404(db, user_id)

    offset = (page - 1) * page_size
    result = await db.execute(
        select(models.UserAnalysisModel)
        .where(models.UserAnalysisModel.user_id == user_id)
        .order_by(models.UserAnalysisModel.id)
        .offset(offset)
        .limit(page_size)
    )
    analyses = result.scalars().all()
    if not analyses:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No analyses found for user {user_id} on page {page}",
        )

    from app.schemas.analysis import UserAnalysisCreate as UAC

    return [
        UAC(
            user_id=user.id,
            username=user.username,
            user_req_number=a.user_req_number,
            model=a.model,
            cpu=a.cpu,
            gpu=a.gpu,
            memory=a.memory,
            storage=a.storage,
            screen=a.screen,
        )
        for a in analyses
    ]


async def delete_analysis(
    user_id: str, analysis_id: int, db: AsyncSession
) -> None:
    """Delete a single analysis (AI row cascades)."""
    result = await db.execute(
        select(models.UserAnalysisModel)
        .where(models.UserAnalysisModel.user_id == user_id)
        .where(models.UserAnalysisModel.user_req_number == analysis_id)
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis {analysis_id} for user {user_id} not found",
        )
    await db.delete(analysis)
    await db.commit()
