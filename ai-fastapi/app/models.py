from typing import List, Optional
from datetime import datetime

from sqlalchemy import (
    Float,
    String,
    Boolean,
    Integer,
    DateTime,
    ForeignKey,
    CheckConstraint,
    Text,
    func,
    DECIMAL
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


# =========================
# BASE
# =========================
class Base(DeclarativeBase):
    pass


# =========================
# USERS
class User(Base):
    __tablename__ = "users"

    # ---------------- PRIMARY KEY ----------------
    id: Mapped[str] = mapped_column("Id", String(450), primary_key=True)

    # ---------------- BASIC FIELDS ----------------
    first_name: Mapped[str] = mapped_column("FirstName", Text, nullable=False)
    last_name: Mapped[str] = mapped_column("LastName", Text, nullable=False)

    is_terms_accepted: Mapped[bool] = mapped_column(
        "IsTermsAccepted", Boolean, nullable=False)

    username: Mapped[Optional[str]] = mapped_column(
        "UserName", String(256), nullable=True)
    normalized_username: Mapped[Optional[str]] = mapped_column(
        "NormalizedUserName", String(256), nullable=True)

    email: Mapped[Optional[str]] = mapped_column(
        "Email", String(256), nullable=True)
    normalized_email: Mapped[Optional[str]] = mapped_column(
        "NormalizedEmail", String(256), nullable=True)

    email_confirmed: Mapped[bool] = mapped_column(
        "EmailConfirmed", Boolean, nullable=False)

    # ---------------- AUTH ----------------
    password_hash: Mapped[Optional[str]] = mapped_column(
        "PasswordHash", Text, nullable=True)

    security_stamp: Mapped[Optional[str]] = mapped_column(
        "SecurityStamp", Text, nullable=True)
    concurrency_stamp: Mapped[Optional[str]] = mapped_column(
        "ConcurrencyStamp", Text, nullable=True)

    phone_number: Mapped[Optional[str]] = mapped_column(
        "PhoneNumber", Text, nullable=True)
    phone_number_confirmed: Mapped[bool] = mapped_column(
        "PhoneNumberConfirmed", Boolean, nullable=False)

    two_factor_enabled: Mapped[bool] = mapped_column(
        "TwoFactorEnabled", Boolean, nullable=False)

    lockout_end: Mapped[Optional[datetime]] = mapped_column(
        "LockoutEnd", DateTime, nullable=True)
    lockout_enabled: Mapped[bool] = mapped_column(
        "LockoutEnabled", Boolean, nullable=False)

    access_failed_count: Mapped[int] = mapped_column(
        "AccessFailedCount", Integer, nullable=False)

    # ---------------- SOFT DELETE ----------------
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        "DeletedAt", DateTime, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(
        "IsDeleted", Boolean, nullable=False)

    # ---------------- EXTRA ----------------
    original_email: Mapped[Optional[str]] = mapped_column(
        "OriginalEmail", Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",  # 👈 match DB column name
        DateTime,
        server_default=func.now()
    )

    location: Mapped[Optional[str]] = mapped_column(
        "Location", Text, nullable=True)
    profile_photo: Mapped[Optional[str]] = mapped_column(
        "ProfilePhoto", Text, nullable=True)

    # ---------------- RELATIONSHIPS ----------------
    performance_analyses: Mapped[List["UserAnalysisModel"]] = relationship(
        back_populates="user",
        cascade="all, delete"
    )

    comparisons: Mapped[List["UserComparisonModel"]] = relationship(
        back_populates="user",
        cascade="all, delete"
    )

    pricing_requests: Mapped[List["UserPricingModel"]] = relationship(
        back_populates="user",
        cascade="all, delete"
    )

    recommended_products: Mapped[List["RecommendedProductModel"]] = relationship(
        "RecommendedProductModel",
        back_populates="user",
        cascade="all, delete-orphan"
    )



class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True)

    title: Mapped[str | None] = mapped_column(String(250))
    name: Mapped[str | None] = mapped_column(String(100))
    brand: Mapped[str | None] = mapped_column(String(100))
    category: Mapped[str | None] = mapped_column(String(50))

    price: Mapped[float | None] = mapped_column(DECIMAL(10, 2))
    was_price: Mapped[float | None] = mapped_column(DECIMAL(10, 2))

    in_stock: Mapped[int | None] = mapped_column(Integer)

    rating_avg: Mapped[float | None] = mapped_column(Float, default=0)
    rating_count: Mapped[int | None] = mapped_column(Integer, default=0)
    review_count: Mapped[int | None] = mapped_column(Integer, default=0)

    bestseller_rank: Mapped[str | None] = mapped_column(String(50))

    image_url: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )
    specs: Mapped[List["ProductSpec"]] = relationship(
        "ProductSpec",
        back_populates="product",
        cascade="all, delete-orphan"
    )

    requests: Mapped[List["RecommendedProductModel"]] = relationship(
        "RecommendedProductModel",
        back_populates="product"
    )


