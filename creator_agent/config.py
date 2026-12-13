"""Paths and settings. Settings come from .env (see .env.example); weights from config/weights.yaml."""
import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

CONFIG_DIR = ROOT / "config"
DATA_CSV = Path(os.getenv("CREATORS_CSV", ROOT / "data" / "clean" / "creators_clean.csv"))
DB_PATH = Path(os.getenv("CREATORS_DB", ROOT / "data" / "creators.db"))

# LLM: "auto" uses Ollama if it is running, otherwise runs without an LLM.
# Any OpenAI-compatible endpoint works (Ollama, OpenAI, Gemini, Groq, ...),
# so a customer can bring their own key without code changes.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto")  # auto | none | ollama | openai_compatible
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:4b")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")  # never printed or logged

# Embeddings: "auto" uses Ollama's embedding model if available, else TF-IDF (no download needed).
EMBEDDINGS_BACKEND = os.getenv("EMBEDDINGS_BACKEND", "auto")  # auto | tfidf | ollama
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")

# Instagram deliverables vs YouTube deliverables, and the price column for each.
DELIVERABLE_PLATFORM = {"reel": "Instagram", "post": "Instagram", "story": "Instagram",
                        "video": "YouTube", "short": "YouTube"}
COST_COLUMN = {d: f"cost_per_{d}" for d in DELIVERABLE_PLATFORM}
DEFAULT_DELIVERABLE = {"Instagram": "reel", "YouTube": "video"}


@lru_cache
def scoring_config() -> dict:
    return yaml.safe_load((CONFIG_DIR / "weights.yaml").read_text())


@lru_cache
def niche_config() -> dict:
    return yaml.safe_load((CONFIG_DIR / "niche_map.yaml").read_text())
