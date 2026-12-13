"""
Generate a FAKE creator database for development and demos.

Every row is invented. The file is called synthetic_creators.csv, every handle
starts with "syn_", and every row has is_synthetic = True, so it can never be
mistaken for (or mixed with) the client's real data.

The file is deliberately a bit messy, like real exports usually are:
  - niche labels vary ("Skincare", "skin care", "Skin-Care")
  - engagement rate comes in three formats ("3.2%", "3.2", "0.032")
  - some fields are blank
so the cleaning script has something real to do.

Run:  python scripts/generate_synthetic.py [--rows 600] [--seed 42]
"""
import argparse
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "data" / "raw" / "synthetic_creators.csv"

# Raw niche label variants -> what they mean (the cleaner maps them back).
NICHE_VARIANTS = {
    "Skincare": ["Skincare", "skin care", "Skin-Care"],
    "Makeup": ["Makeup", "make up", "Make-up"],
    "Beauty": ["Beauty"],
    "Fashion": ["Fashion", "Style", "fashion & style"],
    "Fitness": ["Fitness", "Gym", "Health & Fitness"],
    "Food": ["Food", "Foodie", "food & recipes"],
    "Travel": ["Travel"],
    "Tech": ["Tech", "Technology", "Gadgets"],
    "Finance": ["Finance", "Personal Finance"],
    "Gaming": ["Gaming"],
    "Parenting": ["Parenting", "Mom Blogger"],
    "Comedy": ["Comedy"],
    "Lifestyle": ["Lifestyle"],
    "Education": ["Education", "EdTech"],
}

STYLES = {
    "Skincare": ["honest product reviews", "minimal routines", "dermatologist-style explainers", "budget skincare finds", "clean beauty swaps"],
    "Makeup": ["bridal looks", "everyday makeup tutorials", "drugstore dupes", "bold editorial looks"],
    "Beauty": ["GRWM videos", "beauty hauls", "haircare tips", "self-care vlogs"],
    "Fashion": ["streetwear lookbooks", "ethnic wear styling", "thrift flips", "college outfit ideas", "luxury hauls"],
    "Fitness": ["home workouts", "gym transformation journeys", "yoga flows", "nutrition myth-busting"],
    "Food": ["quick recipes", "street food reviews", "healthy meal prep", "restaurant reviews"],
    "Travel": ["budget backpacking", "luxury stays", "weekend getaways", "solo female travel"],
    "Tech": ["smartphone reviews", "unboxings", "productivity apps", "laptop buying guides"],
    "Finance": ["investing basics", "credit card explainers", "saving tips for students", "stock market news"],
    "Gaming": ["BGMI streams", "PC gaming setups", "mobile game reviews", "esports commentary"],
    "Parenting": ["toddler routines", "baby product reviews", "working-mom vlogs"],
    "Comedy": ["relatable sketches", "college humour", "family comedy skits"],
    "Lifestyle": ["day-in-my-life vlogs", "home decor", "minimalism", "city life"],
    "Education": ["exam prep tips", "career advice", "study-with-me", "coding tutorials"],
}

BRANDS = {
    "Skincare": ["GlowLab", "DermaPure", "LeafSkin", "SunShield Co"],
    "Makeup": ["ColorPop India", "LushLips", "VelvetFace"],
    "Beauty": ["GlowLab", "SilkHair", "LushLips"],
    "Fashion": ["UrbanThreads", "KurtaHouse", "StepUp Sneakers"],
    "Fitness": ["FitFuel", "IronCore Gym", "ProteinPlus"],
    "Food": ["SnackBox", "ChaiTime", "QuickBite"],
    "Travel": ["WanderStay", "TripEasy"],
    "Tech": ["Voltix Phones", "SoundWave Audio", "ByteBook"],
    "Finance": ["CoinNest", "PayZip", "InvestEase"],
    "Gaming": ["GameGear", "Voltix Phones", "EnergyRush"],
    "Parenting": ["BabySoft", "TinySteps"],
    "Comedy": ["SnackBox", "EnergyRush", "PayZip"],
    "Lifestyle": ["HomeNest", "ChaiTime", "WanderStay"],
    "Education": ["LearnUp", "ByteBook", "CoinNest"],
}

FIRST_NAMES = ["Aanya", "Riya", "Kabir", "Arjun", "Meera", "Ishaan", "Diya", "Rohan", "Sana", "Vihaan",
               "Tara", "Aditya", "Nisha", "Karan", "Zoya", "Dev", "Pooja", "Aryan", "Kavya", "Neel",
               "Anika", "Siddharth", "Myra", "Yash", "Ira", "Reyansh", "Simran", "Farhan", "Lavanya", "Omkar"]