class ProductSpec(Base):
    __tablename__ = "product_specs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey(
        "products.id", ondelete="CASCADE"), nullable=False)

    spec_key: Mapped[str] = mapped_column(String(100), nullable=True)
    spec_value: Mapped[str] = mapped_column(Text, nullable=True)

    # Relationship back to product
    product: Mapped["Product"] = relationship(
        "Product", back_populates="specs")


# =========================
# USER PERFORMANCE ANALYSIS
# =========================
class UserAnalysisModel(Base):
    __tablename__ = "user_performance_analysis"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(450),
        ForeignKey("users.Id", ondelete="CASCADE"),
        nullable=False
    )

    user_req_number: Mapped[int]
    model: Mapped[Optional[str]] = mapped_column(String(100))
    cpu: Mapped[str] = mapped_column(String(100))
    gpu: Mapped[str] = mapped_column(String(100))
    memory: Mapped[str] = mapped_column(String(100))
    storage: Mapped[str] = mapped_column(String(100))
    screen: Mapped[Optional[str]] = mapped_column(String(100))

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )

    # Relationships
    user: Mapped["User"] = relationship(back_populates="performance_analyses")

    ai_analysis: Mapped[Optional["AIAnalysisModel"]] = relationship(
        back_populates="performance",
        cascade="all, delete",
        uselist=False
    )


# =========================
# AI PERFORMANCE ANALYSIS
# =========================
class AIAnalysisModel(Base):
    __tablename__ = "ai_performance_analysis"

    id: Mapped[int] = mapped_column(primary_key=True)
    perf_id: Mapped[int] = mapped_column(
        ForeignKey("user_performance_analysis.id", ondelete="CASCADE"),
        nullable=False
    )

    user_req_number: Mapped[int]
    model: Mapped[Optional[str]] = mapped_column(String(100))

    cpu_score: Mapped[Optional[int]]
    gpu_score: Mapped[Optional[int]]
    ram_score: Mapped[Optional[int]]
    storage_score: Mapped[Optional[int]]
    screen_score: Mapped[Optional[int]]
    gaming_score: Mapped[Optional[int]]

    gaming_analysis: Mapped[Optional[str]] = mapped_column(String(1000))
    design_editing_score: Mapped[Optional[int]]
    design_editing_analysis: Mapped[Optional[str]
                                    ] = mapped_column(String(1000))
    programming_score: Mapped[Optional[int]]
    programming_analysis: Mapped[Optional[str]] = mapped_column(String(1000))
    office_work_score: Mapped[Optional[int]]
    office_work_analysis: Mapped[Optional[str]] = mapped_column(String(1000))

    final_score: Mapped[Optional[int]]
    advantages: Mapped[Optional[str]] = mapped_column(String(1000))
    disadvantages: Mapped[Optional[str]] = mapped_column(String(1000))
    conclusion: Mapped[Optional[str]] = mapped_column(String(1000))

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("cpu_score BETWEEN 0 AND 100"),
        CheckConstraint("gpu_score BETWEEN 0 AND 100"),
        CheckConstraint("ram_score BETWEEN 0 AND 100"),
        CheckConstraint("storage_score BETWEEN 0 AND 100"),
        CheckConstraint("screen_score BETWEEN 0 AND 100"),
        CheckConstraint("gaming_score BETWEEN 0 AND 100"),
        CheckConstraint("design_editing_score BETWEEN 0 AND 100"),
        CheckConstraint("programming_score BETWEEN 0 AND 100"),
        CheckConstraint("office_work_score BETWEEN 0 AND 100"),
        CheckConstraint("final_score BETWEEN 0 AND 100"),
    )

    performance: Mapped["UserAnalysisModel"] = relationship(
        back_populates="ai_analysis"
    )


# =========================
# USER COMPARISON
# =========================
class UserComparisonModel(Base):
    __tablename__ = "user_comparison"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(450),
        ForeignKey("users.Id", ondelete="CASCADE"),
        nullable=False
    )

    user_req_number: Mapped[int]
    price: Mapped[Optional[int]]
    model: Mapped[Optional[str]] = mapped_column(String(100))
    cpu: Mapped[str] = mapped_column(String(100))
    gpu: Mapped[str] = mapped_column(String(100))
    storage: Mapped[str] = mapped_column(String(100))
    memory: Mapped[str] = mapped_column(String(100))
    screen: Mapped[Optional[str]] = mapped_column(String(100))
    category: Mapped[Optional[str]] = mapped_column(String(100))

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="comparisons")

    ai_comparison: Mapped[Optional["AIComparisonModel"]] = relationship(
        back_populates="comparison",
        cascade="all, delete",
        uselist=False
    )


