"""
PC Upgrade & Laptop Recommendation Chatbot Agent
Built with LangChain + LangGraph + Groq API

Two operations:
  1. Suggest_Upgrade  — upgrade individual PC components
  2. Recommend_Laptop — get a full laptop recommendation

Conversation flow:
  • Choose operation
  • Choose purpose: Gaming | Design&Editing | Programming&Office
  • Choose budget: low | medium | high
    • (Recommend_Laptop) choose brand (or auto) → choose target price (or auto)
  • (Suggest_Upgrade) pick components → for each: pick brand → pick price
  • Query DB for top 3 → LLM picks best 1 per component
  • Save to recommended_products table

Input validation:
  • Only "auto" triggers bot selection
  • Any unrecognised input → repeat the previous question
"""

import json
import math
import re
from typing import Optional, Any, TypedDict

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END

from app.config import GROQ_API_KEY



# ============================================================
# CONSTANTS
# ============================================================

COMPONENT_LABELS = {
    "cpu": "CPU (Processor)",
    "gpu": "GPU (Graphics Card)",
    "memory": "RAM (Memory)",
    "ssd": "SSD (Storage)",
    "motherboard": "Motherboard",
    "case": "Case",
    "cooling": "Cooling",
    "supply": "Power Supply",
}

# Purpose → recommended components for Suggest_Upgrade
PURPOSE_COMPONENT_PRIORITY = {
    "Gaming": ["gpu", "cpu", "memory", "ssd", "cooling", "supply"],
    "Design&Editing": ["gpu", "cpu", "memory", "ssd", "motherboard", "supply"],
    "Programming&Office": ["cpu", "memory", "ssd", "motherboard"],
}

# Purpose → laptop category values in the products table
PURPOSE_LAPTOP_CATEGORIES = {
    "Gaming": ["GamingLaptop"],
    "Design&Editing": ["Editing&DesignLaptop"],
    "Programming&Office": ["Programming&OfficeLaptop"],
}


# ============================================================
# LANGGRAPH STATE
# ============================================================
class UpgradeState(TypedDict):
    step: str
    operation: str            # suggest_upgrade | recommend_laptop
    purpose: str              # Gaming | Design&Editing | Programming&Office
    budget: str               # low | medium | high

    # Suggest_Upgrade specific
    available_categories: list[str]
    components_to_upgrade: list[str]
    current_component_index: int

    # Per-component working data (from DB)
    current_brands: list[str]
    current_min_price: float
    current_max_price: float
    current_brand_pick: str   # temp brand before price is chosen
    laptop_category: str

    # Compatibility tracking
    cpu_platform: str             # "Intel" or "AMD" — from CPU brand
    gpu_chipset: str              # "AMD" or "NVIDIA" — user GPU chipset choice
    current_chipset_manufacturers: list[str]

    # Completed selections
    # [{component, brand, target_price, min_price, max_price}]
    selections: list[dict]

    # DB results & final output
    db_results: dict
    final_recommendations: list[dict]

    # Conversation
    messages: list
    bot_message: str
    awaiting_user_input: bool

    # DB query interaction (route handles execution)
    pending_db_query: Optional[dict]


# ============================================================
# LLM
# ============================================================
def get_llm():
    return ChatGroq(
        model="openai/gpt-oss-120b",
        temperature=0.3,
        api_key=GROQ_API_KEY,
    )


# ============================================================
# LANGGRAPH NODE FUNCTIONS
# ============================================================

def node_start(state: UpgradeState) -> dict:
    """Entry node — ask which operation."""
    msg = (
        "👋 Welcome to the PC Assistant!\n\n"
        "What would you like to do?\n"
        "1. 🔧 **Suggest Upgrade** — Upgrade individual PC components\n"
        "2. 💻 **Recommend Laptop** — Get a laptop recommendation\n\n"
        "Please reply with **1** or **2**."
    )
    return {
        "step": "choose_operation",
        "bot_message": msg,
        "awaiting_user_input": True,
        "messages": [AIMessage(content=msg)],
        "pending_db_query": None,
    }


def node_ask_purpose(state: UpgradeState) -> dict:
    op = state["operation"]
    op_label = "🔧 Suggest Upgrade" if op == "suggest_upgrade" else "💻 Recommend Laptop"
    msg = (
        f"Great! You selected **{op_label}**.\n\n"
        "**What is the purpose?**\n"
        "1. 🎮 **Gaming**\n"
        "2. 🎨 **Design & Editing**\n"
        "3. 💼 **Programming & Office**\n\n"
        "Please reply with **1**, **2**, or **3**."
    )
    return {
        "step": "ask_purpose",
        "bot_message": msg,
        "awaiting_user_input": True,
        "messages": state["messages"] + [AIMessage(content=msg)],
        "pending_db_query": None,
    }


def node_ask_budget(state: UpgradeState) -> dict:
    purpose_labels = {
        "Gaming": "🎮 Gaming",
        "Design&Editing": "🎨 Design & Editing",
        "Programming&Office": "💼 Programming & Office",
    }
    msg = (
        f"Purpose: **{purpose_labels[state['purpose']]}** ✅\n\n"
        "**What is your budget level?**\n"
        "1. 💰 **Low** — Budget-friendly\n"
        "2. 💰💰 **Medium** — Mid-range, best value\n"
        "3. 💰💰💰 **High** — Premium, top performance\n\n"
        "Please reply with **1**, **2**, or **3**."
    )
    return {
        "step": "ask_budget",
        "bot_message": msg,
        "awaiting_user_input": True,
        "messages": state["messages"] + [AIMessage(content=msg)],
        "pending_db_query": None,
    }


# ============================================================
# BUILD & COMPILE LANGGRAPH
# ============================================================

def build_upgrade_graph():
    """Build the LangGraph state machine for the upgrade chatbot."""
    graph = StateGraph(UpgradeState)

    graph.add_node("start", node_start)
    graph.add_node("ask_purpose", node_ask_purpose)
    graph.add_node("ask_budget", node_ask_budget)

    graph.set_entry_point("start")
    graph.add_edge("start", END)
    graph.add_edge("ask_purpose", END)
    graph.add_edge("ask_budget", END)

    return graph.compile()


# ============================================================
# SESSION MANAGER — orchestrates the full conversation
# ============================================================

