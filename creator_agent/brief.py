"""
The campaign brief: a strict Pydantic model, plus two ways to fill it from free text:
  - with the LLM (better at messy wording), validated by Pydantic
  - with rules (keywords + regex), used when no LLM is available or the LLM fails
"""
import json
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, ValidationError

from . import config, llm, storage

Goal = Literal["awareness", "engagement", "conversions"]
Platform = Literal["Instagram", "YouTube"]
DeliverableType = Literal["reel", "post", "story", "video", "short"]


class Audience(BaseModel):
    age_band: Optional[str] = Field(None, description='e.g. "18-24"')
    gender: Optional[Literal["female", "male"]] = None
    locations: list[str] = []
    interests: list[str] = []


class Exclusions(BaseModel):
    brands: list[str] = Field([], description="competitor brands: skip creators who worked with them")
    handles: list[str] = Field([], description="specific creators to leave out (handle or creator_id)")
    niches: list[str] = []


class Brief(BaseModel):
    budget_total: Optional[float] = Field(None, description="total campaign budget")
    currency: str = "INR"
    platforms: list[Platform] = []
    deliverables: dict[DeliverableType, int] = Field({}, description="per creator, e.g. {'reel': 1, 'story': 2}")
    niche: list[str] = Field([], description="product category / content niche keywords")
    audience: Audience = Field(default_factory=Audience)
    goal: Optional[Goal] = None
    tone: Optional[str] = None
    must_haves: list[str] = []
    exclusions: Exclusions = Field(default_factory=Exclusions)
    min_followers: Optional[int] = None
    max_followers: Optional[int] = None
    max_cost_per_creator: Optional[float] = None
    languages: list[str] = []
    creator_cities: list[str] = Field([], description="only creators based in these cities")
    num_creators: Optional[int] = None
    timeline: Optional[str] = None

    def missing_required(self) -> list[str]:
        """Budget, platform and goal must be known before searching."""
        missing = []
        if not self.budget_total:
            missing.append("budget_total")
        if not self.platforms:
            missing.append("platforms")
        if not self.goal:
            missing.append("goal")
        return missing

    def platform_deliverables(self) -> dict:
        """{platform: {deliverable: qty}}, defaulting to 1 reel / 1 video where none was asked for."""
        out = {}
        for p in self.platforms:
            items = {d: q for d, q in self.deliverables.items() if config.DELIVERABLE_PLATFORM[d] == p and q > 0}
            out[p] = items or {config.DEFAULT_DELIVERABLE[p]: 1}
        return out

    def query_text(self) -> str:
        """The text matched against creator profiles."""
        bits = self.niche + self.audience.interests + self.must_haves + ([self.tone] if self.tone else [])
        return " ".join(bits)


# ---------------------------------------------------------------- LLM parsing

SYSTEM = """You turn an influencer-marketing campaign brief into JSON. Output ONLY a JSON object with these keys:
budget_total (number in rupees, e.g. "5 lakh" = 500000, or null), currency ("INR"),
platforms (list of "Instagram"/"YouTube"), deliverables (object, PER CREATOR, keys from reel/post/story/video/short),
niche (list of short keywords about the product category), audience {age_band like "18-24" or null, gender "female"/"male"/null, locations [], interests []},
goal ("awareness"/"engagement"/"conversions" or null), tone (string or null), must_haves [], exclusions {brands [], handles [], niches []},
min_followers, max_followers, max_cost_per_creator (numbers or null), languages [], creator_cities [], num_creators (number or null), timeline (string or null).
Rules:
- audience.locations = where the target AUDIENCE is. creator_cities = ONLY if the brief explicitly says the
  CREATORS must be based somewhere. "students in Mumbai" is an audience location, not creator_cities.
- min_followers / max_followers / max_cost_per_creator only if the brief states them.
- exclusions.brands = competitor brands named in the brief.
Use null or [] when the brief does not say. Never invent values that are not in the text."""


