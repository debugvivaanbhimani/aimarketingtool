"""
Evaluation: how many of the client's actual picks does the agent put in its top 10?

Add one JSON file per past campaign to eval/briefs/:
    {
      "name": "Glow serum launch, Mar 2026",
      "brief": "<the brief text, as the client received it>",
      "picks": ["@handle1", "@handle2", ...]      <- creators the client actually chose
    }
Then run:   python eval/run_eval.py
            python eval/run_eval.py --rules-only   (skip the LLM, faster)

Reported per brief: hits in the top 10 / number of picks (recall@10).
Files whose name starts with "synthetic_" are examples on fake data: their scores mean nothing.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from creator_agent import config, llm  # noqa: E402
from creator_agent.brief import parse_brief  # noqa: E402
from creator_agent.tools import search_creators  # noqa: E402

K = 10


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules-only", action="store_true")
    args = ap.parse_args()
    if args.rules_only:
        config.LLM_PROVIDER = "none"
        llm.available.cache_clear()

    files = sorted((Path(__file__).parent / "briefs").glob("*.json"))
    if not files:
        print("No briefs in eval/briefs/ yet.")
        return
    total_hits = total_picks = 0
    print(f"{'brief':45} {'hits@10':>8}  missed")
    for f in files:
        case = json.loads(f.read_text())
        brief, _ = parse_brief(case["brief"])
        if brief.missing_required():
            print(f"{case['name'][:45]:45} {'skipped':>8}  brief is missing {brief.missing_required()}")
            continue
        top = search_creators(brief).candidates.head(K)
        got = set(top["handle"].str.lower())
        picks = [p.lower() for p in case["picks"]]
        hits = [p for p in picks if p in got]
        total_hits += len(hits)
        total_picks += len(picks)
        print(f"{case['name'][:45]:45} {len(hits):>3}/{len(picks):<4}  {', '.join(p for p in picks if p not in got) or '-'}")
    if total_picks:
        print(f"\nOverall recall@{K}: {total_hits}/{total_picks} = {total_hits / total_picks:.0%}")
        print("Tune config/weights.yaml and rerun to compare.")


if __name__ == "__main__":
    main()
