"""
All database access lives here, so moving from SQLite to Supabase Postgres + pgvector
later means rewriting this one file, not the pipeline.
"""
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

_TABLE = "creators"


def connect(db_path: Path = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def build_db(csv_path: Path = None, db_path: Path = None) -> int:
    """(Re)load the cleaned CSV into SQLite. Returns the number of creators loaded."""
    df = pd.read_csv(csv_path or config.DATA_CSV)
    with connect(db_path) as conn:
        df.to_sql(_TABLE, conn, if_exists="replace", index=False)
        conn.execute(f"CREATE INDEX IF NOT EXISTS idx_platform ON {_TABLE}(platform)")
        conn.execute("CREATE TABLE IF NOT EXISTS embeddings (creator_id TEXT, model TEXT, text_hash TEXT, vector TEXT,"
                     " PRIMARY KEY (creator_id, model))")
    return len(df)


def ensure_db():
    """Build the database on first use if it doesn't exist yet."""
    if not Path(config.DB_PATH).exists():
        build_db()


def all_creators() -> pd.DataFrame:
    ensure_db()
    with connect() as conn:
        return pd.read_sql(f"SELECT * FROM {_TABLE}", conn)


def get_creator(creator_id: str) -> dict | None:
    ensure_db()
    with connect() as conn:
        row = conn.execute(f"SELECT * FROM {_TABLE} WHERE creator_id = ? OR handle = ?",
                           (creator_id, creator_id)).fetchone()
    return dict(row) if row else None


def query_candidates(platform_costs: dict, min_followers=None, max_followers=None, max_cost=None,
                     exclude_brands=(), exclude_handles=(), exclude_niches=(), languages=(), cities=()) -> pd.DataFrame:
    """
    The hard filter, run in SQL over the whole database.

    platform_costs maps each allowed platform to its deliverables, e.g.
        {"Instagram": {"reel": 2, "story": 3}}
    A creator qualifies only if they have a price for every requested deliverable.
    Their package cost (qty x price, summed) is returned as `package_cost`.
    """
    ensure_db()
    parts, params = [], []
    for platform, items in platform_costs.items():
        cols = [(config.COST_COLUMN[d], q) for d, q in items.items()]
        cost_expr = " + ".join(f"{q} * {c}" for c, q in cols)
        has_prices = " AND ".join(f"{c} IS NOT NULL" for c, _ in cols)
        parts.append(f"SELECT *, ({cost_expr}) AS package_cost FROM {_TABLE} "
                     f"WHERE platform = ? AND {has_prices}")
        params.append(platform)
    sql = "SELECT * FROM (" + " UNION ALL ".join(parts) + ") WHERE followers IS NOT NULL AND engagement_rate IS NOT NULL"

    if min_followers:
        sql += " AND followers >= ?"; params.append(min_followers)
    if max_followers:
        sql += " AND followers <= ?"; params.append(max_followers)
    if max_cost:
        sql += " AND package_cost <= ?"; params.append(max_cost)
    for brand in exclude_brands:  # skip creators who worked with a competitor
        sql += " AND (past_brands IS NULL OR LOWER(past_brands) NOT LIKE ?)"; params.append(f"%{brand.lower()}%")
    if exclude_handles:
        marks = ",".join("?" * len(exclude_handles))
        sql += f" AND LOWER(handle) NOT IN ({marks}) AND LOWER(creator_id) NOT IN ({marks})"
        lowered = [h.lower() for h in exclude_handles]
        params += lowered + lowered
    if exclude_niches:
        sql += f" AND LOWER(niche) NOT IN ({','.join('?' * len(exclude_niches))})"
        params += [n.lower() for n in exclude_niches]
    if languages:
        sql += f" AND LOWER(language) IN ({','.join('?' * len(languages))})"
        params += [l.lower() for l in languages]
    if cities:
        sql += f" AND LOWER(city) IN ({','.join('?' * len(cities))})"
        params += [c.lower() for c in cities]

    with connect() as conn:
        return pd.read_sql(sql, conn, params=params)


def distinct_values(column: str) -> list[str]:
    ensure_db()
    with connect() as conn:
        rows = conn.execute(f"SELECT DISTINCT {column} FROM {_TABLE} WHERE {column} IS NOT NULL").fetchall()
    return [r[0] for r in rows]


# --- embedding cache (only used by the Ollama embedding backend) ---

def load_embeddings(model: str) -> dict:
    ensure_db()
    with connect() as conn:
        rows = conn.execute("SELECT creator_id, text_hash, vector FROM embeddings WHERE model = ?", (model,)).fetchall()
    return {r["creator_id"]: (r["text_hash"], np.array(json.loads(r["vector"]))) for r in rows}


def save_embeddings(model: str, items: list[tuple[str, str, np.ndarray]]):
    with connect() as conn:
        conn.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?, ?)",
                         [(cid, model, h, json.dumps(v.tolist())) for cid, h, v in items])
