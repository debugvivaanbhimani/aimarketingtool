"""
Audit and clean a creator export.

  python scripts/clean_data.py data/raw/synthetic_creators.csv --audit-only
      -> prints a data-quality report and the proposed niche mapping. Changes nothing.

  python scripts/clean_data.py data/raw/synthetic_creators.csv
      -> writes data/clean/creators_clean.csv and data/clean/data_quality_report.md

What cleaning does:
  1. Trims whitespace everywhere.
  2. Maps niche labels to standard ones using config/niche_map.yaml.
     Labels not in the map are KEPT AS-IS and listed in the report.
  3. Converts engagement rate to a plain percent number (3.2 means 3.2%).
     Formats handled: "3.2%", "3.2", and fractions like "0.032".
     Ambiguous values are flagged, never silently guessed.
  4. Flags rows missing critical fields (platform, followers, engagement, any price).
     Flagged rows are kept but marked, so nothing disappears without you seeing it.

Works on CSV or Excel (.xlsx) files.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
COST_COLS = ["cost_per_reel", "cost_per_post", "cost_per_story", "cost_per_video", "cost_per_short"]
CRITICAL = ["platform", "followers", "engagement_rate"]


def load(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(path)
    return pd.read_csv(path)


def parse_er(raw):
    """Return (engagement rate in %, flag or None)."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)) or str(raw).strip() == "":
        return None, "missing_engagement"
    s = str(raw).strip()
    try:
        if s.endswith("%"):
            return float(s[:-1]), None
        v = float(s)
    except ValueError:
        return None, "unreadable_engagement"
    decimals = len(s.split(".")[1]) if "." in s else 0
    if v < 1 and decimals >= 3:
        return round(v * 100, 2), None  # written as a fraction, e.g. 0.0320
    if v < 1:
        return v, "ambiguous_engagement"  # 0.5 could mean 0.5% or 50%: please check
    if v > 25:
        return v, "suspicious_engagement"  # unusually high, worth a look
    return v, None


def clean(df: pd.DataFrame, niche_map: dict):
    df = df.copy()
    for c in df.select_dtypes(include=["object", "string"]).columns:
        df[c] = df[c].astype("string").str.strip()

    raw_niches = df["niche"].fillna("").astype(str)
    df["niche_raw"] = raw_niches
    df["niche"] = raw_niches.map(lambda x: niche_map.get(x.lower(), x) if x else None)
    unmapped = sorted({x for x in raw_niches if x and x.lower() not in niche_map})

    parsed = df["engagement_rate"].map(parse_er)
    df["engagement_rate_raw"] = df["engagement_rate"]
    df["engagement_rate"] = parsed.map(lambda p: p[0])
    flags = parsed.map(lambda p: [p[1]] if p[1] else [])

    for c in ["followers", "avg_views", "audience_female_pct"] + [c for c in COST_COLS if c in df]:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "last_updated" in df:
        df["last_updated"] = pd.to_datetime(df["last_updated"], errors="coerce").dt.date.astype("string")

    for i, row in df.iterrows():
        for c in CRITICAL:
            if c in df and pd.isna(row[c]) and f"missing_{c}" not in flags[i]:
                flags[i].append(f"missing_{c}")
        if all(pd.isna(row.get(c)) for c in COST_COLS if c in df):
            flags[i].append("missing_all_prices")
    df["flags"] = flags.map(lambda f: ";".join(f))
    return df, unmapped


def report(raw: pd.DataFrame, cleaned: pd.DataFrame, unmapped, niche_map) -> str:
    lines = ["# Data quality report", ""]
    if "is_synthetic" in raw and raw["is_synthetic"].astype(str).str.lower().eq("true").all():
        lines += ["> **This file is SYNTHETIC test data. None of it describes real creators.**", ""]
    lines += [f"Rows: **{len(raw)}**", "", "## Columns", "", "| column | type | missing |", "|---|---|---|"]
    for c in raw.columns:
        lines.append(f"| {c} | {raw[c].dtype} | {int(raw[c].isna().sum())} |")

    counts = cleaned["niche_raw"].value_counts()
    lines += ["", f"## Niche labels ({counts.size} distinct raw labels)", "", "| raw label | rows | becomes |", "|---|---|---|"]
    for label, n in counts.items():
        to = niche_map.get(label.lower(), f"{label} (not in map: kept as-is)") if label else "(blank)"
        lines.append(f"| {label or '(blank)'} | {n} | {to} |")
    if unmapped:
        lines += ["", f"**Labels not in config/niche_map.yaml:** {', '.join(unmapped)}"]

    er = raw["engagement_rate"].astype(str)
    lines += ["", "## Engagement rate format", "",
              f"- with a % sign: {int(er.str.endswith('%').sum())}",
              f"- plain number of 1 or more (read as %): {int(pd.to_numeric(er, errors='coerce').ge(1).sum())}",
              f"- plain number under 1 (read as a fraction if 3+ decimals, else flagged): {int(pd.to_numeric(er, errors='coerce').lt(1).sum())}",
              "", "Assumed meaning: (likes + comments) / followers, in percent. **Confirm with the data owner.**"]

    flag_counts = cleaned["flags"].str.split(";").explode().loc[lambda s: s != ""].value_counts()
    lines += ["", "## Flagged rows", ""]
    lines += [f"- {k}: {v}" for k, v in flag_counts.items()] or ["- none"]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--audit-only", action="store_true", help="report only, write nothing")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "clean" / "creators_clean.csv")
    args = ap.parse_args()

    niche_map = yaml.safe_load((ROOT / "config" / "niche_map.yaml").read_text())["mapping"]
    raw = load(args.file)
    cleaned, unmapped = clean(raw, niche_map)
    text = report(raw, cleaned, unmapped, niche_map)
    print(text)
    if args.audit_only:
        print("(audit only: nothing written)")
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(args.out, index=False)
    (args.out.parent / "data_quality_report.md").write_text(text)
    print(f"Wrote {args.out} and data_quality_report.md", file=sys.stderr)


if __name__ == "__main__":
    main()
