"""Schemas for the performance-analysis domain."""

from typing import Optional
from pydantic import BaseModel, Field
import datetime


# ── AI Analysis ─────────────────────────────────────────────
class AIAnalysis(BaseModel):
    """
    Schema for AI agent to submit performance analysis results.
    All scores must be between 0-100 with detailed explanations.

    1. Calculate component scores from hardware specifications
    2. Evaluate each usage category based on weighted component importance
    3. Provide specific, actionable insights in analysis fields
    4. List concrete advantages and disadvantages
    5. Write a balanced conclusion with recommendations
    Full AI analysis record with database metadata
    """

    model: Optional[str] = Field(
        'desktop', max_length=100, description="The name or model of the device.")
    cpu_score: Optional[int] = Field(
        None, ge=0, le=100, description="CPU performance score based on benchmarks, cores, clock speed, and efficiency(0-100).")
    gpu_score: Optional[int] = Field(
        None, ge=0, le=100, description="GPU score for graphics rendering, 3D performance, and compute tasks (0-100).")
    ram_score: Optional[int] = Field(
        None, ge=0, le=100, description="Memory score based on capacity, speed, and type (DDR4 vs DDR5)(0-100).")
    storage_score: Optional[int] = Field(
        None, ge=0, le=100, description="Storage score for read/write speeds, capacity, and technology(0-100).")
    screen_score: Optional[int] = Field(
        None, ge=0, le=100, description="Display score for resolution, color accuracy, refresh rate, and brightness (0-100).")
    gaming_score: Optional[int] = Field(
        None, ge=0, le=100, description="Gaming capability score - weight GPU heavily, consider VRAM, CPU for competitive titles(0-100), max answer length is 300 characters.")
    gaming_analysis: Optional[str] = Field(
        None, max_length=1000, description="Detailed gaming analysis: expected FPS ranges, suitable game types, settings recommendations.")
    design_editing_score: Optional[int] = Field(
        None, ge=0, le=100, description="Creative work score - Photoshop, Premiere, Blender performance expectations(0-100).")
    design_editing_analysis: Optional[str] = Field(
        None, max_length=1000, description="Analysis for creative workflows: video editing timeline performance, 3D rendering, color accuracy, max answer length is 300 characters.")
    programming_score: Optional[int] = Field(
        None, ge=0, le=100, description="Development score - compilation times, VM/container performance, IDE responsiveness(0-100).")
    programming_analysis: Optional[str] = Field(
        None, max_length=1000, description="Programming suitability: build times, container performance, multi-project handling., max answer length is 300 characters")
    office_work_score: Optional[int] = Field(
        None, ge=0, le=100, description="Productivity score - Office apps, web browsing, multitasking with many tabs(0-100).")
    office_work_analysis: Optional[str] = Field(
        None, max_length=1000, description="Office work analysis: browser tab limits, document handling, video conferencing quality., max answer length is 300 characters")
    final_score: Optional[int] = Field(
        None, ge=0, le=100, description="Weighted average of all scores - represents overall laptop quality(0-100).")
    advantages: Optional[str] = Field(
        None, max_length=1000, description="Bullet-point list of laptop strengths and standout features.")
    disadvantages: Optional[str] = Field(
        None, max_length=1000, description="Bullet-point list of weaknesses, limitations, and potential concerns.")
    conclusion: Optional[str] = Field(
        None, max_length=1000, description="Final summary with target user recommendations and value assessment, max answer length is 300 characters.")

    model_config = {"from_attributes": True}


class AIAnalysis2(BaseModel):
    """Full AI analysis record with database metadata."""
    performance_analysis: Optional[AIAnalysis] = None


# ── User Analysis ───────────────────────────────────────────
class UserAnalysisBase(BaseModel):
    model: Optional[str] = Field('desktop', max_length=100)
    cpu: str = Field(min_length=3, max_length=100)
    gpu: str = Field(min_length=3, max_length=100)
    screen: Optional[str] = Field('no screen', max_length=100)
    storage: str = Field(min_length=3, max_length=100)
    memory: str = Field(min_length=3, max_length=100)

    model_config = {"from_attributes": True}


class UserAnalysisCreate(UserAnalysisBase):
    user_id: str
    username: str
    user_req_number: int

    model_config = {"from_attributes": True}


class UserAnalysisRead(BaseModel):
    user_id: str
    username: str
    user_req_number: int
    device: Optional[UserAnalysisBase] = None
    created_at: datetime.datetime
    ai_analysis: Optional[AIAnalysis] = None

    model_config = {"from_attributes": True}
