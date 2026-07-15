import json
import os
import time
from datetime import datetime, timedelta
from typing import Optional


import requests
from groq import Groq
from pydantic import BaseModel, Field, ValidationError, field_validator
from openai import OpenAI

from app.config import GROQ_API_KEY
from app.schemas.pricing import UserPricingCreate, AIPricing

# TAVILY_API_KEY is used by the new Market Search Agent (Agent 2) to run real
# web searches. Add TAVILY_API_KEY="..." to app/config.py (get a free key at
# https://tavily.com). Falling back to an env var so this file doesn't crash
# if you haven't added it to config.py yet.
try:
    from app.config import TAVILY_API_KEY
except ImportError:
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

client = Groq(api_key=GROQ_API_KEY)

client2 = OpenAI(
    api_key=os.getenv("NVIDIA_API_KEY"),
    base_url="https://integrate.api.nvidia.com/v1"
)


# ============================================
# CONSTANTS
# ============================================

# Baseline fallback only — the real rate is fetched live in get_usd_to_egp_rate().
# We never let an LLM "do the math" on currency conversion; it's done in plain
# Python below so the EGP -> USD numbers are always arithmetically correct.
DEFAULT_USD_TO_EGP_RATE = 50.0

# Reject/flag listings older than this when reconciling prices.
MAX_LISTING_AGE_DAYS = 150  # ~5 months

# If the global (USD) price range and the Egypt-converted price range differ
# by more than this percentage, we flag it so the final agent doesn't just
# pick whichever number it likes.
PRICE_CONSISTENCY_THRESHOLD_PCT = 30

GLOBAL_RESALE_DOMAINS = ["ebay.com", "amazon.com"]
EGYPT_RESALE_DOMAINS = []  # Egypt search disabled, focusing on eBay/Amazon only

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
EXCHANGE_RATE_URL = "https://open.er-api.com/v6/latest/USD"
EGYPT_RESALE_DOMAINS = []  # Disabled, search only eBay and Amazon

SEARCH_MODEL = "moonshotai/kimi-k2.6"
PRICING_MODEL = "moonshotai/kimi-k2.6"
VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"

SEARCH_MODEL2 = "openai/gpt-oss-120b"


# ----------------------------
# Schema for Image Analysis Result (Agent 1) — unchanged
# ----------------------------
class ImageAnalysisResult(BaseModel):
    """Schema for the image analysis agent output."""
    condition_summary: str = Field(..., max_length=500,
                                   description="Overall condition summary of the device")
    physical_damage: Optional[str] = Field(
        None, max_length=300, description="Description of any physical damage: scratches, dents, cracks")
    screen_condition: Optional[str] = Field(
        None, max_length=200, description="Screen condition: dead pixels, scratches, brightness issues")
    cosmetic_grade: str = Field(...,
                                description="Grade: Excellent, Good, Fair, Poor")
    visible_defects: Optional[str] = Field(
        None, max_length=500, description="List of visible defects that affect value")
    estimated_condition_impact: str = Field(
        ..., description="How condition affects price: Positive, Neutral, Negative, Severely Negative")

    @field_validator('physical_damage', 'screen_condition', 'visible_defects', mode='before')
    @classmethod
    def convert_to_string(cls, v):
        """Convert lists to comma-separated strings and handle 'null' string."""
        if v is None:
            return None
        if isinstance(v, str):
            if v.lower() == "null":
                return None
            return v
        if isinstance(v, list):
            return ", ".join(str(item) for item in v)
        return str(v)


# ----------------------------
# Schemas for Market Search Result (Agent 2 — NEW)
# ----------------------------
class MarketListing(BaseModel):
    """A single real listing pulled from a search result."""
    source: str = Field(..., description="Site name, e.g. eBay, Amazon")
    title: str = Field(..., max_length=200)
    price: Optional[float] = Field(
        None, description="Listing price in its original currency (None if unavailable)")
    currency: str = Field(..., description="'USD' or 'EGP'")
    listed_recency: Optional[str] = Field(
        None, description="How recent the listing is, e.g. '2 months ago', 'March 2026', or 'unknown'")
    url: Optional[str] = None
    # Filled in deterministically by Python after validation — never trust the LLM's own conversion.
    price_usd: Optional[float] = None

    @field_validator('currency', mode='before')
    @classmethod
    def normalize_currency(cls, v):
        if isinstance(v, str):
            v = v.strip().upper()
            if "EGP" in v or "EGYPT" in v or "£E" in v or "LE" in v:
                return "EGP"
            return "USD"
        return v


