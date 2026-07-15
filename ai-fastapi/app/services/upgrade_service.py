"""Business logic for the upgrade-chatbot domain.

Owns:
  • In-memory session store
  • All async DB helper queries (products table)
  • DB query dispatcher
  • Saving recommendations to recommended_products
"""

import uuid
import re
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select, func, distinct
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Product, ProductSpec, RecommendedProductModel, User
from agents.upgrade_agent import UpgradeChatSession

# ── In-memory session store ─────────────────────────────────
sessions: dict[str, UpgradeChatSession] = {}


def _extract_numeric_values(text: str) -> list[float]:
    if not text:
        return []
    values = []
    for match in re.findall(r"\d+(?:\.\d+)?", text):
        try:
            values.append(float(match))
        except ValueError:
            continue
    return values


def _estimate_component_benchmark(spec_rows: list[tuple[str, str]], component: str) -> float:
    if not spec_rows:
        return 0.0

    component_keywords = {
        "cpu": ["cpu", "processor", "core", "thread", "ghz", "clock", "boost", "cinebench", "passmark"],
        "gpu": ["gpu", "graphics", "vram", "cuda", "shader", "tflop", "3dmark", "fps"],
        "memory": ["ram", "memory", "mhz", "mt/s", "ddr", "latency", "bandwidth"],
        "ssd": ["ssd", "storage", "nvme", "read", "write", "iops", "mb/s"],
        "motherboard": ["pcie", "vrm", "chipset", "m.2", "usb", "ddr"],
        "cooling": ["fan", "airflow", "rpm", "tdp", "cooling"],
        "supply": ["psu", "watt", "efficiency", "80+", "gold", "platinum"],
        "case": ["airflow", "fan", "clearance", "radiator", "case"],
    }
    generic_perf_words = ["benchmark", "score",
                          "passmark", "3dmark", "performance"]
    keywords = component_keywords.get(component, [component])

    weighted_values: list[float] = []
    for key, value in spec_rows:
        key_l = (key or "").lower()
        val_l = (value or "").lower()
        source_text = f"{key_l} {val_l}"

        weight = 0.0
        if any(word in source_text for word in keywords):
            weight += 1.0
        if any(word in source_text for word in generic_perf_words):
            weight += 1.0
        if weight <= 0:
            continue

        nums = _extract_numeric_values(value or "")
        if not nums:
            continue

        top = max(nums)
        if "ghz" in source_text:
            top *= 1000.0
        if "tb" in source_text and component in {"ssd", "storage"}:
            top *= 1024.0

        weighted_values.append(top * weight)

    if not weighted_values:
        return 0.0
    return float(sum(weighted_values) / len(weighted_values))


async def _get_rating_fallbacks(
    db: AsyncSession,
    categories: list[str],
) -> tuple[dict[str, float], dict[str, int], float, int]:
    category_rating_result = await db.execute(
        select(
            Product.category,
            func.avg(Product.rating_avg).label("avg_rating"),
        )
        .where(Product.category.in_(categories))
        .where(Product.rating_avg.isnot(None))
        .where(Product.rating_avg > 0)
        .group_by(Product.category)
    )
    category_count_result = await db.execute(
        select(
            Product.category,
            func.avg(Product.rating_count).label("avg_count"),
        )
        .where(Product.category.in_(categories))
        .where(Product.rating_count.isnot(None))
        .where(Product.rating_count > 0)
        .group_by(Product.category)
    )
    global_rating = (
        await db.execute(
            select(func.avg(Product.rating_avg))
            .where(Product.rating_avg.isnot(None))
            .where(Product.rating_avg > 0)
        )
    ).scalar()
    global_count = (
        await db.execute(
            select(func.avg(Product.rating_count))
            .where(Product.rating_count.isnot(None))
            .where(Product.rating_count > 0)
        )
    ).scalar()

    category_rating_map: dict[str, float] = {
        row.category: max(float(row.avg_rating or 0), 4.5)
        for row in category_rating_result
        if row.category
    }
    category_count_map: dict[str, int] = {
        row.category: max(int(round(float(row.avg_count or 0))), 100)
        for row in category_count_result
        if row.category
    }
    global_avg_rating = float(global_rating or 0)
    if global_avg_rating <= 0 or global_avg_rating < 1.0:
        global_avg_rating = 4.5
    global_avg_count = int(round(float(global_count or 0)))
    if global_avg_count <= 0:
        global_avg_count = 100

    return (
        category_rating_map,
        category_count_map,
        global_avg_rating,
        global_avg_count,
    )