def parse_with_llm(text: str) -> Brief:
    data = llm.chat_json(SYSTEM, text)
    return Brief.model_validate(data)


def update_with_llm(brief: Brief, follow_up: str) -> Brief:
    prompt = (f"Current brief JSON:\n{brief.model_dump_json()}\n\nThe user now says: \"{follow_up}\"\n"
              "Return the FULL updated brief JSON. Change only what the user asked for.")
    return Brief.model_validate(llm.chat_json(SYSTEM, prompt))


# ---------------------------------------------------------------- rule-based parsing

_MULT = {"k": 1e3, "thousand": 1e3, "l": 1e5, "lac": 1e5, "lakh": 1e5, "lakhs": 1e5, "lacs": 1e5,
         "cr": 1e7, "crore": 1e7, "crores": 1e7, "m": 1e6, "mn": 1e6, "million": 1e6}
_MONEY = re.compile(r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakhs?|lacs?|l|crores?|cr|mn|million|m)?\b", re.I)
_DELIV = re.compile(r"(\d+|a|an|one|two|three|four|five)\s+(?:instagram\s+|ig\s+|youtube\s+|yt\s+|dedicated\s+)?"
                    r"(reels?|posts?|stories|story|videos?|shorts?)\b", re.I)
_WORDNUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_DELIV_NORM = {"reels": "reel", "posts": "post", "stories": "story", "videos": "video", "shorts": "short"}
_GOALS = {"conversions": ["conversion", "sales", "sign-up", "signup", "install", "download", "purchase", "roi", "orders", "leads"],
          "engagement": ["engagement", "community", "buzz", "comments", "interaction", "ugc"],
          "awareness": ["awareness", "reach", "visibility", "launch", "brand recall", "impressions"]}
_TONES = ["fun", "playful", "premium", "luxury", "minimal", "honest", "relatable", "quirky", "aspirational",
          "educational", "authentic", "bold", "witty", "wholesome", "edgy"]
_EXCLUDE_WORDS = re.compile(r"\b(competitor|exclude|avoid|not|no|never|without)\b", re.I)


def _money(num: str, unit: str | None) -> float:
    return float(num.replace(",", "")) * _MULT.get((unit or "").lower(), 1)


def _find_budget(text: str) -> float | None:
    # Prefer an amount near the word "budget"; otherwise the largest rupee amount mentioned.
    m = re.search(r"budget[^.\n\d₹]{0,30}" + _MONEY.pattern, text, re.I)
    if m:
        return _money(m.group(1), m.group(2))
    amounts = []
    for m in _MONEY.finditer(text):
        if re.match(r"\s*\+?\s*(followers|subs|subscribers|views)", text[m.end():], re.I):
            continue  # "50k followers" is not money
        if m.group(2) or re.match(r"(₹|rs|inr)", m.group(0).strip(), re.I):
            amounts.append(_money(m.group(1), m.group(2)))
    return max(amounts) if amounts else None


def _follower_bounds(text: str):
    lo = hi = None
    for m in re.finditer(r"(at least|minimum|min\.?|above|over|more than|under|below|less than|max\.?|maximum|upto|up to)\s*"
                         r"(\d[\d,.]*)\s*(k|m|mn|million|lakh|l)?\s*(?:\+\s*)?followers", text, re.I):
        n = _money(m.group(2), m.group(3))
        if m.group(1).lower() in ("at least", "minimum", "min", "min.", "above", "over", "more than"):
            lo = n
        else:
            hi = n
    return (int(lo) if lo else None), (int(hi) if hi else None)


def _known(values, text):
    t = text.lower()
    return [v for v in values if re.search(r"\b" + re.escape(v.lower()) + r"\b", t)]


