"""
Command-line use.

  python -m creator_agent.cli rebuild-db                  load data/clean/creators_clean.csv into SQLite
  python -m creator_agent.cli brief "Need 8 Instagram creators for a clean beauty launch, budget 4 lakh..."
  python -m creator_agent.cli brief-json examples/brief.json    hand-written structured brief (skips parsing)
  python -m creator_agent.cli chat                        interactive: brief, then follow-ups
"""
import json
import sys
from pathlib import Path

from . import embeddings, llm, storage
from .agent import Session
from .brief import Brief
from .shortlist import as_of, inr


def show(turn):
    print("\n" + turn.message)
    if turn.creator:
        for k, v in turn.creator.items():
            print(f"  {k}: {v}")
    r = turn.result
    if not r:
        return
    print(f"\nRanking: {r['method']} | weights: {r['weights']}\n")
    for i, row in r["shortlist"].iterrows():
        print(f"{i + 1:>2}. {row['handle']}  [{row['platform']}, {row['niche']}, {row['tier']}]  "
              f"{int(row['followers']):,} followers, ER {row['engagement_rate']}%  "
              f"cost {inr(row['package_cost'])}  score {row['score']:.2f}  (prices as of {as_of(row['last_updated'])})")
        print(f"    fit {row['score_fit']:.2f} | engagement {row['score_engagement']:.2f} | value {row['score_value']:.2f}"
              f" | audience {row['score_audience'] if row['score_audience'] == row['score_audience'] else 'n/a'}")
        print(f"    {row['reason']}")
    print(f"\nTotal {inr(r['total_cost'])} of {inr(r['budget'])}, {inr(r['remaining'])} left.")
    if r["tradeoffs"]:
        print("Trade-offs:\n  - " + "\n  - ".join(r["tradeoffs"]))


def ask_missing(session: Session, turn):
    while turn.needs:
        vals = {}
        if "budget_total" in turn.needs:
            vals["budget"] = float(input("Total budget in ₹: ").replace(",", ""))
        if "platforms" in turn.needs:
            vals["platforms"] = [p.strip().capitalize().replace("Youtube", "YouTube")
                                 for p in input("Platform(s) (Instagram, YouTube): ").split(",")]
        if "goal" in turn.needs:
            vals["goal"] = input("Goal (awareness / engagement / conversions): ").strip().lower()
        turn = session.answer_missing(**vals)
        show(turn)
    return turn


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv:
        print(__doc__)
        return
    cmd = argv[0]
    print(f"[{llm.status()} | matching: {embeddings.backend()}]")
    if cmd == "rebuild-db":
        print(f"Loaded {storage.build_db()} creators.")
    elif cmd == "brief":
        s = Session()
        turn = s.start(" ".join(argv[1:]))
        show(turn)
        ask_missing(s, turn)
    elif cmd == "brief-json":
        s = Session()
        s.brief = Brief.model_validate(json.loads(Path(argv[1]).read_text()))
        show(s.run())
    elif cmd == "chat":
        s = Session()
        turn = s.start(input("Paste the brief: "))
        show(turn)
        ask_missing(s, turn)
        while True:
            text = input("\nFollow-up (blank to quit): ").strip()
            if not text:
                break
            show(s.follow_up(text))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
