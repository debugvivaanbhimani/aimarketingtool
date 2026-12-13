"""
A tiny client for any OpenAI-compatible chat endpoint: local Ollama by default,
or a customer's own OpenAI / Gemini / Groq key. No SDKs, just HTTP.

If no LLM is reachable, `available()` returns False and the rest of the app
falls back to rule-based parsing and template explanations, so it always works.
"""
import json
import re
from functools import lru_cache

import requests

from . import config


def _headers():
    h = {"Content-Type": "application/json"}
    if config.LLM_API_KEY:
        h["Authorization"] = f"Bearer {config.LLM_API_KEY}"
    return h


_json_mode = True  # switched off automatically if the model rejects it


@lru_cache
def available() -> bool:
    if config.LLM_PROVIDER == "none":
        return False
    try:
        r = requests.get(f"{config.LLM_BASE_URL}/models", headers=_headers(), timeout=2)
        if not r.ok:
            return False
        if config.LLM_PROVIDER == "openai_compatible":
            return True  # hosted APIs don't always list every model; trust the config
        # Local Ollama: only "on" if the configured model has actually been downloaded.
        return any(m.get("id") == config.LLM_MODEL for m in r.json().get("data", []))
    except requests.RequestException:
        return False


def status() -> str:
    """Human-readable mode, for the UI. Never includes the key."""
    if available():
        return f"AI on: {config.LLM_MODEL}"
    return "AI off: rule-based mode (install Ollama or add a key in .env to turn AI on)"


def chat_json(system: str, user: str, timeout: int = 180) -> dict:
    """Send one prompt and return the JSON object in the reply. Raises on failure."""
    global _json_mode
    body = {"model": config.LLM_MODEL, "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if _json_mode:
        body["response_format"] = {"type": "json_object"}
    r = requests.post(f"{config.LLM_BASE_URL}/chat/completions", headers=_headers(), json=body, timeout=timeout)
    if not r.ok and _json_mode:
        # Some models/runners don't support strict JSON mode: ask again without it
        # (the prompt still asks for JSON, and we extract it below).
        _json_mode = False
        body.pop("response_format")
        r = requests.post(f"{config.LLM_BASE_URL}/chat/completions", headers=_headers(), json=body, timeout=timeout)
    r.raise_for_status()
    text = r.json()["choices"][0]["message"]["content"]
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)  # some local models "think" out loud first
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("LLM reply contained no JSON")
    return json.loads(text[start:end + 1])