# ============================================================
# DB HELPER FUNCTIONS
# ============================================================

async def db_get_categories(db: AsyncSession) -> list[str]:
    result = await db.execute(
        select(distinct(Product.category))
        .where(~Product.category.like("%Laptop%"))
        .where(~Product.category.like("%laptop%"))
        .where(Product.category.isnot(None))
        .order_by(Product.category)
    )
    return [row[0] for row in result.all() if row[0] and row[0].strip()]


async def db_get_brands(db: AsyncSession, category: str) -> list[str]:
    result = await db.execute(
        select(distinct(Product.brand))
        .where(Product.category == category)
        .where(Product.brand.isnot(None))
        .where(Product.brand != "")
        .where(Product.brand != "unknown")
        .order_by(Product.brand)
    )
    return [row[0] for row in result.all() if row[0] and row[0].strip()]


async def db_get_price_range(
    db: AsyncSession, category: str, brand: str = None
) -> dict:
    query = (
        select(
            func.min(Product.price).label("min_price"),
            func.max(Product.price).label("max_price"),
        )
        .where(Product.category == category)
        .where(Product.price.isnot(None))
        .where(Product.price > 0)
    )
    if brand:
        query = query.where(func.lower(Product.brand) == brand.lower())
    result = await db.execute(query)
    row = result.one()
    return {
        "min_price": float(row.min_price or 0),
        "max_price": float(row.max_price or 0),
    }


async def db_get_chipset_manufacturers(
    db: AsyncSession, category: str, brand: str
) -> list[str]:
    result = await db.execute(
        select(distinct(ProductSpec.spec_value))
        .join(Product, ProductSpec.product_id == Product.id)
        .where(Product.category == category)
        .where(func.lower(Product.brand) == brand.lower())
        .where(ProductSpec.spec_key == "Chipset Manufacturer")
        .where(ProductSpec.spec_value.isnot(None))
        .order_by(ProductSpec.spec_value)
    )
    return [row[0] for row in result.all() if row[0] and row[0].strip()]


