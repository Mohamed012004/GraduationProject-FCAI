"""Thin route layer for upgrade chatbot endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.upgrade import (
    ChatRequest,
    ChatResponse,
    StartRequest,
    StartResponse,
)
from app.services import upgrade_service as svc

router = APIRouter(prefix="/upgrade", tags=["Upgrade Chatbot"])


@router.post("/start", response_model=StartResponse)
async def start_upgrade_session(
    request: StartRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await svc.start_session(request.user_id, request.user_req_number, db)
    return StartResponse(**result)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await svc.chat(request.session_id, request.message, db)
    return ChatResponse(**result)


@router.get("/session/{session_id}", response_model=ChatResponse)
async def get_session_status(session_id: str):
    result = svc.get_session_status(session_id)
    return ChatResponse(**result)


@router.delete("/session/{session_id}")
async def delete_session(session_id: str):
    return svc.delete_session(session_id)
