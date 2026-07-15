"""Schemas for the pricing domain."""

from typing import Optional
from pydantic import BaseModel, Field
import datetime


# ── AI Pricing ──────────────────────────────────────────────
class AIPricing(BaseModel):
    """
    Request for AI-powered used laptop price estimation.

    Agent Pricing Factors:
    1. Original retail price and current new price
    2. Age/usage duration depreciation (typically 15% per year)
    3. Condition multiplier (excellent: 0.9, good: 0.75, fair: 0.6, poor: 0.4)
    4. Market demand for specific models
    5. Component upgradability and current specs value
    6. Provide realistic market price range
    7. Explain pricing methodology
    6. Include tips for selling (optimal platforms, timing)
    Full pricing response with metadata
    """
    price: Optional[int] = Field(None, ge=0)
    market_status: Optional[str] = Field(
        None, max_length=100, description="Current market demand status for this model (e.g., high, moderate, low).")
    deprecation: Optional[int] = Field(
        None, ge=0, le=100, description="Percentage depreciation based on age and usage (0-100) and its meaning the difference between price as new in market and value you estimate for it as used.")
    cpu_score: Optional[int] = Field(
        None, ge=0, le=100, description="CPU performance score based on benchmarks, cores, clock speed, and efficiency(0-100).")
    gpu_score: Optional[int] = Field(
        None, ge=0, le=100, description="GPU score for graphics rendering, 3D performance, and compute tasks (0-100).")
    ram_score: Optional[int] = Field(
        None, ge=0, le=100, description="Memory score based on capacity, speed, and type (DDR4 vs DDR5)(0-100).")
    storage_score: Optional[int] = Field(
        None, ge=0, le=100, description="Storage score for read/write speeds, capacity, and technology(0-100).")
    pricing_result: Optional[str] = Field(None, max_length=1000)

    model_config = {"from_attributes": True}


# ── User Pricing ────────────────────────────────────────────
class UserPricingCreate(BaseModel):
    user_id: str
    username: str
    user_req_number: int

    model: Optional[str] = Field('desktop', max_length=100)
    cpu: str = Field(min_length=3, max_length=100)
    gpu: str = Field(min_length=3, max_length=100)
    screen: Optional[str] = Field('no screen', max_length=100)
    storage: str = Field(min_length=3, max_length=100)
    memory: str = Field(min_length=3, max_length=100)
    usage_duration_months: int = Field(ge=0)
    condition: str = Field(min_length=3, max_length=1000)
    img_url: Optional[str] = Field(None, max_length=1000)

    model_config = {"from_attributes": True}


class UserPricingRead(UserPricingCreate):
    created_at: datetime.datetime
    ai_pricing: Optional[AIPricing] = None