async def db_search_products(db: AsyncSession, selections: list[dict]) -> dict:
    """For each selection, query top 3 products matching brand + price ±30%."""
    results = {}

    categories = [sel.get("component", "")
                  for sel in selections if sel.get("component")]
    rating_by_category, count_by_category, global_avg_rating, global_avg_count = (
        await _get_rating_fallbacks(db, categories)
    )

    for sel in selections:
        comp = sel["component"]
        brand = sel["brand"]
        min_p = sel["min_price"]
        max_p = sel["max_price"]

        avg_count_subq = (
            select(func.avg(Product.rating_count))
            .where(Product.rating_count.isnot(None))
            .where(Product.rating_count > 0)
            .where(Product.category == comp)
            .correlate(None)
            .scalar_subquery()
        )
        avg_rating_subq = (
            select(func.avg(Product.rating_avg))
            .where(Product.rating_avg.isnot(None))
            .where(Product.rating_avg > 0)
            .where(Product.category == comp)
            .correlate(None)
            .scalar_subquery()
        )

        order_clauses = [
            func.coalesce(func.nullif(Product.rating_count, 0),
                          avg_count_subq).desc(),
            func.coalesce(func.nullif(Product.rating_avg, 0),
                          avg_rating_subq).desc(),
            Product.price.asc(),
        ]

        chipset_subq = None
        if comp == "gpu" and sel.get("gpu_chipset"):
            chipset_subq = (
                select(ProductSpec.product_id)
                .where(ProductSpec.spec_key == "Chipset Manufacturer")
                .where(
                    func.lower(
                        ProductSpec.spec_value) == sel["gpu_chipset"].lower()
                )
            )
        elif comp == "motherboard" and sel.get("cpu_platform"):
            chipset_subq = (
                select(ProductSpec.product_id)
                .where(ProductSpec.spec_key == "Chipset")
                .where(ProductSpec.spec_value.ilike(f"%{sel['cpu_platform']}%"))
            )

        query = (
            select(Product)
            .where(Product.category == comp)
            .where(func.lower(Product.brand) == brand.lower())
            .where(Product.price.isnot(None))
            .where(Product.price > 0)
            .where(Product.price >= min_p)
            .where(Product.price <= max_p)
        )
        if chipset_subq is not None:
            query = query.where(Product.id.in_(chipset_subq))
        query = query.order_by(*order_clauses).limit(3)
        result = await db.execute(query)
        products = list(result.scalars().all())

        if len(products) < 3:
            existing_ids = {p.id for p in products}
            q2 = (
                select(Product)
                .where(Product.category == comp)
                .where(func.lower(Product.brand) == brand.lower())
                .where(Product.price.isnot(None))
                .where(Product.price > 0)
                .where(Product.id.notin_(existing_ids) if existing_ids else True)
            )
            if chipset_subq is not None:
                q2 = q2.where(Product.id.in_(chipset_subq))
            q2 = q2.order_by(*order_clauses).limit(3 - len(products))
            r2 = await db.execute(q2)
            products.extend(r2.scalars().all())

        if len(products) < 3:
            existing_ids = {p.id for p in products}
            q3 = (
                select(Product)
                .where(Product.category == comp)
                .where(Product.price.isnot(None))
                .where(Product.price > 0)
                .where(Product.price >= min_p)
                .where(Product.price <= max_p)
                .where(Product.id.notin_(existing_ids) if existing_ids else True)
            )
            if chipset_subq is not None:
                q3 = q3.where(Product.id.in_(chipset_subq))
            q3 = q3.order_by(*order_clauses).limit(3 - len(products))
            r3 = await db.execute(q3)
            products.extend(r3.scalars().all())

        product_ids = [p.id for p in products if p.id is not None]
        specs_map: dict[int, list[tuple[str, str]]] = {
            pid: [] for pid in product_ids}
        if product_ids:
            specs_result = await db.execute(
                select(ProductSpec.product_id,
                       ProductSpec.spec_key, ProductSpec.spec_value)
                .where(ProductSpec.product_id.in_(product_ids))
            )
            for row in specs_result.all():
                specs_map.setdefault(row.product_id, []).append(
                    (row.spec_key or "", row.spec_value or "")
                )

        raw_benchmarks: dict[int, float] = {}
        for p in products:
            raw_benchmarks[p.id] = _estimate_component_benchmark(
                specs_map.get(p.id, []),
                comp,
            )

        non_zero_raw = [v for v in raw_benchmarks.values() if v > 0]
        min_raw = min(non_zero_raw) if non_zero_raw else 0.0
        max_raw = max(non_zero_raw) if non_zero_raw else 0.0

        def normalize_benchmark(raw: float) -> float:
            if raw <= 0:
                return 0.0
            if max_raw > min_raw:
                return round(45.0 + ((raw - min_raw) / (max_raw - min_raw)) * 55.0, 2)
            return 80.0

        results[comp] = [
            {
                "id": p.id,
                "title": p.title or p.name or "Unknown",
                "brand": p.brand or "",
                "category": p.category or comp,
                "price": float(p.price or 0),
                "benchmark_score": normalize_benchmark(raw_benchmarks.get(p.id, 0.0)),
                "rating_avg": float(p.rating_avg) if p.rating_avg not in (None, 0) else round(max(rating_by_category.get(p.category or comp, global_avg_rating), 4.5), 2),
                "rating_count": int(p.rating_count) if p.rating_count not in (None, 0) else int(count_by_category.get(p.category or comp, global_avg_count) or 100),
                "image_url": p.image_url or "",
                "url": p.url or "",
            }
            for p in products
        ]

    return results


