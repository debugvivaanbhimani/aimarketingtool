"""
The agent: holds the current brief, runs the pipeline, and handles follow-ups like
"show cheaper options" or "swap out anyone under 50k followers".

Follow-ups change the brief, then the search runs again, so every answer still goes
through the same filters and scoring in code. With an LLM, the LLM rewrites the brief;
without one, the rules below cover the common requests.
"""
import re
from dataclasses import dataclass, field

import pandas as pd

from . import llm, tools
from .brief import Brief, _follower_bounds, _money, parse_brief, update_with_llm
from .shortlist import inr, make_shortlist


@dataclass
class Turn:
    message: str                      # what to tell the user
    result: dict | None = None        # shortlist output, if a search ran
    needs: list[str] = field(default_factory=list)  # required brief fields still missing
    creator: dict | None = None       # full record, for "tell me about @x"


class Session:
    def __init__(self):
        self.brief: Brief | None = None
        self.last: dict | None = None

    # ------------------------------------------------------------ main entry points

    def start(self, text: str) -> Turn:
        self.brief, how = parse_brief(text)
        return self.run(f"Read the brief using {how}.")

    def run(self, prefix: str = "") -> Turn:
        missing = self.brief.missing_required()
        if missing:
            nice = {"budget_total": "the total budget", "platforms": "the platform(s)", "goal": "the campaign goal "
                    "(awareness, engagement or conversions)"}
            return Turn(f"{prefix} Before I search, please tell me {', '.join(nice[m] for m in missing)}.".strip(),
                        needs=missing)
        search = tools.search_creators(self.brief)
        if search.candidates.empty:
            return Turn(f"{prefix} No creators match these hard rules (platform, budget, exclusions). "
                        "Try a bigger budget or fewer exclusions.".strip())
        self.last = make_shortlist(search.candidates, self.brief)
        self.last["notes"] = search.notes
        self.last["pool_size"] = len(search.candidates)
        self.last["weights"] = search.candidates.attrs.get("weights_used", {})
        r = self.last
        msg = (f"{prefix} Searched the whole database: {r['pool_size']} creators passed the filters. "
               f"Shortlisted {len(r['shortlist'])} for {inr(r['total_cost'])} of {inr(r['budget'])} "
               f"({inr(r['remaining'])} left).")
        return Turn(" ".join([msg.strip()] + search.notes + r["warnings"]), result=r)

    def follow_up(self, text: str) -> Turn:
        if self.brief is None:
            return self.start(text)

        handle = re.search(r"@[\w.]+", text)
        if handle and re.search(r"tell me|more about|details|who is|info", text, re.I):
            c = tools.get_creator(handle.group(0))
            return Turn(f"Here is the full record for {handle.group(0)}." if c else f"I couldn't find {handle.group(0)}.",
                        creator=c)

        before = self.brief.model_copy(deep=True)
        if llm.available():
            try:
                self.brief = update_with_llm(self.brief, text)
            except Exception:  # noqa: BLE001
                self.brief = apply_rules(self.brief, text, self.last)
        else:
            self.brief = apply_rules(self.brief, text, self.last)

        changes = describe_changes(before, self.brief)
        if not changes:
            return Turn("I didn't understand which part to change. Try e.g. \"show cheaper options\", "
                        "\"swap out anyone under 50k followers\", \"remove @handle\", \"only YouTube\", "
                        "\"budget 5 lakh\" or \"focus on engagement\".")
        return self.run("Changed: " + "; ".join(changes) + ".")

    def answer_missing(self, budget=None, platforms=None, goal=None) -> Turn:
        """Fill in required fields the brief was missing (used by the UI and CLI)."""
        if budget:
            self.brief.budget_total = float(budget)
        if platforms:
            self.brief.platforms = list(platforms)
        if goal:
            self.brief.goal = goal
        return self.run()


# ---------------------------------------------------------------- rule-based follow-ups

_REMOVE = re.compile(r"\b(remove|swap|drop|exclude|replace|without|get rid|no one|anyone|kick)\b", re.I)


def apply_rules(brief: Brief, text: str, last: dict | None) -> Brief:
    b = brief.model_copy(deep=True)
    t = text.lower()

    if re.search(r"cheaper|lower cost|less expensive|budget[- ]friendly|affordable", t) and last is not None:
        costs = last["shortlist"]["package_cost"] if len(last["shortlist"]) else pd.Series(dtype=float)
        if len(costs):
            b.max_cost_per_creator = float(costs.median()) * 0.7  # 30% under the current typical price

    if "followers" in t:
        lo, hi = _follower_bounds(text)
        if _REMOVE.search(text):
            # "swap out anyone under 50k" means keep 50k and up, and the other way round
            lo, hi = hi, lo
        b.min_followers = lo or b.min_followers
        b.max_followers = hi or b.max_followers

    if _REMOVE.search(text):
        b.exclusions.handles += [h for h in re.findall(r"@[\w.]+", text) if h not in b.exclusions.handles]

    m = re.search(r"budget[^\d₹]{0,20}(?:₹|rs\.?)?\s*(\d[\d,.]*)\s*(k|lakhs?|lacs?|l|crores?|cr)?\b", text, re.I)
    if m:
        b.budget_total = _money(m.group(1), m.group(2))

    if re.search(r"only (on )?(instagram|insta|ig)", t):
        b.platforms = ["Instagram"]
    elif re.search(r"only (on )?(youtube|yt)", t):
        b.platforms = ["YouTube"]
    elif re.search(r"(add|include|also) (youtube|yt)", t) and "YouTube" not in b.platforms:
        b.platforms.append("YouTube")
    elif re.search(r"(add|include|also) (instagram|insta|ig)", t) and "Instagram" not in b.platforms:
        b.platforms.append("Instagram")

    for goal in ("awareness", "engagement", "conversions"):
        if goal[:-1] in t and re.search(r"focus|goal|prioriti|optimi|more", t):
            b.goal = goal

    m = re.search(r"(\d+)\s*(creators|influencers|people)", t)
    if m:
        b.num_creators = int(m.group(1))
    return b


def describe_changes(a: Brief, b: Brief) -> list[str]:
    out = []
    if a.max_cost_per_creator != b.max_cost_per_creator and b.max_cost_per_creator:
        out.append(f"max {inr(b.max_cost_per_creator)} per creator")
    if a.min_followers != b.min_followers:
        out.append(f"min followers {b.min_followers:,}" if b.min_followers else "no minimum followers")
    if a.max_followers != b.max_followers:
        out.append(f"max followers {b.max_followers:,}" if b.max_followers else "no maximum followers")
    if a.exclusions != b.exclusions:
        out.append("exclusions now " + ", ".join(b.exclusions.handles + b.exclusions.brands + b.exclusions.niches))
    if a.budget_total != b.budget_total:
        out.append(f"budget {inr(b.budget_total or 0)}")
    if a.platforms != b.platforms:
        out.append("platforms " + ", ".join(b.platforms))
    if a.goal != b.goal:
        out.append(f"goal {b.goal}")
    if a.num_creators != b.num_creators:
        out.append(f"{b.num_creators} creators")
    if not out and a != b:
        out.append("brief updated")
    return out
