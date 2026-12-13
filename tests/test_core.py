"""Core checks that need no LLM. Run: pytest -q"""
import pytest

from creator_agent import config, llm
from creator_agent.agent import apply_rules
from creator_agent.brief import Brief, _find_budget, _follower_bounds, parse_with_rules
from creator_agent.shortlist import inr
from creator_agent.tools import build_package, search_creators


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "none")
    llm.available.cache_clear()
    yield
    llm.available.cache_clear()


def test_inr_format():
    assert inr(250000) == "₹2,50,000"
    assert inr(12345678) == "₹1,23,45,678"
    assert inr(999) == "₹999"


@pytest.mark.parametrize("text,amount", [
    ("Budget is 4 lakh", 400000), ("budget: ₹3,50,000", 350000), ("total budget 2.5L", 250000),
    ("we can spend Rs 80k", 80000), ("budget 1 crore", 1e7), ("creators with 50k followers, budget 2 lakh", 200000),
])
def test_budget_parsing(text, amount):
    assert _find_budget(text) == amount


def test_follower_bounds():
    assert _follower_bounds("at least 50k followers") == (50000, None)
    assert _follower_bounds("under 1M followers") == (None, 1000000)


def test_rules_parse_full_brief():
    b = parse_with_rules("Clean beauty serum for college students. Instagram, each creator does 1 reel and 2 stories. "
                         "Budget 4 lakh. Goal: app installs. Avoid creators who worked with DermaPure.")
    assert b.budget_total == 400000 and b.platforms == ["Instagram"] and b.goal == "conversions"
    assert b.deliverables == {"reel": 1, "story": 2} and b.audience.age_band == "18-24"
    assert b.exclusions.brands == ["DermaPure"]


def test_missing_required():
    assert set(parse_with_rules("fitness creators please").missing_required()) == {"budget_total", "platforms", "goal"}


def brief(**kw):
    base = dict(budget_total=400000, platforms=["Instagram"], goal="awareness", deliverables={"reel": 1}, niche=["skincare"])
    return Brief(**{**base, **kw})


def test_hard_filters_respected():
    b = brief(min_followers=50000, exclusions={"brands": ["DermaPure"]})
    c = search_creators(b).candidates
    assert len(c) and (c["followers"] >= 50000).all() and (c["platform"] == "Instagram").all()
    assert not c["past_brands"].fillna("").str.contains("DermaPure").any()
    assert (c["package_cost"] <= 400000 * config.scoring_config()["max_budget_share_per_creator"]).all()


def test_package_maths_in_code():
    b = brief(deliverables={"reel": 2, "story": 3})
    c = search_creators(b).candidates.head(3)
    pkg = build_package(list(c["creator_id"]), b)
    expected = sum(2 * r.cost_per_reel + 3 * r.cost_per_story for r in c.itertuples())
    assert pkg["total"] == pytest.approx(expected)
    assert pkg["remaining"] == pytest.approx(400000 - expected)


def test_follow_up_swap_out_small_creators():
    b = apply_rules(brief(), "swap out anyone under 50k followers", None)
    assert b.min_followers == 50000 and b.max_followers is None