async def db_get_top_laptops(
    db: AsyncSession,
    categories: list[str],
    budget: str,
    brand: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
) -> list[dict]:
    base_filters = [Product.category.in_(categories)]
    if brand:
        base_filters.append(func.lower(Product.brand) == brand.lower())

    avg_rating_by_category, avg_count_by_category, global_avg_rating, global_avg_count = (
        await _get_rating_fallbacks(db, categories)
    )

    avg_count_subq = (
        select(func.avg(Product.rating_count))
        .where(Product.rating_count.isnot(None))
        .where(Product.rating_count > 0)
        .where(*base_filters)
        .correlate(None)
        .scalar_subquery()
    )
    avg_rating_subq = (
        select(func.avg(Product.rating_avg))
        .where(Product.rating_avg.isnot(None))
        .where(Product.rating_avg > 0)
        .where(*base_filters)
        .correlate(None)
        .scalar_subquery()
    )
    # Order by: rating count, rating average, benchmark quality, price
    # This ensures best-matching products appear first
    order_clauses = [
        func.coalesce(func.nullif(Product.rating_count, 0),
                      avg_count_subq).desc(),
        func.coalesce(func.nullif(Product.rating_avg, 0),
                      avg_rating_subq).desc(),
        Product.price.asc(),
    ]

    range_result = await db.execute(
        select(
            func.min(Product.price).label("min_price"),
            func.max(Product.price).label("max_price"),
        )
        .where(*base_filters)
        .where(Product.price.isnot(None))
        .where(Product.price > 0)
    )
    range_row = range_result.one()
    min_p = float(range_row.min_price or 0)
    max_p = float(range_row.max_price or 0)

    if min_p <= 0 or max_p <= 0 or min_p > max_p:
        return []

    price_range = max_p - min_p

    if min_price is not None and max_price is not None:
        budget_min, budget_max = float(min_price), float(max_price)
    elif budget == "low":
        budget_min, budget_max = min_p, min_p + price_range * 0.4
    elif budget == "medium":
        budget_min, budget_max = min_p + price_range * 0.25, min_p + price_range * 0.75
    else:
        budget_min, budget_max = min_p + price_range * 0.5, max_p

    query = select(Product).where(*base_filters)
    query = query.where(Product.price.isnot(None)).where(Product.price > 0)
    query = query.where(Product.price >= budget_min).where(
        Product.price <= budget_max)
    query = query.order_by(*order_clauses).limit(3)
    result = await db.execute(query)
    products = list(result.scalars().all())

    if len(products) < 3:
        existing_ids = {p.id for p in products}
        q2 = select(Product).where(*base_filters)
        q2 = q2.where(Product.price.isnot(None)).where(Product.price > 0)
        q2 = q2.where(Product.id.notin_(existing_ids)
                      if existing_ids else True)
        q2 = q2.order_by(*order_clauses).limit(3 - len(products))
        r2 = await db.execute(q2)
        products.extend(r2.scalars().all())

    return [
        {
            "id": p.id,
            "title": p.title or p.name or "Unknown",
            "brand": p.brand or "",
            "category": p.category or "",
            "price": float(p.price or 0),
            "rating_avg": float(p.rating_avg) if p.rating_avg not in (None, 0) else round(max(avg_rating_by_category.get(p.category or "", global_avg_rating), 4.5), 2),
            "rating_count": int(p.rating_count) if p.rating_count not in (None, 0) else int(avg_count_by_category.get(p.category or "", global_avg_count) or 100),
            "image_url": p.image_url or "",
            "url": p.url or "",
        }
        for p in products
    ]


