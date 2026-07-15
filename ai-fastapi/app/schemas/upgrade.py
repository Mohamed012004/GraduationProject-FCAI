"""Schemas for the upgrade-chatbot domain."""

from typing import Optional
from pydantic import BaseModel


class StartRequest(BaseModel):
    user_id: str
    user_req_number: int


class StartResponse(BaseModel):
    session_id: str
    message: str


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ChatResponse(BaseModel):
    session_id: str
    message: str
    is_complete: bool
    recommendations: Optional[dict] = None