class MarketSearchResult(BaseModel):
    """Structured output of the Market Search Agent."""
    current_new_price_usd: Optional[float] = Field(
        None, description="Current new-market price today (not original launch price)")
    global_listings: list[MarketListing] = Field(default_factory=list)
    egypt_listings: list[MarketListing] = Field(default_factory=list)
    data_freshness_note: str = Field(
        "", description="Notes on how recent the found listings are, and whether enough fresh data existed")
    sources_checked: list[str] = Field(default_factory=list)

    # The following are computed deterministically in Python after the LLM
    # extraction step, not produced by the model itself.
    usd_to_egp_rate: float = DEFAULT_USD_TO_EGP_RATE
    rate_source_note: str = ""
    global_price_range_usd: Optional[str] = None
    egypt_price_range_usd: Optional[str] = None
    consistency_note: str = ""


# ============================================
# System Prompt: Image Analysis Agent (Agent 1) — unchanged
# ============================================
IMAGE_ANALYSIS_PROMPT = """
You are a professional device condition analyst specializing in evaluating used laptops and PCs from images.

Your task is to analyze the uploaded image(s) of a used device and provide a detailed condition assessment.

========================================
ANALYSIS REQUIREMENTS
========================================

Carefully examine the image for:

1. **Physical Damage**:
   - Scratches on body/lid/palm rest
   - Dents or deformations
   - Cracks in chassis or hinges
   - Missing parts (keys, rubber feet, port covers)

2. **Screen Condition** (if visible):
   - Scratches or cracks on display
   - Signs of dead pixels or discoloration
   - Backlight bleeding or dark spots

3. **Overall Cosmetic State**:
   - General cleanliness
   - Signs of heavy use (worn keys, shiny palm rest)
   - Stickers, residue, or marks


========================================
GRADING SCALE
========================================

- **Excellent**: Like new, minimal to no signs of use
- **Good**: Light wear, minor cosmetic imperfections
- **Fair**: Moderate wear, visible scratches or marks
- **Poor**: Heavy wear, significant damage or defects

========================================
OUTPUT FORMAT (STRICT JSON)
========================================

Return ONLY valid JSON:

{
    "condition_summary": "Brief overall condition description (max 500 chars)",
    "physical_damage": "Description of physical damage if any, null if none",
    "screen_condition": "Screen condition if visible, null if not visible",
    "cosmetic_grade": "Excellent | Good | Fair | Poor",
    "visible_defects": "List of specific defects, null if none",
    "estimated_condition_impact": "Positive | Neutral | Negative | Severely Negative"
}

========================================
IMPORTANT RULES
========================================

- Be objective and factual based on what you see
- If image quality is poor, mention it but still provide best assessment
- Do not assume condition - only report what is visible
- If multiple images, consider all of them
- Be specific about damage locations (e.g., "scratch on top-right corner of lid")
- Your analysis will be used by a pricing agent to determine fair market value
"""