def parse_with_rules(text: str) -> Brief:
    t = text.lower()
    b = Brief()
    b.budget_total = _find_budget(text)

    if re.search(r"\b(instagram|insta|ig|reels?|stories)\b", t):
        b.platforms.append("Instagram")
    if re.search(r"\b(youtube|yt|shorts|youtuber)\b", t):
        b.platforms.append("YouTube")

    for qty, kind in _DELIV.findall(text):
        kind = _DELIV_NORM.get(kind.lower(), kind.lower())
        b.deliverables[kind] = b.deliverables.get(kind, 0) + (int(qty) if qty.isdigit() else _WORDNUM[qty.lower()])
    if not b.platforms:  # infer platform from deliverables if not named
        b.platforms = sorted({config.DELIVERABLE_PLATFORM[d] for d in b.deliverables})

    for goal, words in _GOALS.items():
        if any(w in t for w in words):
            b.goal = goal
            break

    niche_cfg = config.niche_config()
    terms = set(niche_cfg["related_terms"]) | set(niche_cfg["mapping"])
    b.niche = sorted({x for x in _known(terms, text)}, key=len, reverse=True)

    m = re.search(r"\b(1[3-9]|[2-5]\d)\s*(?:-|–|to)\s*(1[3-9]|[2-6]\d)\b", t)
    if m:
        b.audience.age_band = f"{m.group(1)}-{m.group(2)}"
    elif re.search(r"college|students|gen ?z", t):
        b.audience.age_band = "18-24"
    elif "teen" in t:
        b.audience.age_band = "13-17"
    elif "millennial" in t or "young professionals" in t:
        b.audience.age_band = "25-34"
    if re.search(r"\b(women|woman|female|girls|ladies|moms|mothers)\b", t):
        b.audience.gender = "female"
    elif re.search(r"\b(men|male|guys|boys|dads)\b", t):
        b.audience.gender = "male"

    cities = storage.distinct_values("city")
    b.audience.locations = _known(cities, text)
    b.languages = _known(storage.distinct_values("language"), text)
    tones = _known(_TONES, text)
    b.tone = ", ".join(tones) if tones else None
    b.min_followers, b.max_followers = _follower_bounds(text)

    # Competitor brands: known brand names mentioned in a sentence with "exclude/avoid/competitor/no".
    brands = {x.strip() for v in storage.distinct_values("past_brands") for x in v.split(",") if x.strip()}
    for sentence in re.split(r"[.\n;]", text):
        if _EXCLUDE_WORDS.search(sentence):
            b.exclusions.brands += _known(brands, sentence)
    b.exclusions.handles = re.findall(r"@[\w.]+", text) if _EXCLUDE_WORDS.search(text) else []

    m = re.search(r"(\d+)\s*(?:-\s*\d+\s*)?(?:creators|influencers)", t)
    if m:
        b.num_creators = int(m.group(1))
    return Brief.model_validate(b.model_dump())


def _fill_gaps(b: Brief, rules: Brief) -> Brief:
    """Keep the LLM's reading, but fill fields it left empty with what the rules found."""
    for f in ("budget_total", "platforms", "goal", "deliverables", "min_followers", "max_followers"):
        if not getattr(b, f) and getattr(rules, f):
            setattr(b, f, getattr(rules, f))
    if not b.audience.age_band:
        b.audience.age_band = rules.audience.age_band
    if not b.audience.gender:
        b.audience.gender = rules.audience.gender
    b.deliverables = {d: q for d, q in b.deliverables.items() if q}
    return b


def parse_brief(text: str) -> tuple[Brief, str]:
    """Returns (brief, how it was parsed). Uses the LLM when available, rules otherwise."""
    if llm.available():
        try:
            b = parse_with_llm(text)
            return _fill_gaps(b, parse_with_rules(text)), "llm"
        except (ValidationError, ValueError, json.JSONDecodeError, Exception) as e:  # noqa: BLE001
            return parse_with_rules(text), f"rules (LLM reply was unusable: {type(e).__name__})"
    return parse_with_rules(text), "rules"
