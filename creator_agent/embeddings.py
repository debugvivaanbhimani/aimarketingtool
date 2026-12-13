"""
Semantic matching: how well does each creator's profile fit the brief?

Two backends, chosen automatically (override with EMBEDDINGS_BACKEND in .env):
  - "ollama": real embeddings from a local Ollama model (nomic-embed-text). Understands meaning.
  - "tfidf":  keyword similarity, no download needed. The brief is first expanded with related
              niche names from config/niche_map.yaml, so "clean beauty" still finds "Skincare".
"""
import hashlib
from functools import lru_cache

import numpy as np
import pandas as pd
import requests
from sklearn.feature_extraction.text import TfidfVectorizer

from . import config, storage


def profile_text(r: dict) -> str:
    """A short text profile of one creator, built only from fields that exist."""
    def ok(v):
        return v is not None and not (isinstance(v, float) and np.isnan(v)) and str(v).strip() != ""
    parts = [f"{r['niche']} creator on {r['platform']}." if ok(r.get("niche")) else f"Creator on {r['platform']}."]
    if ok(r.get("content_style")):
        parts.append(f"Content: {r['content_style']}.")
    if ok(r.get("language")):
        parts.append(f"Language: {r['language']}.")
    if ok(r.get("audience_age")):
        parts.append(f"Audience mostly aged {r['audience_age']}.")
    if ok(r.get("past_brands")):
        parts.append(f"Past brands: {r['past_brands']}.")
    return " ".join(parts)


def expand_query(query: str) -> str:
    """Add standard niche names related to words in the brief (e.g. 'serum' -> 'Skincare')."""
    q = query.lower()
    cfg = config.niche_config()
    extra = []
    for term, niches in cfg["related_terms"].items():
        if term in q:
            extra += niches
    for raw, std in cfg["mapping"].items():
        if raw in q:
            extra.append(std)
    # Repeat the niche names so they weigh more than incidental words.
    return query + (" " + " ".join(extra)) * 2


@lru_cache
def _ollama_ready() -> bool:
    try:
        r = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=2)
        return r.ok and any(m["name"].startswith(config.EMBED_MODEL) for m in r.json().get("models", []))
    except requests.RequestException:
        return False


def backend() -> str:
    if config.EMBEDDINGS_BACKEND in ("tfidf", "ollama"):
        return config.EMBEDDINGS_BACKEND
    return "ollama" if _ollama_ready() else "tfidf"


# nomic-embed-text is trained with these task prefixes; other models simply ignore them.
_DOC_PREFIX, _QUERY_PREFIX = "search_document: ", "search_query: "


def _ollama_embed(texts: list[str]) -> np.ndarray:
    r = requests.post(f"{config.OLLAMA_URL}/api/embed", json={"model": config.EMBED_MODEL, "input": texts}, timeout=300)
    r.raise_for_status()
    return np.array(r.json()["embeddings"], dtype=float)


def _ollama_profiles(df: pd.DataFrame) -> np.ndarray:
    """Embeddings for these creators, computed once and cached in the database."""
    cache = storage.load_embeddings(config.EMBED_MODEL)
    texts = {r["creator_id"]: profile_text(r) for r in df.to_dict("records")}
    hashes = {cid: hashlib.sha1(t.encode()).hexdigest() for cid, t in texts.items()}
    todo = [cid for cid in texts if cid not in cache or cache[cid][0] != hashes[cid]]
    for i in range(0, len(todo), 64):
        batch = todo[i:i + 64]
        vecs = _ollama_embed([_DOC_PREFIX + texts[c] for c in batch])
        storage.save_embeddings(config.EMBED_MODEL, [(c, hashes[c], v) for c, v in zip(batch, vecs)])
        cache.update({c: (hashes[c], v) for c, v in zip(batch, vecs)})
    return np.vstack([cache[cid][1] for cid in df["creator_id"]])


def _cosine(matrix: np.ndarray, vec: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1) * (np.linalg.norm(vec) or 1)
    return (matrix @ vec) / np.where(norms == 0, 1, norms)


def similarity(query: str, df: pd.DataFrame) -> np.ndarray:
    """Similarity (roughly 0..1) between the brief text and each creator row in df."""
    if df.empty:
        return np.array([])
    if not query.strip():
        return np.full(len(df), 0.5)  # nothing to match on: everyone is equally neutral
    if backend() == "ollama":
        try:
            return _cosine(_ollama_profiles(df), _ollama_embed([_QUERY_PREFIX + query])[0])
        except requests.RequestException:
            pass  # Ollama went away mid-run: fall back to TF-IDF
    texts = [profile_text(r) for r in df.to_dict("records")]
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit(texts + [query])
    sims = (vec.transform(texts) @ vec.transform([expand_query(query)]).T).toarray().ravel()
    return sims