CITIES = ["Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Pune", "Chennai", "Kolkata", "Ahmedabad", "Jaipur", "Lucknow", "Chandigarh", "Kochi"]
LANGUAGES = ["Hindi", "English", "Hinglish", "Tamil", "Telugu", "Marathi", "Bengali", "Malayalam"]
AGE_BANDS = ["13-17", "18-24", "25-34", "35-44"]


def er_for(followers: int, rng: random.Random) -> float:
    """Engagement rate in %, falling as follower count grows (as it does in reality)."""
    base = 9.0 - 1.2 * np.log10(followers)  # ~4.2% at 10k, ~1.8% at 1M
    return round(max(0.3, rng.gauss(base, base * 0.35)), 2)


def fmt_er(er_pct: float, rng: random.Random) -> str:
    """Write the engagement rate in one of three messy formats."""
    pick = rng.random()
    if pick < 0.5:
        return f"{er_pct}%"
    if pick < 0.8:
        return f"{er_pct}"
    return f"{er_pct / 100:.4f}"


def rupees(x: float) -> int:
    """Round to the nearest ₹500, with a ₹1,500 floor."""
    return int(max(1500, round(x / 500) * 500))


def make_row(i: int, rng: random.Random) -> dict:
    niche = rng.choice(list(NICHE_VARIANTS))
    platform = "Instagram" if rng.random() < 0.7 else "YouTube"
    followers = int(10 ** rng.uniform(np.log10(3_000), np.log10(4_000_000)))
    er = er_for(followers, rng)
    name = f"{rng.choice(FIRST_NAMES)} {chr(65 + rng.randrange(26))}."
    handle = f"syn_{name.split()[0].lower()}_{niche.lower()}_{i:04d}"

    # Prices scale with followers and are nudged up for high engagement.
    quality = 1 + (er - 3) * 0.05
    row = {
        "creator_id": f"SYN{i:04d}",
        "name": name,
        "handle": "@" + handle,
        "platform": platform,
        "niche": rng.choice(NICHE_VARIANTS[niche]),
        "content_style": ", ".join(rng.sample(STYLES[niche], k=min(2, len(STYLES[niche])))),
        "language": rng.choice(LANGUAGES),
        "city": rng.choice(CITIES),
        "followers": followers,
        "avg_views": int(followers * rng.uniform(0.15, 0.9)),
        "engagement_rate": fmt_er(er, rng),
        "cost_per_reel": None, "cost_per_post": None, "cost_per_story": None,
        "cost_per_video": None, "cost_per_short": None,
        "audience_age": rng.choices(AGE_BANDS, weights=[1, 5, 4, 2])[0],
        "audience_female_pct": int(np.clip(rng.gauss(75 if niche in ("Skincare", "Makeup", "Beauty", "Parenting") else 45, 15), 5, 95)),
        "audience_top_city": rng.choice(CITIES),
        "past_brands": ", ".join(rng.sample(BRANDS[niche], k=rng.randint(0, 2))),
        "last_updated": (date(2026, 12, 1) - timedelta(days=rng.randint(0, 540))).isoformat(),
        "is_synthetic": True,
    }
    if platform == "Instagram":
        reel = followers * rng.uniform(0.25, 0.6) * quality
        row["cost_per_reel"] = rupees(reel)
        row["cost_per_post"] = rupees(reel * rng.uniform(0.55, 0.8))
        row["cost_per_story"] = rupees(reel * rng.uniform(0.2, 0.35))
    else:
        video = followers * rng.uniform(0.4, 1.0) * quality
        row["cost_per_video"] = rupees(video)
        row["cost_per_short"] = rupees(video * rng.uniform(0.3, 0.5))

    # Make some fields blank, as real exports often are.
    for field in ("city", "audience_age", "audience_female_pct", "past_brands", "last_updated"):
        if rng.random() < 0.06:
            row[field] = None
    if rng.random() < 0.03:  # a few creators with no price at all (should be flagged)
        for c in ("cost_per_reel", "cost_per_post", "cost_per_story", "cost_per_video", "cost_per_short"):
            row[c] = None
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=600)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    df = pd.DataFrame([make_row(i + 1, rng) for i in range(args.rows)])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"Wrote {len(df)} SYNTHETIC creators to {OUT}")


if __name__ == "__main__":
    main()