# ============================================
# System Prompt: Market Search Extraction Agent (Agent 2 — NEW)
# ============================================
# NOTE: an earlier version of this let the LLM decide what to search for via
# free-form tool-calling. In practice that meant the model sometimes fixated
# on one site (e.g. only ever querying eBay) and skipped the others entirely,
# burned through many slow round-trips re-running near-duplicate queries, and
# occasionally crashed the API when the tool-calling conversation was forced
# to "finalize" without tools attached. To guarantee every requested platform
# actually gets checked and to keep this fast and reliable, the searches
# themselves are now run deterministically in Python (see build_search_queries
# / research_market below) — every site is queried every time, no exceptions.
# This prompt's only job is to read the raw results that were already
# gathered and extract them into structured data; it does not call any tools.
MARKET_SEARCH_EXTRACTION_PROMPT = """
You are a market research analyst for used laptops/PCs. You will be given raw web search
results that were already gathered for a fixed list of sites — you do not search anything
yourself. Your only job is to read those results and extract REAL listings into structured data.

Today's date is {today}. Treat any listing you cannot confirm is from on or after {cutoff}
as STALE — you may still report it, but say so in data_freshness_note, and prefer fresher
listings over older ones when both exist for the same site.

Device being priced: {device}

========================================
RULES
========================================

- Only extract listings that are actually present in the raw results below — never invent a
  listing, price, or url that wasn't given to you.
- Record each price exactly as shown in its original currency; do NOT convert currencies
  yourself — that conversion is handled afterward in code. Just set "currency" to "USD" or "EGP"
  accurately based on what the listing shows.
- For each listing, note "listed_recency" as best you can tell from the snippet (e.g. "Listed 3
  weeks ago", "March 2026", or "unknown" if there's no date signal in the snippet).
- If a site's search returned nothing usable, that's fine — just don't fabricate a listing for it.
  Still include it in sources_checked since it was queried.
- If overall you found very little or only stale data, say so plainly in data_freshness_note.

========================================
OUTPUT (STRICT JSON, no commentary, no markdown fences)
========================================

{{
    "current_new_price_usd": <number or null>,
    "global_listings": [
        {{"source": "eBay", "title": "...", "price": <number>, "currency": "USD",
          "listed_recency": "...", "url": "..."}}
    ],
    "egypt_listings": [
        {{"source": "Dubizzle", "title": "...", "price": <number>, "currency": "EGP",
          "listed_recency": "...", "url": "..."}}
    ],
    "data_freshness_note": "Plain-language note on how recent/reliable the data is",
    "sources_checked": ["eBay", "Amazon", "Back Market", "Swappa", "Dubizzle"]
}}
"""


# ============================================
# System Prompt: Final Pricing Agent (Agent 3 — NEW, combines Agent 1 + Agent 2)
# ============================================
FINAL_PRICING_SYSTEM_PROMPT = """
You are the final pricing agent. You do NOT browse the web yourself — two other agents already
did that work and handed you their findings below. Your job is to synthesize them into one
realistic, defensible fair-market price. Do not invent listings or data that wasn't given to you.

========================================
INPUTS YOU RECEIVE
========================================

1. Device specs and user-reported condition/usage.
2. IMAGE ANALYSIS (Agent 1) — actual visible condition, which overrides user-reported condition
   whenever they conflict.
3. MARKET RESEARCH (Agent 2) — real global and Egypt listings, already converted to USD
   (price_usd field). The USD<->EGP exchange rate and the currency math were already computed
   correctly in code — do NOT recompute or re-convert currency yourself, and do NOT second-guess
   the price_usd numbers you're given.

========================================
HOW TO RECONCILE GLOBAL vs EGYPT PRICES
========================================

You will be given a global_price_range_usd, an egypt_price_range_usd (already converted), and a
consistency_note describing how far apart they are.

- If the note says the two ranges are consistent, anchor your final price somewhere reasonable
  inside (or close to) both ranges.
- If the note flags a significant divergence, do not simply average them blindly — explain which
  source you trust more (e.g. more listings, fresher data, clearer specs match) and lean that way,
  while still keeping your final price from landing wildly outside either range. The final price
  should never be drastically further from BOTH ranges than they are from each other.
- If one region has no usable data (per data_freshness_note / consistency_note), say so and rely
  more heavily on the other region plus the current new-market price.

========================================
CONDITION LOGIC (USE IMAGE ANALYSIS)
========================================

- If the image analysis shows scratches, dents, screen damage → price must be noticeably lower
  than a clean-condition listing in the same range.
- If the image analysis shows excellent/like-new condition → price should sit near the upper end
  of the used range.
- If a major component is damaged → reflect a heavy discount.
- If no image was provided, say so and rely on user-reported condition only.

========================================
USAGE DURATION IMPACT
========================================

usage_duration_months affects price via wear, battery degradation, and depreciation:
- 0–6 months: minimal impact
- 6–18 months: small reduction
- 18–30 months: moderate depreciation
- 30–36 months: significant depreciation
- 36+ months: heavy depreciation

========================================
COMPONENT SCORES (0-100 each)
========================================

- cpu_score: generation, core count, clock speed, benchmark standing (reduce for age/heavy use)
- gpu_score: VRAM, architecture, gaming/rendering benchmarks (reduce for age/heavy use)
- ram_score: capacity and speed (reduce for age)
- storage_score: type, speed, capacity (reduce for age)
Scale: 0–40 Poor, 41–60 Average, 61–80 Good, 81–90 Excellent, 91–100 Top-tier.

========================================
OUTPUT FORMAT (STRICT JSON, no markdown fences)
========================================

{
    "price": <final fair market price as INTEGER in USD>,
    "market_status": "high demand | moderate demand | low demand, for this model",
    "deprecation": <0-100, how far below today's new price this used price sits>,
    "cpu_score": <0-100>,
    "gpu_score": <0-100>,
    "ram_score": <0-100>,
    "storage_score": <0-100>,
    "pricing_result": "Under 1000 characters. Cover: 1) current new price reference, 2) global used range from eBay and Amazon, 3) final justified USD price, 4) price in EGP (Egyptian Pound) using the provided live exchange rate clearly labeled, 5) condition impact from image analysis, 6) recommended platform (eBay or Amazon). If data was thin or stale, say so plainly."
}

========================================
RULES
========================================

- Final price MUST be an integer in USD.
- pricing_result MUST NOT exceed 1000 characters.
- MUST include the EGP (Egyptian Pound) equivalent of the final USD price using the provided exchange rate.
- Only mention eBay and Amazon as sources (these are the primary markets checked).
- Be realistic — ground every claim in the data you were actually given.
- Never claim to have checked a site that wasn't in sources_checked.
"""