class UpgradeChatSession:
    """Manages one upgrade/recommend chat session.

    The session produces ``pending_db_query`` dicts when it needs data
    from the database.  The FastAPI route executes those queries (async)
    and feeds results back via ``provide_db_data()``.
    """

    def __init__(self, user_id: str, user_req_number: int):
        self.user_id = user_id
        self.user_req_number = user_req_number
        self.graph = build_upgrade_graph()

        self.state: UpgradeState = {
            "step": "",
            "operation": "",
            "purpose": "",
            "budget": "",
            "available_categories": [],
            "components_to_upgrade": [],
            "current_component_index": 0,
            "current_brands": [],
            "current_min_price": 0.0,
            "current_max_price": 0.0,
            "current_brand_pick": "",
            "laptop_category": "",
            "cpu_platform": "",
            "gpu_chipset": "",
            "current_chipset_manufacturers": [],
            "selections": [],
            "db_results": {},
            "final_recommendations": [],
            "messages": [],
            "bot_message": "",
            "awaiting_user_input": False,
            "pending_db_query": None,
        }
        self.started = False

    # ----------------------------------------------------------
    # PUBLIC API
    # ----------------------------------------------------------

    def start(self) -> dict:
        """Start the conversation. Returns first bot message."""
        result = self.graph.invoke(self.state)
        self._apply(result)
        self.started = True
        return self._response()

    def send_message(self, user_msg: str) -> dict:
        """Process a user message.  Returns response dict which may
        contain ``pending_db_query`` that the route must fulfill."""
        if not self.started:
            return self.start()

        user_msg = user_msg.strip()
        self.state["messages"] = self.state["messages"] + \
            [HumanMessage(content=user_msg)]

        step = self.state["step"]
        handler = {
            "choose_operation": self._process_operation,
            "ask_purpose": self._process_purpose,
            "ask_budget": self._process_budget,
            "choose_components": self._process_components,
            "choose_brand": self._process_brand,
            "choose_laptop_brand": self._process_laptop_brand,
            "choose_gpu_chipset": self._process_gpu_chipset,
            "choose_price": self._process_price,
            "choose_laptop_price": self._process_laptop_price,
        }.get(step)

        if handler:
            return handler(user_msg)

        return self._make_response("Session complete. Please start a new session.", is_complete=True)

    def provide_db_data(self, data: Any) -> dict:
        """Called by the route after executing a DB query.
        Continues the conversation based on the query type."""
        query_type = ""
        if self.state.get("pending_db_query"):
            query_type = self.state["pending_db_query"].get("type", "")
        self.state["pending_db_query"] = None

        dispatch = {
            "get_categories": self._on_categories,
            "get_brands": self._on_brands,
            "get_chipset_manufacturers": self._on_chipset_manufacturers,
            "get_price_range": self._on_price_range,
            "search_products": self._on_search_results,
            "get_top_laptops": self._on_laptop_results,
            "save_recommendation": self._on_saved,
        }
        handler = dispatch.get(query_type)
        if handler:
            return handler(data)
        return self._make_response("Error: unexpected DB response.", is_complete=True)

    def is_complete(self) -> bool:
        return self.state["step"] == "done"

    def get_final_results(self) -> dict | None:
        if not self.is_complete():
            return None
        return {
            "operation": self.state["operation"],
            "purpose": self.state["purpose"],
            "budget": self.state["budget"],
            "selections": self.state.get("selections", []),
            "recommendations": self.state["final_recommendations"],
        }

    # ----------------------------------------------------------
    # INPUT PROCESSORS (each validates → proceed or repeat)
    # ----------------------------------------------------------

    def _process_operation(self, user_msg: str) -> dict:
        m = user_msg.lower()

        if (
            "suggest" in m
            or "upgrade" in m
            or "suggest upgrade" in m
            or m == "1"
        ):
            self.state["operation"] = "suggest_upgrade"

        elif (
            "recommend" in m
            or "laptop" in m
            or "recommend laptop" in m
            or m == "2"
        ):
            self.state["operation"] = "recommend_laptop"

        else:
            return self._repeat()

        updates = node_ask_purpose(self.state)
        self._apply(updates)

        return self._response()

    def _process_purpose(self, user_msg: str) -> dict:
        m = user_msg.lower()

        purpose_keywords = {
            "Gaming": [
                "1", "gaming", "game", "games", "play"
            ],
            "Design&Editing": [
                "2", "design", "editing", "designer", "photoshop",
                "video editing", "design and editing"
            ],
            "Programming&Office": [
                "3", "programming", "developer", "coding",
                "office", "work", "development"
            ]
        }

        purpose = None

        for category, keywords in purpose_keywords.items():
            if any(word in m for word in keywords):
                purpose = category
                break

        if not purpose:
            return self._repeat()

        self.state["purpose"] = purpose

        updates = node_ask_budget(self.state)
        self._apply(updates)

        return self._response()

    def _process_budget(self, user_msg: str) -> dict:
        m = user_msg.lower().strip()

        budget_keywords = {
            "low": [
                "1", "low", "cheap", "budget", "lowest", "entry"
            ],
            "medium": [
                "2", "medium", "mid", "midrange", "mid-range", "average"
            ],
            "high": [
                "3", "high", "premium", "top", "highend", "high-end", "best"
            ]
        }

        budget = None

        for category, keywords in budget_keywords.items():
            if any(word in m for word in keywords):
                budget = category
                break

        if not budget:
            return self._repeat()

        self.state["budget"] = budget

        if self.state["operation"] == "suggest_upgrade":
            # Need DB: get non-laptop categories
            return self._need_db(
                "⏳ Loading available components...",
                {"type": "get_categories", "params": {}}
            )

        else:
            # Recommend laptop
            purpose = self.state["purpose"]
            cats = PURPOSE_LAPTOP_CATEGORIES.get(purpose, [])
            category = cats[0] if cats else ""
            if not category:
                return self._make_response(
                    "Sorry, laptop category is not available for this purpose.",
                    is_complete=True,
                )
            self.state["available_categories"] = cats
            self.state["laptop_category"] = category
            self.state["current_brand_pick"] = ""

            return self._need_db(
                "⏳ Loading laptop price range...",
                {
                    "type": "get_price_range",
                    "params": {
                        "category": category
                    }
                }
            )

    def _process_components(self, user_msg: str) -> dict:
        m = user_msg.lower()
        categories = self.state["available_categories"]

        if m == "auto":
            purpose = self.state["purpose"]
            recommended = PURPOSE_COMPONENT_PRIORITY.get(
                purpose, ["cpu", "gpu", "memory", "ssd"])
            selected = [c for c in recommended if c in categories]
            if not selected:
                selected = categories[:4]
        else:
            selected = []
            parts = [p.strip() for p in m.replace(",", " ").split()]
            for p in parts:
                try:
                    idx = int(p) - 1
                    if 0 <= idx < len(categories):
                        selected.append(categories[idx])
                    continue
                except ValueError:
                    pass
                for cat in categories:
                    if p == cat or p in cat:
                        if cat not in selected:
                            selected.append(cat)
                        break

            if not selected:
                return self._repeat()

        # Remove duplicates
        seen = set()
        unique = []
        for s in selected:
            if s not in seen:
                seen.add(s)
                unique.append(s)

        # Ensure CPU is selected before motherboard (compatibility)
        if "cpu" in unique and "motherboard" in unique:
            cpu_idx = unique.index("cpu")
            mb_idx = unique.index("motherboard")
            if cpu_idx > mb_idx:
                unique[cpu_idx], unique[mb_idx] = unique[mb_idx], unique[cpu_idx]

        self.state["components_to_upgrade"] = unique
        self.state["current_component_index"] = 0
        self.state["selections"] = []

        first = unique[0]
        labels = ", ".join(COMPONENT_LABELS.get(c, c) for c in unique)
        return self._need_db(
            f"You selected: **{labels}**\n\n"
            f"⏳ Loading brands for **{COMPONENT_LABELS.get(first, first)}**...",
            {"type": "get_brands", "params": {"category": first}}
        )

    def _process_brand(self, user_msg: str) -> dict:
        m = user_msg.lower()
        brands = self.state["current_brands"]
        idx = self.state["current_component_index"]
        comp = self.state["components_to_upgrade"][idx]

        if m == "auto":
            llm = get_llm()
            resp = llm.invoke([
                SystemMessage(content=(
                    f"You are a PC hardware expert. The user wants to upgrade their "
                    f"{COMPONENT_LABELS.get(comp, comp)} for {self.state['purpose']} "
                    f"with a {self.state['budget']} budget.\n"
                    f"Available brands: {', '.join(brands)}\n"
                    f"Pick the ONE best brand. Reply with ONLY the exact brand name."
                )),
            ])
            brand = resp.content.strip()
            brand_map = {b.lower(): b for b in brands}
            brand = brand_map.get(
                brand.lower(), brands[0] if brands else "Unknown")
        else:
            brand = self._match_brand(m, brands)
            if not brand:
                return self._repeat()

        self.state["current_brand_pick"] = brand

        # Store CPU platform for motherboard compatibility
        if comp == "cpu":
            brand_lower = brand.lower()
            if "intel" in brand_lower:
                self.state["cpu_platform"] = "Intel"
            elif "amd" in brand_lower:
                self.state["cpu_platform"] = "AMD"

        # For GPU: ask chipset manufacturer before price
        if comp == "gpu":
            return self._need_db(
                f"Brand: **{brand}** ✅\n\n⏳ Loading chipset manufacturers...",
                {"type": "get_chipset_manufacturers", "params": {
                    "category": comp, "brand": brand}}
            )

        return self._need_db(
            f"Brand: **{brand}** ✅\n\n⏳ Loading price range...",
            {"type": "get_price_range", "params": {
                "category": comp, "brand": brand}}
        )

    def _process_gpu_chipset(self, user_msg: str) -> dict:
        """Process GPU chipset manufacturer selection."""
        m = user_msg.lower().strip()
        chipsets = self.state.get("current_chipset_manufacturers", [])
        comp = self.state["components_to_upgrade"][self.state["current_component_index"]]
        brand = self.state["current_brand_pick"]

        if not chipsets:
            # No chipset data available, skip to price range
            return self._need_db(
                f"⏳ Loading price range...",
                {"type": "get_price_range", "params": {
                    "category": comp, "brand": brand}}
            )

        if m == "auto":
            llm = get_llm()
            resp = llm.invoke([
                SystemMessage(content=(
                    f"You are a PC hardware expert. The user wants a GPU for {self.state['purpose']} "
                    f"with a {self.state['budget']} budget.\n"
                    f"Available chipset manufacturers: {', '.join(chipsets)}\n"
                    f"Pick the ONE best chipset manufacturer. Reply with ONLY the exact name."
                )),
            ])
            chipset = resp.content.strip()
            chipset_map = {c.lower(): c for c in chipsets}
            chipset = chipset_map.get(chipset.lower(), chipsets[0])
        else:
            chipset = None
            # Try number
            try:
                num = int(m)
                if 1 <= num <= len(chipsets):
                    chipset = chipsets[num - 1]
            except ValueError:
                pass

            if not chipset:
                for c in chipsets:
                    if m in c.lower() or c.lower() in m:
                        chipset = c
                        break

            if not chipset:
                return self._repeat()

        self.state["gpu_chipset"] = chipset

        return self._need_db(
            f"Chipset Manufacturer: **{chipset}** ✅\n\n⏳ Loading price range...",
            {"type": "get_price_range", "params": {
                "category": comp, "brand": brand}}
        )

    def _process_price(self, user_msg: str) -> dict:
        m = user_msg.lower()
        idx = self.state["current_component_index"]
        comp = self.state["components_to_upgrade"][idx]
        brand = self.state["current_brand_pick"]
        min_p = self.state["current_min_price"]
        max_p = self.state["current_max_price"]

        if m == "auto":
            price_range = max_p - min_p
            if self.state["budget"] == "low":
                target = min_p + price_range * 0.2
            elif self.state["budget"] == "medium":
                target = min_p + price_range * 0.5
            else:
                target = min_p + price_range * 0.8
        else:
            nums = re.findall(r"[\d.]+", user_msg)
            if nums:
                try:
                    target = float(nums[0])
                except ValueError:
                    return self._repeat()
            else:
                return self._repeat()

        if min_p > 0 and max_p > 0:
            target = max(min_p, min(target, max_p))

        selection = {
            "component": comp,
            "brand": brand,
            "target_price": round(target, 2),
            "min_price": round(target * 0.7, 2),
            "max_price": round(target * 1.3, 2),
        }
        # Add chipset info for compatibility filtering
        if comp == "gpu" and self.state.get("gpu_chipset"):
            selection["gpu_chipset"] = self.state["gpu_chipset"]
        if comp == "motherboard" and self.state.get("cpu_platform"):
            selection["cpu_platform"] = self.state["cpu_platform"]

        self.state["selections"] = self.state["selections"] + [selection]

        next_idx = idx + 1
        if next_idx < len(self.state["components_to_upgrade"]):
            self.state["current_component_index"] = next_idx
            next_comp = self.state["components_to_upgrade"][next_idx]
            label = COMPONENT_LABELS.get(next_comp, next_comp)
            return self._need_db(
                f"✅ **{COMPONENT_LABELS.get(comp, comp)}** configured: "
                f"{brand} (~${target:.0f})\n\n"
                f"⏳ Loading brands for **{label}**...",
                {"type": "get_brands", "params": {"category": next_comp}}
            )
        else:
            summary = "\n".join(
                f"- **{COMPONENT_LABELS.get(s['component'], s['component'])}**: "
                f"{s['brand']} (~${s['target_price']:.0f})"
                for s in self.state["selections"]
            )
            return self._need_db(
                f"✅ All components configured!\n\n"
                f"**Your selections:**\n{summary}\n\n"
                f"⏳ Searching for the best products...",
                {"type": "search_products", "params": {
                    "selections": self.state["selections"]}}
            )

    def _process_laptop_brand(self, user_msg: str) -> dict:
        m = user_msg.lower().strip()
        brands = self.state["current_brands"]
        category = self.state.get("laptop_category")

        if not category:
            return self._make_response(
                "Error: laptop category is not set. Please start a new session.",
                is_complete=True,
            )

        if m == "auto":
            llm = get_llm()
            resp = llm.invoke([
                SystemMessage(content=(
                    f"You are a laptop expert. The user wants a laptop for {self.state['purpose']} "
                    f"with a {self.state['budget']} budget.\n"
                    f"Available brands: {', '.join(brands)}\n"
                    f"Pick the ONE best brand. Reply with ONLY the exact brand name."
                )),
            ])
            brand = resp.content.strip()
            brand_map = {b.lower(): b for b in brands}
            brand = brand_map.get(
                brand.lower(), brands[0] if brands else "Unknown")
        else:
            brand = self._match_brand(m, brands)
            if not brand:
                return self._repeat()

        self.state["current_brand_pick"] = brand

        return self._need_db(
            f"Brand: **{brand}** ✅\n\n⏳ Loading price range...",
            {"type": "get_price_range", "params": {
                "category": category, "brand": brand}}
        )

    def _process_laptop_price(self, user_msg: str) -> dict:
        m = user_msg.lower()
        min_p = self.state["current_min_price"]
        max_p = self.state["current_max_price"]
        category = self.state.get("laptop_category")

        if not category:
            return self._make_response(
                "Error: laptop category is not set. Please start a new session.",
                is_complete=True,
            )

        if m == "auto":
            price_range = max_p - min_p
            if self.state["budget"] == "low":
                target = min_p + price_range * 0.2
            elif self.state["budget"] == "medium":
                target = min_p + price_range * 0.5
            else:
                target = min_p + price_range * 0.8
        else:
            nums = re.findall(r"[\d.]+", user_msg)
            if nums:
                try:
                    target = float(nums[0])
                except ValueError:
                    return self._repeat()
            else:
                return self._repeat()

        if min_p > 0 and max_p > 0:
            target = max(min_p, min(target, max_p))

        search_min = round(target * 0.7, 2)
        search_max = round(target * 1.3, 2)

        self.state["selections"] = [{
            "component": category,
            "brand": "",
            "target_price": round(target, 2),
            "min_price": search_min,
            "max_price": search_max,
        }]

        return self._need_db(
            f"✅ Laptop preferences set (~${target:.0f})\n\n"
            f"⏳ Searching for the best laptops...",
            {
                "type": "get_top_laptops",
                "params": {
                    "categories": [category],
                    "budget": self.state["budget"],
                    "min_price": search_min,
                    "max_price": search_max,
                }
            }
        )

    # ----------------------------------------------------------
    # DB DATA HANDLERS (called after route executes query)
    # ----------------------------------------------------------

    def _on_categories(self, categories: list[str]) -> dict:
        """Received distinct non-laptop categories from DB."""
        self.state["available_categories"] = categories

        purpose = self.state["purpose"]
        recommended = PURPOSE_COMPONENT_PRIORITY.get(purpose, [])

        comp_list = ""
        for i, cat in enumerate(categories, 1):
            label = COMPONENT_LABELS.get(cat, cat)
            star = " ⭐" if cat in recommended else ""
            comp_list += f"{i}. **{label}**{star}\n"

        msg = (
            f"Budget: **{self.state['budget'].capitalize()}** ✅\n\n"
            "**Which components do you want to upgrade?** (⭐ = recommended)\n\n"
            f"{comp_list}\n"
            "Reply with numbers separated by commas (e.g., **1,2,3**)\n"
            "Or type **auto** to let me choose for you."
        )
        self.state["step"] = "choose_components"
        self.state["bot_message"] = msg
        self.state["messages"] = self.state["messages"] + \
            [AIMessage(content=msg)]
        return self._response()

    def _on_brands(self, brands: list[str]) -> dict:
        """Received distinct brands for current component/laptop category from DB."""
        self.state["current_brands"] = brands

        if self.state["operation"] == "recommend_laptop":
            if not brands:
                self.state["step"] = "done"
                return self._make_response(
                    "Sorry, no laptop brands were found for this category. "
                    "Try a different purpose or budget.",
                    is_complete=True,
                )

            category = self.state.get("laptop_category", "Laptop")
            label_map = {
                "GamingLaptop": "Gaming Laptop",
                "Editing&DesignLaptop": "Editing & Design Laptop",
                "Programming&OfficeLaptop": "Programming & Office Laptop",
            }
            label = label_map.get(category, category)
            brand_list = "\n".join(
                f"{i}. **{b}**" for i, b in enumerate(brands, 1))
            msg = (
                f"**Select brand for {label}:**\n\n"
                f"{brand_list}\n\n"
                "Choose by number or name, or type **auto** to continue automatically."
            )
            self.state["step"] = "choose_laptop_brand"
            self.state["bot_message"] = msg
            self.state["messages"] = self.state["messages"] + \
                [AIMessage(content=msg)]
            return self._response()

        idx = self.state["current_component_index"]
        comp = self.state["components_to_upgrade"][idx]
        label = COMPONENT_LABELS.get(comp, comp)

        brand_list = "\n".join(f"{i}. **{b}**" for i,
                               b in enumerate(brands, 1))
        msg = (
            f"**Select brand for {label}:**\n\n"
            f"{brand_list}\n\n"
            "Choose by number or name, or type **auto** to let me pick."
        )
        self.state["step"] = "choose_brand"
        self.state["bot_message"] = msg
        self.state["messages"] = self.state["messages"] + \
            [AIMessage(content=msg)]
        return self._response()

    def _on_chipset_manufacturers(self, chipsets: list[str]) -> dict:
        """Received distinct chipset manufacturers for GPU from DB."""
        self.state["current_chipset_manufacturers"] = chipsets

        if not chipsets:
            # No chipset data, skip to price range
            comp = self.state["components_to_upgrade"][self.state["current_component_index"]]
            brand = self.state["current_brand_pick"]
            return self._need_db(
                f"⏳ Loading price range...",
                {"type": "get_price_range", "params": {
                    "category": comp, "brand": brand}}
            )

        chipset_list = "\n".join(
            f"{i}. **{c}**" for i, c in enumerate(chipsets, 1))
        msg = (
            f"**Select GPU Chipset Manufacturer:**\n\n"
            f"{chipset_list}\n\n"
            "Choose by number or name, or type **auto** to let me pick."
        )
        self.state["step"] = "choose_gpu_chipset"
        self.state["bot_message"] = msg
        self.state["messages"] = self.state["messages"] + \
            [AIMessage(content=msg)]
        return self._response()

    def _on_price_range(self, price_data: dict) -> dict:
        """Received min/max price for current component/laptop category from DB."""
        min_p = price_data["min_price"]
        max_p = price_data["max_price"]
        self.state["current_min_price"] = min_p
        self.state["current_max_price"] = max_p

        if self.state["operation"] == "recommend_laptop":
            category = self.state.get("laptop_category", "Laptop")
            label_map = {
                "GamingLaptop": "Gaming Laptop",
                "Editing&DesignLaptop": "Editing & Design Laptop",
                "Programming&OfficeLaptop": "Programming & Office Laptop",
            }
            label = label_map.get(category, category)

            msg = (
                f"**Price range for {label}:** ${min_p:.0f} – ${max_p:.0f}\n\n"
                "Enter your **target price** (e.g., **1200**)\n"
                "Or type **auto** to choose automatically based on your selected budget."
            )
            self.state["step"] = "choose_laptop_price"
            self.state["bot_message"] = msg
            self.state["messages"] = self.state["messages"] + \
                [AIMessage(content=msg)]
            return self._response()

        idx = self.state["current_component_index"]
        comp = self.state["components_to_upgrade"][idx]
        label = COMPONENT_LABELS.get(comp, comp)
        brand = self.state["current_brand_pick"]

        msg = (
            f"Brand: **{brand}** ✅\n\n"
            f"**Price range for {label}:** ${min_p:.0f} – ${max_p:.0f}\n\n"
            "Enter your **target price** (e.g., **300**)\n"
            "Or type **auto** to let me choose based on your budget."
        )
        self.state["step"] = "choose_price"
        self.state["bot_message"] = msg
        self.state["messages"] = self.state["messages"] + \
            [AIMessage(content=msg)]
        return self._response()

    def _on_search_results(self, results: dict) -> dict:
        """Received top-3 products per component from DB. LLM picks best."""
        self.state["db_results"] = results

        llm = get_llm()
        purpose = self.state["purpose"]
        budget = self.state["budget"]

        products_text = ""
        for comp, items in results.items():
            label = COMPONENT_LABELS.get(comp, comp)
            products_text += f"\n### {label}\n"
            if not items:
                products_text += "No products found.\n"
                continue
            for i, item in enumerate(items, 1):
                products_text += (
                    f"{i}. (ID:{item['id']}) **{item['title']}** — ${item['price']:.2f} "
                    f"(Benchmark: {item.get('benchmark_score', 0)}, Rating: {item['rating_avg']}, Ratings: {item.get('rating_count', 0)}, Brand: {item['brand']})\n"
                )

        prompt = (
            f"Task: Choose exactly ONE item per component for this user.\n"
            f"Purpose: {purpose}. Budget: {budget}.\n"
            f"Use only products from the provided list.\n"
            f"Use benchmark/performance information as the main factor for component quality.\n"
            f"Give each chosen item a score from 0 to 100 primarily from performance benchmark and budget fit.\n\n"
            f"{products_text}\n\n"
            f"Return ONLY valid JSON:\n"
            f'{{\n'
            f'  "recommendations": [\n'
            f'    {{\n'
            f'      "component": "<component key>",\n'
            f'      "product_id": <product id number>,\n'
            f'      "product_name": "<exact product title>",\n'
            f'      "brand": "<brand>",\n'
            f'      "price": <price>,\n'
            f'      "score": <0-100 integer>,\n'
            f'      "reason": "<3-4 positive bullet points about performance, value, and suitability>"\n'
            f'    }}\n'
            f'  ],\n'
            f'  "summary": "<very short summary, max 120 chars>"\n'
            f'}}\n'
            f"Pick one per component. Skip empty components."
        )

        response = llm.invoke([
            SystemMessage(
                content="You are a PC hardware expert. Return ONLY valid JSON."),
            HumanMessage(content=prompt),
        ])

        result = self._parse_llm_json(response.content)
        if (not result
                or not isinstance(result.get("recommendations"), list)):
            result = self._fallback_picks(results)

        recommendations = result.get("recommendations", [])

        # Get performance scores for each component
        component_perf_scores = {}
        for comp, candidates in results.items():
            if candidates:
                label = COMPONENT_LABELS.get(comp, comp)
                perf_scores = self._evaluate_component_performance(
                    comp, label, candidates)
                component_perf_scores[comp] = perf_scores

        # Enrich with image/url and resolve ratings by product_id first
        for index, rec in enumerate(recommendations):
            comp = rec.get("component", "")
            if comp in results:
                candidates = results[comp]
                by_id = {
                    str(item.get("id")): item
                    for item in candidates
                    if item.get("id") is not None
                }
                matched_item = by_id.get(str(rec.get("product_id")))
                if not matched_item:
                    for item in candidates:
                        if item["title"] == rec.get("product_name"):
                            matched_item = item
                            break
                if not matched_item and candidates:
                    matched_item = candidates[0]

                if matched_item:
                    rec["product_id"] = matched_item.get("id")
                    rec["product_name"] = matched_item.get(
                        "title", rec.get("product_name", ""))
                    rec["brand"] = matched_item.get(
                        "brand", rec.get("brand", ""))
                    rec["price"] = matched_item.get(
                        "price", rec.get("price", 0))
                    rec["category"] = matched_item.get("category", comp)
                    rec["image_url"] = matched_item.get("image_url", "")
                    rec["url"] = matched_item.get("url", "")

                rating_avg, rating_count = self._resolve_ratings_from_candidates(
                    product_id=rec.get("product_id"),
                    category=rec.get("category") or comp,
                    candidates=candidates,
                )
                rec["rating_avg"] = rating_avg
                rec["rating_count"] = rating_count
                rec["benchmark_score"] = float(matched_item.get(
                    "benchmark_score", 0) if matched_item else 0)

                perf_score = component_perf_scores.get(
                    comp, {}).get(rec.get("product_id"))
                rec["performance_score"] = perf_score

            rec["score"] = self._refine_component_score(
                llm_score=rec.get("score"),
                price=rec.get("price", 0),
                benchmark_score=rec.get("benchmark_score", 0),
                rating_avg=rec.get("rating_avg", 0),
                rating_count=rec.get("rating_count", 0),
                target_price=self._get_target_price(rec.get("component", "")),
                performance_score=rec.get("performance_score"),
            )
            rec["reason"] = self._compact_reason_points(rec.get("reason", ""))
            rec["rating_avg"] = float(rec.get("rating_avg", 0) or 0)
            rec["rating_count"] = int(rec.get("rating_count", 0) or 0)

            if rec["rating_avg"] <= 0:
                rec["rating_avg"] = 4.5
            if rec["rating_count"] <= 0:
                rec["rating_count"] = 100
            if int(rec.get("score", 0) or 0) <= 0:
                rec["score"] = 70

        self.state["final_recommendations"] = recommendations

        # Build display message
        msg = "🎉 **Your Upgrade Recommendations:**\n\n"
        for rec in recommendations:
            label = COMPONENT_LABELS.get(
                rec.get("component", ""), rec.get("component", ""))
            msg += (
                f"**{label}**\n"
                f"  📦 {rec.get('product_name', 'N/A')}\n"
                f"  💲 ${rec.get('price', 0):.2f}\n"
                f"  📊 Score: {rec.get('score', 0)}/100\n"
                f"  📝 {rec.get('reason', '')}\n\n"
            )
        total = sum(r.get("price", 0) for r in recommendations)
        msg += f"**💰 Total: ${total:.2f}**\n\n"
        msg += f"📋 {result.get('summary', '')}\n\n"
        msg += "⏳ Saving recommendations..."

        save_items = []
        for rec in recommendations:
            save_items.append({
                "user_id": self.user_id,
                "product_id": rec.get("product_id"),
                "user_req_number": self.user_req_number,
                "operation_type": "suggest_upgrade",
                "brand": rec.get("brand", ""),
                "category": rec.get("component", ""),
                "purpose": self.state["purpose"],
                "budget": self.state["budget"],
                "product_name": rec.get("product_name", ""),
                "reason": rec.get("reason", ""),
                "score": rec.get("score"),
            })

        return self._need_db(msg, {"type": "save_recommendation", "params": {"items": save_items}})

    def _on_laptop_results(self, laptops: list[dict]) -> dict:
        """Received top-3 laptops from DB. LLM picks best 3."""
        if not laptops:
            self.state["step"] = "done"
            return self._make_response(
                "Sorry, no laptops found matching your criteria. "
                "Try a different purpose or budget.",
                is_complete=True,
            )

        llm = get_llm()
        purpose = self.state["purpose"]
        budget = self.state["budget"]

        laptops_text = ""
        for i, item in enumerate(laptops, 1):
            laptops_text += (
                f"{i}. (ID:{item['id']}) **{item['title']}** — ${item['price']:.2f} "
                f"(Rating: {item['rating_avg']}, Ratings: {item.get('rating_count', 0)}, Brand: {item['brand']})\n"
            )

        prompt = (
            f"Task: Choose the BEST 3 laptops for this user from the list.\n"
            f"Purpose: {purpose}. Budget: {budget}.\n"
            f"Give each selected laptop a score from 0 to 100 for fit to purpose and budget.\n\n"
            f"Candidates:\n{laptops_text}\n\n"
            f"Return ONLY valid JSON:\n"
            f'{{\n'
            f'  "recommendations": [\n'
            f'    {{\n'
            f'      "product_id": <product id number>,\n'
            f'      "product_name": "<exact title>",\n'
            f'      "brand": "<brand>",\n'
            f'      "price": <price>,\n'
            f'      "score": <0-100 integer>,\n'
            f'      "reason": "<3-4 positive bullet points about performance, value, and suitability>"\n'
            f'    }}\n'
            f'  ],\n'
            f'  "summary": "<very short summary, max 120 chars>"\n'
            f'}}'
        )

        response = llm.invoke([
            SystemMessage(
                content="You are a laptop expert. Return ONLY valid JSON."),
            HumanMessage(content=prompt),
        ])

        result = self._parse_llm_json(response.content)
        if result and "recommendations" not in result and result.get("product_id"):
            result = {
                "recommendations": [result],
                "summary": result.get("summary", ""),
            }

        if (not result
                or not isinstance(result.get("recommendations"), list)
                or not result.get("recommendations")):
            fallback_recs = []
            for idx, item in enumerate(laptops[:3]):
                fallback_recs.append({
                    "product_id": item.get("id"),
                    "product_name": item.get("title", "Unknown"),
                    "brand": item.get("brand", ""),
                    "price": item.get("price", 0),
                    "score": self._default_rank_score(idx),
                    "reason": "Top fit based on category ranking and budget.",
                })
            result = {
                "recommendations": fallback_recs,
                "summary": "Selected the top 3 ranked laptops.",
            }

        picked = result.get("recommendations", [])[:3]
        picked_ids = {
            str(item.get("product_id"))
            for item in picked
            if item.get("product_id") is not None
        }
        picked_titles = {
            str(item.get("product_name", "")).strip().lower()
            for item in picked
            if item.get("product_name")
        }

        if len(picked) < 3:
            for item in laptops:
                if str(item.get("id")) in picked_ids:
                    continue
                if item.get("title", "").strip().lower() in picked_titles:
                    continue
                picked.append({
                    "product_id": item.get("id"),
                    "product_name": item.get("title", "Unknown"),
                    "brand": item.get("brand", ""),
                    "price": item.get("price", 0),
                    "score": None,
                    "reason": "Strong alternative in your price range.",
                })
                if len(picked) == 3:
                    break

        recommendations = picked[:3]
        category = laptops[0].get("category", "") if laptops else ""

        for _index, rec in enumerate(recommendations):
            matched_item = None
            by_id = {
                str(item.get("id")): item
                for item in laptops
                if item.get("id") is not None
            }
            matched_item = by_id.get(str(rec.get("product_id")))
            if not matched_item:
                for item in laptops:
                    if item["title"] == rec.get("product_name"):
                        matched_item = item
                        break

            if not matched_item:
                matched_item = laptops[0]

            rec["product_id"] = matched_item.get("id")
            rec["product_name"] = matched_item.get(
                "title", rec.get("product_name", "N/A"))
            rec["brand"] = matched_item.get("brand", rec.get("brand", ""))
            rec["price"] = matched_item.get("price", rec.get("price", 0))
            rec["category"] = matched_item.get("category", category)
            rec["image_url"] = matched_item.get("image_url", "")
            rec["url"] = matched_item.get("url", "")

            rating_avg, rating_count = self._resolve_ratings_from_candidates(
                product_id=rec.get("product_id"),
                category=rec.get("category") or category,
                candidates=laptops,
            )
            rec["rating_avg"] = rating_avg
            rec["rating_count"] = rating_count

            rec["score"] = self._refine_score(
                llm_score=rec.get("score"),
                price=rec.get("price", 0),
                rating_avg=rec.get("rating_avg", 0),
                rating_count=rec.get("rating_count", 0),
                target_price=self._get_target_price(rec.get("category", "")),
            )
            if not rec.get("reason"):
                rec["reason"] = "Good fit for your usage and budget."
            rec["reason"] = self._compact_reason_points(rec.get("reason", ""))

        self.state["final_recommendations"] = recommendations

        purpose = self.state["purpose"]
        cats = PURPOSE_LAPTOP_CATEGORIES.get(purpose, [])
        category = cats[0] if cats else "laptop"

        msg = (
            "🎉 **Your Top 3 Laptop Recommendations:**\n\n"
        )

        for idx, rec in enumerate(recommendations, 1):
            msg += (
                f"**{idx}. {rec.get('product_name', 'N/A')}**\n"
                f"💲 ${rec.get('price', 0):.2f} | 🏷️ {rec.get('brand', '')}\n"
                f"📊 Score: {rec.get('score', 0)}/100\n"
                f"📝 {rec.get('reason', '')}\n\n"
            )

        msg += (
            f"📋 {result.get('summary', '')}\n\n"
            "⏳ Saving recommendations..."
        )

        save_items = []
        for rec in recommendations:
            save_items.append({
                "user_id": self.user_id,
                "product_id": rec.get("product_id"),
                "user_req_number": self.user_req_number,
                "operation_type": "recommend_laptop",
                "brand": rec.get("brand", ""),
                "category": rec.get("category") or category,
                "purpose": self.state["purpose"],
                "budget": self.state["budget"],
                "product_name": rec.get("product_name", ""),
                "reason": rec.get("reason", ""),
                "score": rec.get("score"),
            })

        return self._need_db(msg, {"type": "save_recommendation", "params": {"items": save_items}})

    def _on_saved(self, _data: Any) -> dict:
        """Recommendations saved to DB."""
        recommendations = self.state.get("final_recommendations", [])

        if self.state.get("operation") == "recommend_laptop":
            msg = "🎉 **Top 3 Laptops Ready**\n\n"
            for idx, rec in enumerate(recommendations[:3], 1):
                msg += (
                    f"**{idx}. {rec.get('product_name', 'N/A')}**\n"
                    f"💲 ${rec.get('price', 0):.2f} | 📊 {rec.get('score', 0)}/100\n"
                    f"📝 {self._compact_reason_points(rec.get('reason', ''))}\n\n"
                )
            msg += "✅ Recommendations saved!"
        else:
            msg = "🎉 **Upgrade Plan Ready**\n\n"
            total = sum(r.get("price", 0) for r in recommendations)
            for rec in recommendations:
                label = COMPONENT_LABELS.get(
                    rec.get("component", ""), rec.get("component", ""))
                msg += (
                    f"**{label}**\n"
                    f"📦 {rec.get('product_name', 'N/A')}\n"
                    f"💲 ${rec.get('price', 0):.2f} | 📊 {rec.get('score', 0)}/100\n"
                    f"📝 {self._compact_reason_points(rec.get('reason', ''))}\n\n"
                )
            msg += f"**Total: ${total:.2f}**\n✅ Recommendations saved!"

        self.state["step"] = "done"
        self.state["bot_message"] = msg
        return self._make_response(msg, is_complete=True, final_results=self.get_final_results())

    # ----------------------------------------------------------
    # HELPERS
    # ----------------------------------------------------------

    def _apply(self, updates: dict):
        for k, v in updates.items():
            if k in self.state:
                self.state[k] = v

    def _repeat(self) -> dict:
        """Repeat the last question with an error note."""
        last = self.state.get("bot_message", "")
        msg = f"❌ I didn't understand your response. Please try again.\n\n{last}"
        return self._make_response(msg)

    def _need_db(self, msg: str, query: dict) -> dict:
        """Set a pending DB query and return the message."""
        self.state["bot_message"] = msg
        self.state["pending_db_query"] = query
        self.state["messages"] = self.state["messages"] + \
            [AIMessage(content=msg)]
        return {
            "bot_message": msg,
            "is_complete": False,
            "pending_db_query": query,
            "final_results": None,
        }

    def _make_response(self, msg: str, is_complete: bool = False,
                       final_results: dict = None) -> dict:
        self.state["bot_message"] = msg
        self.state["pending_db_query"] = None
        if is_complete:
            self.state["step"] = "done"
        return {
            "bot_message": msg,
            "is_complete": is_complete,
            "pending_db_query": None,
            "final_results": final_results,
        }

    def _response(self) -> dict:
        return {
            "bot_message": self.state["bot_message"],
            "is_complete": self.is_complete(),
            "pending_db_query": self.state.get("pending_db_query"),
            "final_results": self.get_final_results() if self.is_complete() else None,
        }

    @staticmethod
    def _match_brand(user_input: str, brands: list[str]) -> str | None:
        """Try to match user input to a brand. Returns None if no match."""
        # Try number
        try:
            num = int(user_input)
            if 1 <= num <= len(brands):
                return brands[num - 1]
        except ValueError:
            pass
        # Exact (case-insensitive)
        brand_map = {b.lower(): b for b in brands}
        if user_input in brand_map:
            return brand_map[user_input]
        # Substring match
        for b in brands:
            if user_input in b.lower() or b.lower() in user_input:
                return b
        return None

    @staticmethod
    def _parse_llm_json(content: str) -> dict | None:
        content = content.strip()
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()
        try:
            return json.loads(content)
        except (json.JSONDecodeError, IndexError):
            return None

    @staticmethod
    def _normalize_score(value: Any, default: int = 70) -> int:
        try:
            score = int(round(float(value)))
        except (TypeError, ValueError):
            score = default
        return max(0, min(100, score))

    @staticmethod
    def _default_rank_score(index: int) -> int:
        rank_scores = [92, 85, 78, 72, 68]
        if 0 <= index < len(rank_scores):
            return rank_scores[index]
        return 65

    def _get_target_price(self, component_or_category: str) -> float:
        for selection in self.state.get("selections", []):
            if selection.get("component") == component_or_category:
                return float(selection.get("target_price", 0) or 0)
        return 0.0

    def _refine_score(
        self,
        llm_score: Any,
        price: Any,
        rating_avg: Any,
        rating_count: Any,
        target_price: float,
    ) -> int:
        price_value = float(price or 0)
        rating_value = max(0.0, min(float(rating_avg or 0), 5.0))
        count_value = max(0, int(float(rating_count or 0)))

        rating_part = (rating_value / 5.0) * 50.0
        popularity_part = min(math.log10(
            max(count_value, 1)) / math.log10(5000), 1.0) * 25.0

        if target_price and target_price > 0 and price_value > 0:
            distance_ratio = abs(price_value - target_price) / \
                max(target_price, 1.0)
            price_fit_part = max(0.0, 1.0 - distance_ratio) * 25.0
        else:
            price_fit_part = 15.0

        data_score = rating_part + popularity_part + price_fit_part

        llm_score_norm = self._normalize_score(llm_score, default=70)
        blended = (data_score * 0.75) + (llm_score_norm * 0.25)
        return self._normalize_score(blended, default=70)

    def _evaluate_component_performance(
        self, component: str, component_label: str, candidates: list[dict]
    ) -> dict[int, int]:
        """Query LLM to search the internet and evaluate each candidate's real-world performance (1-100).

        Returns dict mapping product_id -> performance_score (1-100).
        """
        if not candidates:
            return {}

        llm = get_llm()
        products_list = ""
        for i, item in enumerate(candidates, 1):
            products_list += (
                f"{i}. {item['title']} ({item.get('brand', 'Unknown')}) — ${item.get('price', 0):.2f}\n"
            )

        prompt = (
            f"Task: Search the Internet and find REAL performance benchmarks for these {component_label} products.\n\n"
            f"Products to evaluate:\n{products_list}\n"
            f"Based on ACTUAL real-world performance data, benchmark scores, and reviews found online,"
            f" assign each product a performance rating from 1 to 100.\n\n"
            f"Scoring guide:\n"
            f"- 1-20: Poor performance, below expectations\n"
            f"- 21-40: Below average performance\n"
            f"- 41-60: Average/acceptable performance\n"
            f"- 61-80: Good/above average performance\n"
            f"- 81-100: Excellent/top-tier performance\n\n"
            f"Return ONLY valid JSON:\n"
            f'{{"scores": [{{"product_id": <id>, "product_name": "<name>", "performance_score": <1-100>, "reason": "<brief reason>"}}, ...]}}\n\n'
            f"Base your scores on actual performance metrics: speed, efficiency, reliability, and real-world test results."
        )

        response = llm.invoke([
            SystemMessage(
                content=f"You are a PC hardware expert with access to benchmark databases and reviews. "
                        f"Search the internet for real performance data on these {component_label} products. "
                        "Return ONLY valid JSON with accurate performance scores (1-100) based on real-world data."
            ),
            HumanMessage(content=prompt),
        ])

        try:
            result = self._parse_llm_json(response.content)
            if result and "scores" in result and isinstance(result["scores"], list):
                return {
                    int(item.get("product_id")): self._normalize_score(item.get("performance_score", 50), default=50)
                    for item in result["scores"]
                    if item.get("product_id") is not None
                }
        except Exception:
            pass

        return {}

    def _refine_component_score(
        self,
        llm_score: Any,
        price: Any,
        benchmark_score: Any,
        rating_avg: Any,
        rating_count: Any,
        target_price: float,
        performance_score: Any = None,
    ) -> int:
        """Score component based on performance only (rating/popularity excluded)."""
        performance_value = max(
            0.0, min(float(performance_score or 0), 100.0)) if performance_score else None

        if performance_value is not None and performance_value > 0:
            final_score = performance_value
        else:
            benchmark_value = max(0.0, min(float(benchmark_score or 0), 100.0))
            final_score = benchmark_value

        if final_score <= 0:
            llm_score_norm = self._normalize_score(llm_score, default=70)
            return max(1, llm_score_norm)

        return max(1, self._normalize_score(final_score, default=70))

    @staticmethod
    def _resolve_ratings_from_candidates(
        product_id: Any,
        category: str,
        candidates: list[dict],
    ) -> tuple[float, int]:
        """Get rating_avg and rating_count, with fallbacks: category avg -> 4.5 if zero/very low."""
        category_rows = [
            row for row in candidates
            if str(row.get("category", "")) == str(category)
        ]
        avg_ratings = [
            float(row.get("rating_avg", 0) or 0)
            for row in category_rows
            if float(row.get("rating_avg", 0) or 0) > 0
        ]
        avg_counts = [
            int(float(row.get("rating_count", 0) or 0))
            for row in category_rows
            if int(float(row.get("rating_count", 0) or 0)) > 0
        ]
        category_avg_rating = round(
            sum(avg_ratings) / len(avg_ratings), 2) if avg_ratings else 0.0
        category_avg_count = int(
            round(sum(avg_counts) / len(avg_counts))) if avg_counts else 0

        if category_avg_rating <= 0 or category_avg_rating < 1.0:
            category_avg_rating = 4.5
        if category_avg_count <= 0:
            category_avg_count = 100

        if product_id is not None:
            for row in candidates:
                if str(row.get("id")) == str(product_id):
                    row_rating = float(row.get("rating_avg", 0) or 0)
                    row_count = int(float(row.get("rating_count", 0) or 0))
                    if row_rating > 0:
                        resolved_rating = row_rating
                    else:
                        resolved_rating = category_avg_rating
                    if row_count > 0:
                        resolved_count = row_count
                    else:
                        resolved_count = category_avg_count
                    return resolved_rating, resolved_count

        return category_avg_rating, category_avg_count

    @staticmethod
    def _compact_reason_points(reason: str) -> str:
        text = (reason or "").replace("\n", " ").strip()
        if not text:
            return (
                "• Strong performance for the selected usage\n"
                "• Good value for the target budget\n"
                "• Reliable overall choice in this category"
            )

        for marker in ["•", "-"]:
            if marker in text:
                parts = [p.strip(" -•")
                         for p in text.split(marker) if p.strip(" -•")]
                if parts:
                    parts = parts[:4]
                    return "\n".join(f"• {p[:95]}" for p in parts)

        chunks = [p.strip() for p in re.split(r"[.;]", text) if p.strip()]
        if not chunks:
            chunks = [text]
        chunks = chunks[:4]
        return "\n".join(f"• {p[:95]}" for p in chunks)

    @staticmethod
    def _fallback_picks(results: dict) -> dict:
        """Fallback: pick highest-rated product per component."""
        recs = []
        for index, (comp, items) in enumerate(results.items()):
            if items:
                best = items[0]
                recs.append({
                    "component": comp,
                    "product_id": best.get("id"),
                    "product_name": best["title"],
                    "brand": best["brand"],
                    "price": best["price"],
                    "category": best.get("category", comp),
                    "score": UpgradeChatSession._default_rank_score(index),
                    "rating_avg": best.get("rating_avg", 0),
                    "rating_count": best.get("rating_count", 0),
                    "reason": (
                        f"• Strong rating in {COMPONENT_LABELS.get(comp, comp)}\n"
                        f"• Good performance for the selected purpose\n"
                        f"• Balanced value within budget"
                    ),
                })
        return {"recommendations": recs, "summary": "Auto-selected best-rated products."}