class AIComparisonModel(Base):
    __tablename__ = "ai_comparison"

    id: Mapped[int] = mapped_column(primary_key=True)

    comp_id: Mapped[int] = mapped_column(
        ForeignKey("user_comparison.id", ondelete="CASCADE"),
        nullable=False
    )

    user_req_number: Mapped[int] = mapped_column(nullable=False)

    model: Mapped[Optional[str]] = mapped_column(String(100))

    # Scores
    cpu_score: Mapped[Optional[int]]
    gpu_score: Mapped[Optional[int]]
    ram_score: Mapped[Optional[int]]
    storage_score: Mapped[Optional[int]]
    screen_score: Mapped[Optional[int]]
    gaming_score: Mapped[Optional[int]]

    # Analyses
    gaming_analysis: Mapped[Optional[str]] = mapped_column(String(1000))

    design_editing_score: Mapped[Optional[int]]
    design_editing_analysis: Mapped[Optional[str]
                                    ] = mapped_column(String(1000))

    programming_score: Mapped[Optional[int]]
    programming_analysis: Mapped[Optional[str]] = mapped_column(String(1000))

    office_work_score: Mapped[Optional[int]]
    office_work_analysis: Mapped[Optional[str]] = mapped_column(String(1000))

    final_score: Mapped[Optional[int]]
    advantages: Mapped[Optional[str]] = mapped_column(String(1000))
    disadvantages: Mapped[Optional[str]] = mapped_column(String(1000))

    comp_result: Mapped[Optional[str]] = mapped_column(String(1000))

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("cpu_score BETWEEN 0 AND 100"),
        CheckConstraint("gpu_score BETWEEN 0 AND 100"),
        CheckConstraint("ram_score BETWEEN 0 AND 100"),
        CheckConstraint("storage_score BETWEEN 0 AND 100"),
        CheckConstraint("screen_score BETWEEN 0 AND 100"),
        CheckConstraint("gaming_score BETWEEN 0 AND 100"),
        CheckConstraint("design_editing_score BETWEEN 0 AND 100"),
        CheckConstraint("programming_score BETWEEN 0 AND 100"),
        CheckConstraint("office_work_score BETWEEN 0 AND 100"),
        CheckConstraint("final_score BETWEEN 0 AND 100"),
    )

    # Relationship
    comparison: Mapped["UserComparisonModel"] = relationship(
        back_populates="ai_comparison"
    )


# =========================
# USER PRICING
# =========================
class UserPricingModel(Base):
    __tablename__ = "user_pricing"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(450),
        ForeignKey("users.Id", ondelete="CASCADE"),
        nullable=False
    )

    user_req_number: Mapped[int]
    model: Mapped[Optional[str]] = mapped_column(String(100))
    cpu: Mapped[str] = mapped_column(String(100))
    gpu: Mapped[str] = mapped_column(String(100))
    storage: Mapped[str] = mapped_column(String(100))
    memory: Mapped[str] = mapped_column(String(100))
    screen: Mapped[Optional[str]] = mapped_column(String(100))
    usage_duration_months: Mapped[Optional[int]]
    condition: Mapped[Optional[str]] = mapped_column(String(1000))
    img_url: Mapped[Optional[str]] = mapped_column(String(1000))

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="pricing_requests")

    ai_pricing: Mapped[Optional["AIPricingModel"]] = relationship(
        back_populates="pricing",
        cascade="all, delete",
        uselist=False
    )


# =========================
# AI PRICING
# =========================
class AIPricingModel(Base):
    __tablename__ = "ai_pricing"

    id: Mapped[int] = mapped_column(primary_key=True)
    pricing_id: Mapped[int] = mapped_column(
        ForeignKey("user_pricing.id", ondelete="CASCADE"),
        nullable=False
    )

    user_req_number: Mapped[int]
    price: Mapped[Optional[int]]
    pricing_result: Mapped[Optional[str]] = mapped_column(String(1000))

    cpu_score: Mapped[Optional[int]]
    gpu_score: Mapped[Optional[int]]
    ram_score: Mapped[Optional[int]]
    storage_score: Mapped[Optional[int]]
    deprecation: Mapped[Optional[int]]
    market_status: Mapped[Optional[str]] = mapped_column(String(250))

    __table_args__ = (
        CheckConstraint("cpu_score BETWEEN 0 AND 100"),
        CheckConstraint("gpu_score BETWEEN 0 AND 100"),
        CheckConstraint("ram_score BETWEEN 0 AND 100"),
        CheckConstraint("storage_score BETWEEN 0 AND 100"),
        CheckConstraint("deprecation BETWEEN 0 AND 100"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )

    pricing: Mapped["UserPricingModel"] = relationship(
        back_populates="ai_pricing")


class RecommendedProductModel(Base):
    __tablename__ = "recommended_products"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    user_id: Mapped[str] = mapped_column(
        String(450),
        ForeignKey("users.Id", ondelete="CASCADE"),
        nullable=False
    )

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False
    )

    user_req_number: Mapped[int] = mapped_column(Integer, nullable=False)

    operation_type: Mapped[str] = mapped_column(String(50))
    brand: Mapped[Optional[str]] = mapped_column(String(100))
    category: Mapped[Optional[str]] = mapped_column(String(50))
    purpose: Mapped[str | None] = mapped_column(String(50), nullable=True)
    budget: Mapped[str | None] = mapped_column(String(20), nullable=True)
    product_name: Mapped[str | None] = mapped_column(
        String(200), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    score: Mapped[Optional[int]]

    # relationships
    user: Mapped["User"] = relationship(
        "User", back_populates="recommended_products")
    product: Mapped["Product"] = relationship(
        "Product", back_populates="requests")