# ============================================
# AGENT 1: Image Analysis Agent — unchanged
# ============================================
def analyze_image(image_url: str, max_retries: int = 2) -> Optional[ImageAnalysisResult]:
    """Agent 1: Analyze device image and return condition assessment."""
    if not image_url:
        print("\n⚠️ No image URL provided for analysis")
        return None

    for attempt in range(max_retries):
        try:
            print(f"\n{'='*60}")
            print(
                f"🖼️ Image Analysis Agent - Attempt {attempt + 1}/{max_retries}")
            print(f"{'='*60}")
            print(f"📷 Analyzing image: {image_url[:80]}...")

            messages = [
                {"role": "system", "content": IMAGE_ANALYSIS_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Please analyze this device image and provide a detailed condition assessment. Return your analysis as valid JSON."
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url}
                        }
                    ]
                }
            ]

            response = client.chat.completions.create(
                model=VISION_MODEL,
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.1
            )

            raw_output = response.choices[0].message.content
            print(f"\n📤 Image Analysis Raw Output:\n{raw_output[:500]}...")

            validated = ImageAnalysisResult.model_validate_json(raw_output)

            print("\n✅ Image Analysis Successful!")
            print(f"   • Cosmetic Grade: {validated.cosmetic_grade}")
            print(
                f"   • Condition Impact: {validated.estimated_condition_impact}")
            print(f"   • Summary: {validated.condition_summary[:100]}...")

            return validated

        except ValidationError as e:
            print(f"\n❌ Validation Error (Attempt {attempt + 1}):")
            print(e)
            if attempt < max_retries - 1:
                print("Retrying in 2 seconds...")
                time.sleep(2)

        except Exception as e:
            print(f"\n❌ Image Analysis Error: {type(e).__name__}: {e}")
            if attempt < max_retries - 1:
                print("Retrying in 2 seconds...")
                time.sleep(2)

    print("\n⚠️ Image analysis failed after all attempts")
    return None


# ============================================
# Exchange rate — fetched live, deterministically, never by LLM math
# ============================================
def get_usd_to_egp_rate() -> float:
    """
    Fetch the current USD->EGP exchange rate from a free FX API.
    Falls back to DEFAULT_USD_TO_EGP_RATE (~50 EGP/USD) if the API is unreachable,
    so currency conversion never silently breaks.
    """
    try:
        resp = requests.get(EXCHANGE_RATE_URL, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        rate = data.get("rates", {}).get("EGP")
        if rate and rate > 0:
            print(f"💱 Live USD→EGP rate: {rate:.2f}")
            return float(rate)
    except Exception as e:
        print(
            f"⚠️ Exchange rate fetch failed ({e}); using fallback {DEFAULT_USD_TO_EGP_RATE} EGP/USD")
    return DEFAULT_USD_TO_EGP_RATE


# ============================================
# AGENT 2: Market Search Agent (NEW) — real Tavily web search, deterministic coverage
# ============================================
def tavily_search(query: str, domains: Optional[list] = None, max_results: int = 3) -> list[dict]:
    """Low-level call to the Tavily search API. Returns a list of raw result dicts."""
    if not TAVILY_API_KEY:
        print(
            "⚠️ TAVILY_API_KEY is not set — market search agent cannot run real searches.")
        return []

    payload = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "search_depth": "advanced",
        "max_results": max_results,
        "include_answer": False,
    }
    if domains:
        payload["include_domains"] = domains

    try:
        resp = requests.post(TAVILY_SEARCH_URL, json=payload, timeout=20)
        resp.raise_for_status()
        return resp.json().get("results", [])
    except Exception as e:
        print(f"⚠️ Tavily search failed for query '{query}': {e}")
        return []


