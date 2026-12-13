"""
Scoring, done in code so every number can be explained.

Each candidate gets four component scores between 0 and 1 (higher is better):
  fit         semantic similarity to the brief, scaled within this candidate pool
  engagement  engagement-rate percentile among creators in the same platform + follower tier
              (across the whole database, so a micro creator is compared with micro creators)
  value       cost per expected engagement = package cost / (followers x engagement rate x deliverables);
              cheapest in the pool scores 1
  audience    match on audience age / gender / city, when both the brief and the data have them
The final score is a weighted sum; weights depend on the campaign goal (config/weights.yaml).
"""
import numpy as np
import pandas as pd

from . import config, embeddings, storage
from .brief import Brief


def tier_of(followers: float) -> str:
    for name, cutoff in config.scoring_config()["tiers"].items():
        if followers < float(cutoff):
            return name
    return "mega"


def _engagement_percentiles(df: pd.DataFrame) -> pd.Series:
    """ER percentile of each candidate within its platform + tier, measured over the full database."""
    everyone = storage.all_creators().dropna(subset=["followers", "engagement_rate"])
    everyone["tier"] = everyone["followers"].map(tier_of)
    out = []
    for _, r in df.iterrows():
        peers = everyone[(everyone["tier"] == r["tier"]) & (everyone["platform"] == r["platform"])]["engagement_rate"]
        out.append(float((peers <= r["engagement_rate"]).mean()) if len(peers) else 0.5)
    return pd.Series(out, index=df.index)


def _audience_score(r: pd.Series, brief: Brief) -> float | None:
    """Average of the audience checks the brief asks for. None if the brief asks for none."""
    a = brief.audience
    checks = []
    if a.age_band:
        checks.append(0.5 if pd.isna(r.get("audience_age")) else float(r["audience_age"] == a.age_band))
    if a.gender:
        pct = r.get("audience_female_pct")
        if pd.isna(pct):
            checks.append(0.5)  # unknown data -> neutral, not penalised
        else:
            checks.append(pct / 100 if a.gender == "female" else 1 - pct / 100)
    if a.locations:
        locs = {l.lower() for l in a.locations}
        known = [v for v in (r.get("audience_top_city"), r.get("city")) if isinstance(v, str)]
        checks.append(0.5 if not known else float(any(v.lower() in locs for v in known)))
    return float(np.mean(checks)) if checks else None


def score(df: pd.DataFrame, brief: Brief) -> pd.DataFrame:
    """Adds component scores, raw metrics and the final score. Returns rows sorted best-first."""
    if df.empty:
        return df
    df = df.copy()
    n_deliverables = df["platform"].map(lambda p: sum(brief.platform_deliverables().get(p, {}).values()) or 1)
    df["tier"] = df["followers"].map(tier_of)
    df["expected_engagements"] = df["followers"] * df["engagement_rate"] / 100 * n_deliverables
    df["cost_per_engagement"] = df["package_cost"] / df["expected_engagements"].clip(lower=1)

    sims = embeddings.similarity(brief.query_text(), df)
    df["similarity_raw"] = sims
    spread = sims.max() - sims.min()
    df["score_fit"] = (sims - sims.min()) / spread if spread > 0 else 0.5
    df["score_engagement"] = _engagement_percentiles(df)
    df["score_value"] = 1 - df["cost_per_engagement"].rank(pct=True, method="average") + 1 / len(df)
    df["score_audience"] = df.apply(lambda r: _audience_score(r, brief), axis=1)

    weights = dict(config.scoring_config()["weights"][brief.goal or "awareness"])
    if df["score_audience"].isna().all():
        weights.pop("audience")  # brief gives no audience targets: share that weight among the rest
    total = sum(weights.values())
    df["score"] = sum(w / total * df[f"score_{k}"].fillna(0.5) for k, w in weights.items())
    df.attrs["weights_used"] = {k: round(w / total, 3) for k, w in weights.items()}
    return df.sort_values("score", ascending=False).reset_index(drop=True)
