"""
The three tools the agent uses. Plain functions: the pipeline, CLI and UI all call these.

  search_creators(brief)          hard filter (SQL) -> semantic match -> score; widens filters if too few results
  get_creator(id_or_handle)       one full record
  build_package(ids, brief)       costs a set of creators in code; never trusts LLM maths
"""
from dataclasses import dataclass, field

import pandas as pd

from . import config, scoring, storage
from .brief import Brief


@dataclass
class SearchResult:
    candidates: pd.DataFrame          # scored, best first
    notes: list[str] = field(default_factory=list)   # what the agent widened, for the user
    filters_used: dict = field(default_factory=dict)


def _filters(brief: Brief, cost_share: float) -> dict:
    cap = brief.budget_total * cost_share if brief.budget_total else None
    if brief.max_cost_per_creator:
        cap = min(cap, brief.max_cost_per_creator) if cap else brief.max_cost_per_creator
    return dict(platform_costs=brief.platform_deliverables(), min_followers=brief.min_followers,
                max_followers=brief.max_followers, max_cost=cap, exclude_brands=brief.exclusions.brands,
                exclude_handles=brief.exclusions.handles, exclude_niches=brief.exclusions.niches,
                languages=brief.languages, cities=brief.creator_cities)


def search_creators(brief: Brief) -> SearchResult:
    cfg = config.scoring_config()
    need = cfg["min_results_before_widening"]
    filters = _filters(brief, cfg["max_budget_share_per_creator"])
    found = storage.query_candidates(**filters)
    notes = []

    # Widen step by step until there are enough candidates. Never relaxed:
    # platform, budget, exclusions (those are the client's hard rules).
    # Order: relax our own defaults first, the user's explicit asks last.
    steps = [
        ("max_cost", brief.max_cost_per_creator or brief.budget_total,
         "let one creator take more than the default share of the budget"),
        ("languages", [], "dropped the language filter"),
        ("cities", [], "dropped the creator-city filter"),
        ("max_followers", None, "removed the maximum follower count"),
        ("min_followers", None, "removed the minimum follower count"),
    ]
    for key, relaxed, message in steps:
        if len(found) >= need:
            break
        if filters.get(key) in (None, [], relaxed):
            continue
        filters[key] = relaxed
        found = storage.query_candidates(**filters)
        notes.append(f"Only a few creators matched, so I {message} ({len(found)} candidates now).")

    return SearchResult(scoring.score(found, brief), notes, filters)


def get_creator(id_or_handle: str) -> dict | None:
    return storage.get_creator(id_or_handle)


def build_package(creator_ids: list[str], brief: Brief) -> dict:
    """Cost out a set of creators for the brief's deliverables. All maths in code."""
    lines, total = [], 0.0
    for cid in creator_ids:
        c = storage.get_creator(cid)
        if not c:
            continue
        items = brief.platform_deliverables().get(c["platform"], {})
        cost = 0.0
        for d, q in items.items():
            price = c.get(config.COST_COLUMN[d])
            if price is None or pd.isna(price):
                cost = None
                break
            cost += q * float(price)
        lines.append({"creator_id": c["creator_id"], "handle": c["handle"], "deliverables": items, "cost": cost})
        total += cost or 0
    budget = brief.budget_total or 0
    return {"lines": lines, "total": total, "budget": budget, "remaining": budget - total,
            "within_budget": total <= budget, "currency": brief.currency}