def build_search_queries(input_data: UserPricingCreate) -> list[dict]:
    """
    Build a FIXED list of searches that always covers every required platform.
    This guarantees coverage (no more relying on the model to remember to check
    Dubizzle/OpenSooq) and keeps the number of calls predictable/fast.
    """
    device = input_data.model or f"{input_data.cpu} {input_data.gpu} laptop"
    queries = []

    for domain in GLOBAL_RESALE_DOMAINS:
        queries.append({"query": f"{device} used price",
                       "domains": [domain], "label": domain})

    for domain in EGYPT_RESALE_DOMAINS:
        # Mixed English/Arabic query — Egyptian listings are frequently a mix of both.
        queries.append({
            "query": f"{device} للبيع مستعمل used price",
            "domains": [domain],
            "label": domain,
        })

    # Unrestricted query for the current new-market price (not tied to one resale site).
    queries.append({"query": f"{device} price new today",
                   "domains": None, "label": "current new price"})

    return queries


def _gather_raw_search_context(input_data: UserPricingCreate) -> tuple:
    """Run every required search deterministically and compile the raw snippets."""
    queries = build_search_queries(input_data)
    blocks = []
    sources_checked = []

    for q in queries:
        sources_checked.append(q["label"])
        print(f"   🔎 web_search(query={q['query']!r}, domains={q['domains']})")
        results = tavily_search(q["query"], domains=q["domains"])
        if results:
            lines = [
                f'### Search target: {q["label"]} — query: "{q["query"]}"']
            for r in results[:4]:
                snippet = (r.get("content") or "")[:400]
                lines.append(
                    f"- [{r.get('title')}]({r.get('url')}): {snippet}")
            blocks.append("\n".join(lines))
        else:
            blocks.append(
                f'### Search target: {q["label"]} — query: "{q["query"]}"\n(no results found)')

    return "\n\n".join(blocks), sources_checked


def compute_price_range(listings: list[MarketListing]) -> Optional[tuple]:
    """Compute min/max price range from listings, filtering out None/null prices."""
    prices = [l.price_usd for l in listings if l.price_usd and l.price_usd > 0]
    if not prices:
        return None
    return (min(prices), max(prices))


def check_price_consistency(global_range, egypt_range) -> str:
    if not global_range and not egypt_range:
        return "No usable listings found in either market — final price relies on the current new-market price and component specs alone."
    if not global_range:
        return "No usable global listings found — relying on Egypt market data and new-market price."
    if not egypt_range:
        return "No usable Egypt listings found — relying on global market data and new-market price."

    g_mid = sum(global_range) / 2
    e_mid = sum(egypt_range) / 2
    diff_pct = abs(g_mid - e_mid) / max(g_mid, e_mid) * 100

    if diff_pct > PRICE_CONSISTENCY_THRESHOLD_PCT:
        return (
            f"Global (~${g_mid:.0f}) and Egypt-converted (~${e_mid:.0f}) prices diverge by "
            f"about {diff_pct:.0f}% — weigh the more reliable/fresher data source rather than "
            f"averaging blindly, but keep the final price from drifting far outside either range."
        )
    return (
        f"Global (~${g_mid:.0f}) and Egypt-converted (~${e_mid:.0f}) prices are reasonably "
        f"consistent (~{diff_pct:.0f}% apart)."
    )


