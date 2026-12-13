"""
Turn scored candidates into a shortlist with reasons, trade-offs and a budget split.

  - With an LLM: the top ~30 candidates (with their numbers) go to the LLM, which reranks
    them and writes a one-line reason each, plus trade-offs. Unknown IDs are dropped.
  - Without an LLM: rank by score and write reasons from the score components.
Either way the budget split is computed here, in code: creators are added in ranked order
while their package still fits in the remaining budget.
"""
from datetime import date

import pandas as pd

from . import config, llm
from .brief import Brief


def inr(x: float) -> str:
    """Indian-style rupees: 250000 -> ₹2,50,000."""
    s = f"{int(round(x)):d}"
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = f"{head},{tail}"
    return f"₹{s}"


def _days_old(d) -> int | None:
    try:
        return (date.today() - date.fromisoformat(str(d))).days
    except ValueError:
        return None


def as_of(d) -> str:
    return str(d) if _days_old(d) is not None else "unknown"


def template_reason(r: pd.Series) -> str:
    bits = []
    if r["score_fit"] >= 0.6:
        bits.append(f"strong fit ({r['niche']}: {r['content_style']})")
    else:
        bits.append(f"{r['niche']} creator ({r['content_style']})")
    eng = r["score_engagement"]
    if eng >= 0.75:
        bits.append(f"engagement in the top {max(1, round((1 - eng) * 100))}% of {r['tier']} {r['platform']} creators")
    elif eng < 0.35:
        bits.append(f"below-average engagement for a {r['tier']} creator")
    bits.append(f"{inr(r['cost_per_engagement'])} per expected engagement")
    if pd.notna(r.get("score_audience")) and r["score_audience"] >= 0.75:
        bits.append("audience matches the target")
    text = "; ".join(bits)
    return text[0].upper() + text[1:] + "."


def template_tradeoffs(chosen: pd.DataFrame, pool: pd.DataFrame) -> list[str]:
    out = []
    if chosen.empty:
        return out
    top_eng = chosen.loc[chosen["score_engagement"].idxmax()]
    cheap = chosen.loc[chosen["cost_per_engagement"].idxmin()]
    big = chosen.loc[chosen["followers"].idxmax()]
    out.append(f"{big['handle']} brings the most reach ({int(big['followers']):,} followers) but costs {inr(big['package_cost'])}.")
    if cheap["handle"] != big["handle"]:
        out.append(f"{cheap['handle']} is the best value ({inr(cheap['cost_per_engagement'])} per engagement).")
    if top_eng["handle"] not in (cheap["handle"], big["handle"]):
        out.append(f"{top_eng['handle']} has the strongest engagement for their size.")
    nano = chosen[chosen["tier"] == "nano"]
    if len(nano):
        out.append(f"{len(nano)} nano creator(s): high engagement, but small reach each.")
    stale = [h for h, d in zip(chosen["handle"], chosen["last_updated"]) if (_days_old(d) or 0) > 180]
    if stale:
        out.append(f"Prices older than 6 months for {', '.join(stale)}: confirm rates before booking.")
    undated = [h for h, d in zip(chosen["handle"], chosen["last_updated"]) if _days_old(d) is None]
    if undated:
        out.append(f"No 'last updated' date for {', '.join(undated)}: price may be stale.")
    return out


RERANK_SYSTEM = """You are an influencer-marketing planner. You get a campaign brief and candidate creators with
their real numbers. Pick and rank the best-fit creators. Use ONLY the numbers given; never invent data.
Return JSON: {"ranked": [{"creator_id": "...", "reason": "one line"}], "tradeoffs": ["...", "..."]}.
Rank up to %d creators, best first."""


def _llm_rerank(pool: pd.DataFrame, brief: Brief, n: int):
    cols = ["creator_id", "handle", "platform", "niche", "content_style", "language", "followers", "tier",
            "engagement_rate", "package_cost", "cost_per_engagement", "audience_age", "audience_female_pct",
            "past_brands", "score_fit", "score_engagement", "score_value", "score_audience", "score"]
    rows = pool[[c for c in cols if c in pool]].round(3).to_dict("records")
    prompt = f"Brief:\n{brief.model_dump_json(exclude_defaults=True)}\n\nCandidates:\n{rows}"
    data = llm.chat_json(RERANK_SYSTEM % n, prompt)
    valid = set(pool["creator_id"])
    ranked = [x for x in data.get("ranked", []) if isinstance(x, dict) and x.get("creator_id") in valid]
    return ranked, [str(t) for t in data.get("tradeoffs", [])][:6]


def make_shortlist(scored: pd.DataFrame, brief: Brief) -> dict:
    cfg = config.scoring_config()
    n_max = brief.num_creators or cfg["shortlist_max"]
    # Prefer creators who actually fit the brief; only top up with weak fits if there aren't enough.
    good = scored[scored["score_fit"] >= cfg["min_fit_for_shortlist"]]
    pool = pd.concat([good, scored.drop(good.index)]).head(cfg["rerank_pool_size"]) if len(good) < cfg["rerank_pool_size"] \
        else good.head(cfg["rerank_pool_size"])
    order, reasons, tradeoffs, method = list(pool["creator_id"]), {}, [], "score"

    if llm.available() and not pool.empty:
        try:
            ranked, tradeoffs = _llm_rerank(pool, brief, n_max)
            if ranked:
                llm_ids = [x["creator_id"] for x in ranked]
                order = llm_ids + [c for c in order if c not in llm_ids]
                reasons = {x["creator_id"]: x.get("reason", "") for x in ranked}
                method = "llm"
        except Exception:  # noqa: BLE001 - LLM trouble must never break the shortlist
            method = "score (LLM rerank failed)"

    # Budget split, in code: walk the ranked list and keep whoever still fits.
    by_id = pool.set_index("creator_id")
    remaining, chosen, skipped = brief.budget_total or 0, [], []
    for cid in order:
        cost = float(by_id.loc[cid, "package_cost"])
        if len(chosen) < n_max and cost <= remaining:
            chosen.append(cid)
            remaining -= cost
        else:
            skipped.append(cid)

    chosen_df = by_id.loc[chosen].reset_index() if chosen else pool.iloc[0:0]
    chosen_df = chosen_df.assign(reason=[reasons.get(c) or template_reason(r) for c, (_, r) in zip(chosen, chosen_df.iterrows())])
    chosen_df["share_of_budget"] = chosen_df["package_cost"] / (brief.budget_total or 1)
    if method != "llm":
        tradeoffs = template_tradeoffs(chosen_df, pool)

    total = float(chosen_df["package_cost"].sum()) if chosen else 0.0
    warnings = []
    if len(chosen) < cfg["shortlist_min"] and not brief.num_creators:
        warnings.append(f"Only {len(chosen)} creators fit the budget (target is {cfg['shortlist_min']}-{cfg['shortlist_max']}).")
    if brief.budget_total and total < 0.7 * brief.budget_total:
        warnings.append(f"{inr(brief.budget_total - total)} of the budget is unspent: "
                        "ask for more creators (e.g. \"15 creators\") or bigger creators.")
    return {"shortlist": chosen_df, "alternates": by_id.loc[skipped[:5]].reset_index() if skipped else pool.iloc[0:0],
            "total_cost": total, "budget": brief.budget_total, "remaining": (brief.budget_total or 0) - total,
            "tradeoffs": tradeoffs, "method": method, "warnings": warnings}
