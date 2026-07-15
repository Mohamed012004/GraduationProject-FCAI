"""
Centralized application configuration.
"""

import os
from dotenv import load_dotenv

load_dotenv()


# ── Database (Neon PostgreSQL) ─────────────────────────────
DATABASE_URL = os.getenv(
    "DATABASE_URL"
)
# ── Groq AI ─────────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY")

# ── Cloudinary ──────────────────────────────────────────────
CLOUD_NAME = os.getenv("CLOUD_NAME")
CLOUDINARY_API_KEY = os.getenv("API_KEY")
CLOUDINARY_API_SECRET = os.getenv("API_SECRET")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")