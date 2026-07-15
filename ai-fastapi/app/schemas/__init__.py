"""
App schemas — re-export everything for convenient imports.

Usage:
    from app.schemas import AIAnalysis, UserPricingCreate, ...
    from app.schemas.analysis import AIAnalysis          # also works
"""

from app.schemas.common import UsageCategory

from app.schemas.analysis import (
    AIAnalysis,
    AIAnalysis2,
    UserAnalysisBase,
    UserAnalysisCreate,
    UserAnalysisRead,
)

from app.schemas.comparison import (
    AIComparison,
    AIComparisonCreate,
    UserComparisonBase,
    UserComparisonCreate,
    UserComparisonRead,
)

from app.schemas.pricing import (
    AIPricing,
    UserPricingCreate,
    UserPricingRead,
)

from app.schemas.upgrade import (
    StartRequest,
    StartResponse,
    ChatRequest,
    ChatResponse,
)