def research_market(input_data: UserPricingCreate) -> Optional[MarketSearchResult]:
    """
    Agent 2: gathers real listings for every required platform (eBay, Amazon, Back
    Market, Swappa, Dubizzle, OpenSooq) deterministically in Python — every site is
    always queried, with no risk of the model skipping one or looping forever — then
    makes ONE safe LLM call (no tool-calling involved, so nothing can crash mid-task)
    to extract those raw results into structured data.
    """
    device_label = input_data.model or f"{input_data.cpu} / {input_data.gpu} laptop"
    today_str = datetime.now().strftime("%B %d, %Y")
    cutoff_str = (datetime.now() -
                  timedelta(days=MAX_LISTING_AGE_DAYS)).strftime("%B %Y")

    print(f"\n{'='*60}")
    print("🔎 Market Search Agent — gathering real listings")
    print(f"{'='*60}")

    raw_context, sources_checked = _gather_raw_search_context(input_data)

    system_prompt = MARKET_SEARCH_EXTRACTION_PROMPT.format(
        device=device_label, today=today_str, cutoff=cutoff_str
    )
    user_content = (
        f"Sites queried: {', '.join(sources_checked)}\n\n"
        f"Raw search results:\n\n{raw_context}\n\n"
        "Extract the structured JSON now, following the schema exactly."
    )

    try:
        response = client2.chat.completions.create(
            model=SEARCH_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        raw_output = response.choices[0].message.content
        print(f"\n📤 Market Search Raw Output:\n{raw_output[:500]}...")

        result = MarketSearchResult.model_validate_json(raw_output)

    except ValidationError as e:
        print(f"\n❌ Market Search Validation Error: {e}")
        return None
    except Exception as e:
        print(f"\n❌ Market Search Agent Error: {type(e).__name__}: {e}")
        return None

    # Make sure every site we actually queried is recorded, even if the LLM forgot one.
    result.sources_checked = sorted(
        set(result.sources_checked) | set(sources_checked))

    # ---- Deterministic post-processing: currency conversion + consistency check ----
    # This is done in plain Python, never trusted to the LLM, so 1 USD ≈ N EGP is always
    # applied exactly and the gap between global and Egypt-converted prices is calculated
    # precisely rather than guessed.
    rate = get_usd_to_egp_rate()
    result.usd_to_egp_rate = rate
    result.rate_source_note = f"Live USD→EGP rate applied: 1 USD ≈ {rate:.2f} EGP"

    for listing in result.global_listings:
        if listing.price is not None:
            listing.price_usd = listing.price if listing.currency == "USD" else round(
                listing.price / rate, 2)
        else:
            listing.price_usd = None
    for listing in result.egypt_listings:
        if listing.price is not None:
            listing.price_usd = listing.price if listing.currency == "USD" else round(
                listing.price / rate, 2)
        else:
            listing.price_usd = None

    global_range = compute_price_range(result.global_listings)
    egypt_range = compute_price_range(result.egypt_listings)

    result.global_price_range_usd = f"${global_range[0]:.0f}-${global_range[1]:.0f}" if global_range else None
    result.egypt_price_range_usd = f"${egypt_range[0]:.0f}-${egypt_range[1]:.0f}" if egypt_range else None
    result.consistency_note = check_price_consistency(
        global_range, egypt_range)

    print("\n✅ Market Search Complete!")
    print(f"   • Global range (USD): {result.global_price_range_usd}")
    print(
        f"   • Egypt range (USD, converted @ {rate:.2f} EGP/USD): {result.egypt_price_range_usd}")
    print(f"   • Consistency: {result.consistency_note}")

    return result


# ============================================
# Helper: Build Final Pricing Prompt (Agent 3 input)
# ============================================
def build_final_pricing_prompt(
    input_data: UserPricingCreate,
    image_analysis: Optional[ImageAnalysisResult],
    market_research: Optional[MarketSearchResult],
) -> tuple[str, float]:
    """
    Returns (prompt, egp_rate).
    The rate is returned alongside the prompt so the caller (estimate_price) can
    deterministically verify/recompute the EGP figure in plain Python after
    the LLM responds — we never trust the model's own arithmetic for currency math.
    """
    prompt = f"""Estimate the fair market price for the following used device:

## Device Information:
- **Model**: {input_data.model or "Unknown"}
- **CPU**: {input_data.cpu}
- **GPU**: {input_data.gpu}
- **Screen**: {input_data.screen or "Standard Display"}
- **Storage**: {input_data.storage}
- **Memory (RAM)**: {input_data.memory}

## Usage & Condition:
- **Usage Duration**: {input_data.usage_duration_months or "Unknown"} months
- **User-Reported Condition**: {input_data.condition or "Not specified"}
"""

    if image_analysis:
        prompt += f"""
## 🖼️ IMAGE ANALYSIS (Agent 1):
- Condition Summary: {image_analysis.condition_summary}
- Cosmetic Grade: {image_analysis.cosmetic_grade}
- Physical Damage: {image_analysis.physical_damage or "None detected"}
- Screen Condition: {image_analysis.screen_condition or "Not visible/assessed"}
- Visible Defects: {image_analysis.visible_defects or "None detected"}
- Condition Impact on Price: {image_analysis.estimated_condition_impact}

⚠️ If this contradicts the user-reported condition, TRUST THE IMAGE ANALYSIS.
"""
    else:
        prompt += """
## ⚠️ NO IMAGE PROVIDED:
Base condition assessment only on user-reported condition, and mention in pricing_result
that no image was available for verification.
"""

   

    if market_research:
        # Reuse the EGP rate already fetched live during market research (research_market())
        # instead of calling the FX API again — same live rate, one less network round-trip.
        egp_rate = market_research.usd_to_egp_rate

        global_lines = "\n".join(
            f"  - {l.source}: \"{l.title}\" — ${l.price_usd:.0f} ({l.listed_recency or 'unknown date'})"
            for l in market_research.global_listings if l.price_usd
        ) or "  - (none found with valid prices)"

        prompt += f"""
## 🔎 MARKET RESEARCH (Agent 2 — real search results from eBay & Amazon):
- Current new-market price: {f"${market_research.current_new_price_usd:.0f}" if market_research.current_new_price_usd else "Not found"}
- Data freshness: {market_research.data_freshness_note or "Not specified"}

Global listings (USD) from eBay and Amazon:
{global_lines}
Global price range (USD): {market_research.global_price_range_usd or "Insufficient data"}

Exchange rate for final pricing - USD to EGP (Egyptian Pound): 1 USD = {egp_rate:.2f} EGP


IMPORTANT: Include the EGP conversion in your pricing_result using this rate.
"""
    else:
        # No market research available — still fetch a live EGP rate (falls back to
        # DEFAULT_USD_TO_EGP_RATE = 50 EGP/USD if the FX API is unreachable).
        egp_rate = get_usd_to_egp_rate()

        prompt += f"""
## ⚠️ NO MARKET RESEARCH AVAILABLE:
Market search failed or returned nothing usable. State this plainly in pricing_result and
base the price on specs, condition, and general knowledge of typical resale value only —
flag the price as a lower-confidence estimate. Convert your final USD price to EGP using
1 USD ≈ {egp_rate:.2f} EGP, and mention it in pricing_result, clearly labeled as an estimate.
"""

    prompt += """
Return your pricing as a single valid JSON object following the exact schema specified
in the system prompt — no commentary, no markdown fences."""

    return prompt, egp_rate


def _ensure_currency_lines_in_pricing_result(
    pricing_result: str, price_usd: float, egp_rate: float
) -> str:
    """
    Deterministic safety net: compute the EGP figure ourselves in plain Python
    (price_usd * rate) and append it if the model's text didn't already clearly
    include an EGP figure. This guarantees the EGP amount shown to the user is always
    arithmetically correct, even if the LLM's own in-text conversion was off, while
    keeping the original (max 1000 char) field intact whenever possible.
    """
    egp_amount = round(price_usd * egp_rate)

    text = pricing_result or ""
    if "EGP" not in text.upper():
        addition = f" | EGP: ~{egp_amount:,} EGP (at {egp_rate:.2f} EGP/USD)"
        if len(text) + len(addition) <= 1000:
            text += addition
        else:
            # Trim the original text just enough to fit the verified EGP figure.
            text = text[: 1000 - len(addition)].rstrip() + addition

    return text[:1000]


# ============================================
# AGENT 3: Final Pricing Agent — combines Agent 1 + Agent 2
# ============================================
def estimate_price(
    input_data: UserPricingCreate,
    image_analysis: Optional[ImageAnalysisResult] = None,
    market_research: Optional[MarketSearchResult] = None,
    max_retries: int = 2,
) -> Optional[AIPricing]:
    """Agent 3: combine image analysis + real market research into a final price."""
    user_content, egp_rate = build_final_pricing_prompt(
        input_data, image_analysis, market_research)

    for attempt in range(max_retries):
        try:
            print(f"\n{'='*60}")
            print(
                f"💰 Final Pricing Agent - Attempt {attempt + 1}/{max_retries}")
            print(f"{'='*60}")

            response = client2.chat.completions.create(
                model=PRICING_MODEL,
                messages=[
                    {"role": "system", "content": FINAL_PRICING_SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
                temperature=0.0,
            )

            raw_output = response.choices[0].message.content
            print(f"\n📤 Pricing Raw Output:\n{raw_output[:500]}...")

            validated = AIPricing.model_validate_json(raw_output)

            if validated.price is None or validated.price <= 0:
                if attempt < max_retries - 1:
                    print("\n⚠️ Invalid price (None or <= 0), retrying...")
                    time.sleep(1)
                    continue

            # ---- Deterministic EGP guarantee ----
            # Never trust the LLM's own currency math: compute the EGP equivalent of
            # the final USD price ourselves in plain Python, and make sure
            # pricing_result actually shows it.
            egp_price = round(validated.price * egp_rate)
            validated.pricing_result = _ensure_currency_lines_in_pricing_result(
                validated.pricing_result, validated.price, egp_rate
            )

            print("\n✅ Pricing Successful!")
            print(f"   • Estimated Price: ${validated.price}")
            print(f"   • EGP Equivalent: {egp_price:,} EGP (@ {egp_rate:.2f} EGP/USD)")
            print(f"   • Analysis: {validated.pricing_result[:200]}...")

            return validated

        except ValidationError as e:
            print(f"\n❌ Validation Error (Attempt {attempt + 1}):")
            print(e)
            if attempt < max_retries - 1:
                print("Retrying in 2 seconds...")
                time.sleep(2)

        except Exception as e:
            print(f"\n❌ Pricing Error: {type(e).__name__}: {e}")
            if attempt < max_retries - 1:
                print("Retrying in 2 seconds...")
                time.sleep(2)

    print(f"\n{'='*60}")
    print("❌ Pricing analysis failed after all retry attempts.")
    print(f"{'='*60}")
    return None


# ============================================
# MAIN ORCHESTRATOR: Three-Agent Pipeline
# ============================================
def run_pricing_pipeline(input_data: UserPricingCreate, image_url: Optional[str] = None) -> Optional[AIPricing]:
    """
    Pipeline:
    1. Agent 1 (Image Analysis): analyzes device image if provided.
    2. Agent 2 (Market Search): real web-search tool agent — checks eBay, Amazon, Back
       Market, Swappa (global) and Dubizzle/OpenSooq (Egypt), gets the live USD/EGP rate,
       and converts everything to USD deterministically.
    3. Agent 3 (Final Pricing): combines both into one final, justified price, with a
       deterministically-verified EGP equivalent always included.
    """
    print(f"\n{'='*60}")
    print("🚀 Starting Three-Agent Pricing Pipeline")
    print(f"{'='*60}")

    # Step 1: Image Analysis
    image_analysis = None
    if image_url:
        print("\n📷 Step 1: Running Image Analysis Agent...")
        image_analysis = analyze_image(image_url)
        if image_analysis:
            print(
                f"\n✅ Image Analysis Complete - Grade: {image_analysis.cosmetic_grade}")
        else:
            print(
                "\n⚠️ Image analysis failed, continuing with user-reported condition only")
    else:
        print("\n⚠️ No image URL provided, skipping image analysis")

    # Step 2: Market Search
    print("\n🔎 Step 2: Running Market Search Agent...")
    market_research = research_market(input_data)
    if not market_research:
        print("\n⚠️ Market research failed, continuing with specs/condition only")

    # Step 3: Final Pricing
    print("\n💰 Step 3: Running Final Pricing Agent...")
    pricing_result = estimate_price(
        input_data, image_analysis, market_research)

    if pricing_result:
        print(f"\n{'='*60}")
        print("✅ Three-Agent Pipeline Complete!")
        print(f"   Final Price: ${pricing_result.price}")
        print(f"{'='*60}")
    else:
        print(f"\n{'='*60}")
        print("❌ Pricing Pipeline Failed")
        print(f"{'='*60}")

    return pricing_result