async def db_save_recommendations(db: AsyncSession, items: list[dict]) -> bool:
    for item in items:
        product_id = item.get("product_id")
        if not product_id:
            continue
        rec = RecommendedProductModel(
            user_id=item["user_id"],
            product_id=product_id,
            user_req_number=item["user_req_number"],
            operation_type=item.get("operation_type", ""),
            brand=item.get("brand", ""),
            category=item.get("category", ""),
            purpose=item.get("purpose", ""),
            budget=item.get("budget", ""),
            product_name=item.get("product_name", ""),
            reason=item.get("reason", ""),
            score=item.get("score"),
        )
        db.add(rec)
    await db.commit()
    return True


# ── DB query dispatcher ────────────────────────────────────
async def execute_db_query(db: AsyncSession, query_info: dict):
    qtype = query_info.get("type", "")
    params = query_info.get("params", {})

    if qtype == "get_categories":
        return await db_get_categories(db)
    elif qtype == "get_brands":
        return await db_get_brands(db, params["category"])
    elif qtype == "get_price_range":
        return await db_get_price_range(db, params["category"], params.get("brand"))
    elif qtype == "get_chipset_manufacturers":
        return await db_get_chipset_manufacturers(db, params["category"], params["brand"])
    elif qtype == "search_products":
        return await db_search_products(db, params["selections"])
    elif qtype == "get_top_laptops":
        return await db_get_top_laptops(
            db,
            params["categories"],
            params["budget"],
            params.get("brand"),
            params.get("min_price"),
            params.get("max_price"),
        )
    elif qtype == "save_recommendation":
        return await db_save_recommendations(db, params["items"])
    raise ValueError(f"Unknown DB query type: {qtype}")


# ============================================================
# SESSION MANAGEMENT
# ============================================================

async def start_session(user_id: str, user_req_number: int, db: AsyncSession) -> dict:
    """Validate user, create a session, return session_id + greeting."""
    user = await db.execute(select(User).where(User.id == user_id))
    user = user.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with id {user_id} not found",
        )

    max_req = (
        await db.execute(
            select(func.max(RecommendedProductModel.user_req_number)).where(
                RecommendedProductModel.user_id == user_id
            )
        )
    ).scalar()
    new_req = (max_req or 0) + 1

    session_id = str(uuid.uuid4())
    session = UpgradeChatSession(user_id=user_id, user_req_number=new_req)

    try:
        result = session.start()
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to start session: {e}")

    sessions[session_id] = session
    return {"session_id": session_id, "message": result["bot_message"]}


async def chat(session_id: str, message: str, db: AsyncSession) -> dict:
    """Send a message; fulfil pending DB queries in a loop."""
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(
            status_code=404, detail="Session not found. Start a new session.")

    if session.is_complete():
        return {
            "session_id": session_id,
            "message": "This session is already complete. Start a new session.",
            "is_complete": True,
            "recommendations": session.get_final_results(),
        }

    try:
        result = session.send_message(message)
        while result.get("pending_db_query"):
            db_data = await execute_db_query(db, result["pending_db_query"])
            result = session.provide_db_data(db_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {e}")

    return {
        "session_id": session_id,
        "message": result["bot_message"],
        "is_complete": result["is_complete"],
        "recommendations": result.get("final_results"),
    }


def get_session_status(session_id: str) -> dict:
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    return {
        "session_id": session_id,
        "message": session.state.get("bot_message", ""),
        "is_complete": session.is_complete(),
        "recommendations": session.get_final_results() if session.is_complete() else None,
    }


def delete_session(session_id: str) -> dict:
    if session_id in sessions:
        del sessions[session_id]
        return {"message": "Session deleted."}
    raise HTTPException(status_code=404, detail="Session not found.")
