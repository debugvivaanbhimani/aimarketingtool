# Creator Shortlister

**An AI agent that picks the right influencers for a campaign, from your own creator database, at zero running cost.**

Paste a brand's campaign brief in plain English. The agent searches **every** creator in the database and returns:

- a ranked **shortlist** of 8–10 best-fit creators
- a **one-line reason** for each pick
- the **trade-offs** (reach vs. engagement vs. cost, stale prices, and so on)
- a **budget split** that stays within the total, calculated in code
- how old each creator's **price** is, so stale rates are visible

Then refine it in a chat: *"show cheaper options"*, *"swap out anyone under 50k followers"*, *"remove @handle"*,
*"only YouTube"*, *"budget 6 lakh"*.

> ⚠️ **Demo data.** The included database is **synthetic**: 600 made-up creators. Every handle starts with
> `syn_` and every row has `is_synthetic = True`. Nothing in it describes a real person. Replace it with real
> data (see [Using your real creator data](#using-your-real-creator-data)) before using any results.

---

## Contents

1. [Why it costs nothing to run](#why-it-costs-nothing-to-run)
2. [Quick start](#quick-start)
3. [Full setup](#full-setup)
4. [Using the web app](#using-the-web-app)
5. [Using the command line](#using-the-command-line)
6. [Follow-up requests](#follow-up-requests)
7. [How it works](#how-it-works)
8. [How scoring works](#how-scoring-works)
9. [Tuning the results](#tuning-the-results)
10. [Using your real creator data](#using-your-real-creator-data)
11. [Evaluation: measuring quality](#evaluation-measuring-quality)
12. [Configuration reference](#configuration-reference)
13. [Project layout](#project-layout)
14. [Troubleshooting](#troubleshooting)
15. [Limitations and roadmap](#limitations-and-roadmap)

---

## Why it costs nothing to run

Every part runs **on the user's own computer**:

| Part | What it uses | Cost |
|---|---|---|
| Database | SQLite (a single local file) | free |
| Semantic matching | `nomic-embed-text` via Ollama (local), or built-in TF-IDF | free |
| AI (reading briefs, writing reasons) | any local model via [Ollama](https://ollama.com), e.g. `gemma4:e4b` or `qwen3:4b` | free |
| Interface | Streamlit, running locally | free |

No API key is needed and nothing is sent to an outside AI service, so usage has no limit and no bill. A
firm's creator list and negotiated prices **never leave its machine**, which is a strong selling point.

Firms that want stronger AI explanations can plug in **their own** OpenAI / Gemini / Groq key in `.env`. The bill
then goes to their account, not yours.

**The AI is optional.** The numbers (filtering, scoring, budget maths) are always done in code. With no AI
running, the tool still works: briefs are read by built-in rules and reasons are written from the scores.

---

## Quick start

```bash
git clone https://github.com/debugvivaanbhimani/aimarketingtool.git
cd aimarketingtool
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

The browser opens at http://localhost:8501. Paste a brief like:

> Launching a clean beauty serum for college students in Mumbai. Instagram, each creator does 1 reel and
> 2 stories. Budget 4 lakh. Goal: app installs. Avoid anyone who worked with DermaPure.

This works straight away in **rule-based mode**. To turn on the AI and better matching, see the next section.

---

## Full setup

### 1. Requirements

- **Python 3.10 or newer** (`python3 --version`). On a Mac: `brew install python@3.13`.
- About **1 GB** of disk for Python packages.
- Optional, for AI: **Ollama** plus models (sizes below). 16 GB of RAM is recommended for a 4–8B model.

### 2. Install

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

### 3. Turn on the AI (optional, free)

Install Ollama from https://ollama.com, then download models:

```bash
ollama pull nomic-embed-text       # 274 MB: semantic matching by meaning (strongly recommended)
ollama pull qwen3:4b               # ~2.5 GB: reads briefs, reranks, writes reasons
```

Then set the model name in `.env`:

```ini
LLM_MODEL=qwen3:4b                 # or any model shown by `ollama list`, e.g. gemma4:e4b
```

Check which mode is active:

```bash
python -m creator_agent.cli
# first line shows e.g.  [AI on: gemma4:e4b | matching: ollama]
```

| Model | Disk | RAM needed | Notes |
|---|---|---|---|
| `nomic-embed-text` | 274 MB | small | embeddings only; makes "clean beauty" find "skincare" creators |
| `qwen3:4b` | ~2.5 GB | ~8 GB | good default for most laptops |
| `gemma4:e4b` | ~9.5 GB | ~16 GB | used during development; works well |
| 7–8B models | ~5 GB | ~16 GB | better reasons, slower |

**Speed** (Apple Silicon Mac, `gemma4:e4b`): about 1–1.5 minutes per brief with AI on, under 2 seconds with
AI off. The first search after a data change embeds every creator (about 5 s for 600) and caches the result;
later searches take a fraction of a second.

### 4. Or use a customer's own API key

In `.env`:

```ini
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.openai.com/v1      # or Gemini / Groq / any OpenAI-compatible URL
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-...                          # never commit this; .env is git-ignored
```

---

## Using the web app

```bash
streamlit run app.py
```

1. **Paste the brief** and click **Find creators**.
2. If the brief doesn't say the **budget, platform or goal**, a small form asks for them. The agent never guesses these.
3. **Results:**
   - totals: shortlisted count, total cost, budget, amount left
   - a table with every creator's numbers and score components (fit, engagement, value, audience), plus
     cost per engagement and **"prices as of"** date
   - **Why each creator**: one-line reasons
   - **Trade-offs**, plus **Next in line** alternates that didn't fit the budget
   - yellow notes when the agent **widened filters** or budget is left unspent
4. **"How I read the brief"** shows the structured brief, so you can check the agent understood correctly.
5. **Chat box** at the bottom: type follow-ups (see [below](#follow-up-requests)).
6. **Sidebar:** shows AI mode, matching mode, database size, a synthetic-data warning, and **New brief**.

---

## Using the command line

```bash
# Run one brief
python -m creator_agent.cli brief "Need Instagram creators for a clean beauty serum, 1 reel + 2 stories each, budget 4 lakh, goal app installs"

# Interactive: a brief, then follow-ups
python -m creator_agent.cli chat

# A hand-written structured brief (skips parsing, useful for testing scoring)
python -m creator_agent.cli brief-json my_brief.json

# Reload the database after changing the data file
python -m creator_agent.cli rebuild-db
```

Example `my_brief.json`:

```json
{
  "budget_total": 400000,
  "platforms": ["Instagram"],
  "deliverables": {"reel": 1, "story": 2},
  "niche": ["clean beauty", "skincare"],
  "audience": {"age_band": "18-24", "gender": "female", "locations": ["Mumbai"]},
  "goal": "conversions",
  "exclusions": {"brands": ["DermaPure"]}
}
```

Sample output (synthetic data, AI on):

```
[AI on: gemma4:e4b | matching: ollama]

Read the brief using llm. Searched the whole database: 253 creators passed the filters.
Shortlisted 10 for ₹2,16,500 of ₹4,00,000 (₹1,83,500 left).

 1. @syn_simran_skincare_0438  [Instagram, Skincare, mid]  169,369 followers, ER 3.52%  cost ₹80,500  score 0.83  (prices as of 2026-11-21)
    fit 1.00 | engagement 0.84 | value 0.89 | audience 0.5
    Highest overall score with perfect niche fit and large follower base.
 2. @syn_meera_skincare_0119  [Instagram, Skincare, nano]  3,014 followers, ER 5.81%  cost ₹4,500  score 0.82  (prices as of 2025-11-14)
    fit 0.85 | engagement 0.86 | value 0.37 | audience 1.0
    Excellent niche fit and high engagement rate at a very low cost.
 ...
```

---

## Follow-up requests

Follow-ups **change the brief and rerun the full search**, so every answer still goes through the same filters,
scoring and budget maths.

| You type | What changes |
|---|---|
| `show cheaper options` | caps each creator's package at 70% of the current median price |
| `swap out anyone under 50k followers` | minimum followers = 50,000 |
| `only creators under 1M followers` | maximum followers = 1,000,000 |
| `remove @syn_simran_skincare_0438` | that creator is excluded |
| `only YouTube` / `add Instagram` | changes platforms |
| `budget 6 lakh` | new total budget |
| `focus on engagement` | goal changes, so the score weights change |
| `15 creators` | shortlist size |
| `tell me more about @handle` | shows the creator's full record |

These work **without AI**. With AI on, free-form requests work too (e.g. *"swap the makeup people for skincare
ones and keep it under 3 lakh"*).

**Automatic widening.** If the filters leave fewer than 15 candidates, the agent relaxes filters one step at a
time and **tells you what it changed**. Order: its own per-creator budget cap first, then language, city,
maximum followers, minimum followers. It **never** relaxes the platform, the total budget or exclusions.

---

## How it works

```
 brief text
    │
    ▼
 1. PARSE      AI turns the text into a strict, validated Brief (Pydantic). Rules fill anything the AI missed.
    │          No AI? Rules do it all. Missing budget / platform / goal → ask the user.
    ▼
 2. FILTER     SQL over the WHOLE database: platform, has prices for the requested deliverables,
    │          package cost within budget, competitor exclusions, follower limits, language, city.
    ▼
 3. MATCH      Each creator has a short text profile (niche, content style, language, audience, past brands).
    │          Brief vs. profile similarity via embeddings (nomic-embed-text) or TF-IDF.
    ▼
 4. SCORE      In code: fit · engagement-within-tier · value · audience, weighted by campaign goal.
    │
    ▼
 5. SHORTLIST  Top 30 go to the AI to rerank and explain (it only sees those 30, with their real numbers).
               Budget split is ALWAYS computed in code: walk the ranked list, keep whoever still fits.
```

**Design rule: code does the numbers; the AI does understanding and judgement.** AI models are unreliable at
filtering and comparing numbers across many rows, so the AI never sees the full database, never filters, and its
maths is never trusted. Creator IDs it invents are discarded.

**The agent's tools** (`creator_agent/tools.py`):

| Tool | Does |
|---|---|
| `search_creators(brief)` | steps 2–4, with automatic widening |
| `get_creator(id_or_handle)` | the full record for one creator |
| `build_package(creator_ids, brief)` | costs out a set of creators for the brief's deliverables |

---

## How scoring works

Every candidate gets four component scores from 0 to 1 (higher is better). All are stored and shown, so any
ranking can be explained.

| Component | Question it answers | How it's computed |
|---|---|---|
| **fit** | Does their content match the brief? | similarity between brief and creator profile, scaled within this search (best = 1) |
| **engagement** | Is their engagement good *for their size*? | engagement-rate percentile among creators on the **same platform and follower tier**, across the whole database |
| **value** | How much engagement per rupee? | cost per expected engagement = package cost ÷ (followers × engagement rate × number of deliverables); cheapest = 1 |
| **audience** | Does their audience match the target? | average of age-band match, gender split and top-city match, only for what the brief asks **and** the data has |

**Final score** = weighted sum, with weights chosen by campaign goal:

| Goal | fit | engagement | value | audience |
|---|---|---|---|---|
| awareness | 0.35 | 0.15 | 0.30 | 0.20 |
| engagement | 0.30 | 0.35 | 0.15 | 0.20 |
| conversions | 0.40 | 0.20 | 0.15 | 0.25 |

Details worth knowing:

- **Missing audience data is neutral (0.5), never a match.** If a brief gives no audience targets, the audience
  weight is shared among the other three.
- **Engagement is compared within tiers** because small creators naturally have higher engagement rates. A
  3% rate is excellent for a 500k creator and weak for a 5k one.
- **Package cost** = Σ (quantity × price) for the requested deliverables on that creator's platform. Instagram:
  reel / post / story. YouTube: video / short. If a creator has no price for a requested deliverable, they're
  left out rather than guessed. If the brief names a platform but no deliverables for it, 1 reel (Instagram) or
  1 video (YouTube) is assumed.
- **Weak fits are held back.** Creators with fit below 0.3 only appear when there aren't enough good fits.
- **One creator can take at most 50% of the budget** by default, so a single star can't eat everything.

---

## Tuning the results

All tuning lives in **`config/weights.yaml`**. No code changes are needed.

```yaml
weights:            # one set per goal; normalised automatically
  awareness:   {fit: 0.35, engagement: 0.15, value: 0.30, audience: 0.20}
  ...
tiers:              # follower cut-offs: PLACEHOLDERS, confirm with the client
  nano: 10000       # under 10k
  micro: 100000     # 10k–100k
  mid: 500000       # 100k–500k
  macro: 1000000    # 500k–1M
  mega: .inf        # 1M+
rerank_pool_size: 30              # how many top candidates the AI sees
shortlist_min: 8
shortlist_max: 10
min_fit_for_shortlist: 0.3        # below this, only used to top up
min_results_before_widening: 15
max_budget_share_per_creator: 0.5
```

**Common adjustments**

| Problem | Try |
|---|---|
| Off-topic creators in the shortlist | raise `fit` weight, or `min_fit_for_shortlist` to 0.4 |
| Too many tiny creators | lower `engagement`, raise `value`, or set a minimum follower count in the brief |
| One big creator takes most of the budget | lower `max_budget_share_per_creator` to 0.3 |
| Too few creators found | lower `min_results_before_widening` or check exclusions |

**Niche vocabulary:** `config/niche_map.yaml` maps messy labels to standard niches ("skin care" → Skincare) and
links brief words to niches ("serum" → Skincare). It matters most when embeddings are off.

**The right way to tune:** use the [evaluation](#evaluation-measuring-quality). Change one thing, rerun, compare.

---

## Using your real creator data

### Step 1: Export

Export the sheet as **CSV or Excel**. Column names should match the table below. Rename them in the sheet if
needed.

| Column | Required? | Example | Notes |
|---|---|---|---|
| `creator_id` | yes | `C0042` | any unique ID |
| `name` | yes | `Aanya S.` | |
| `handle` | yes | `@aanya.glow` | |
| `platform` | yes | `Instagram` / `YouTube` | |
| `followers` | yes | `125000` | plain number |
| `engagement_rate` | yes | `3.2%`, `3.2` or `0.032` | all three formats are understood |
| `cost_per_reel`, `cost_per_post`, `cost_per_story` | Instagram | `45000` | ₹; blank if not offered |
| `cost_per_video`, `cost_per_short` | YouTube | `90000` | ₹ |
| `niche` | recommended | `Skincare` | messy labels get standardised |
| `content_style` | recommended | `honest reviews, minimal routines` | biggest boost to matching quality |
| `language` | optional | `Hindi` | |
| `city` | optional | `Mumbai` | where the creator is based |
| `audience_age` | optional | `18-24` | main audience age band |
| `audience_female_pct` | optional | `72` | % female audience |
| `audience_top_city` | optional | `Delhi` | |
| `past_brands` | optional | `GlowLab, SunShield` | used for competitor exclusions |
| `last_updated` | recommended | `2026-11-21` | shown as "prices as of"; older than 6 months gets flagged |

Optional columns can be missing entirely. The pipeline skips what it doesn't have and never invents values.

### Step 2: Audit (changes nothing)

```bash
python scripts/clean_data.py path/to/creators.xlsx --audit-only
```

This prints column types, missing values per column, every niche label with its proposed standard label, how
engagement rate is formatted, and flagged rows. **Review this before cleaning.** Add unknown niche labels to
`config/niche_map.yaml`.

### Step 3: Clean and load

```bash
python scripts/clean_data.py path/to/creators.xlsx    # → data/clean/creators_clean.csv + data_quality_report.md
python -m creator_agent.cli rebuild-db                # load it into SQLite
```

Cleaning trims spaces, standardises niches, converts engagement to a plain percent, and **flags** (never
silently deletes) rows with problems:

| Flag | Meaning |
|---|---|
| `missing_all_prices` | no price at all, so the creator can never be shortlisted |
| `ambiguous_engagement` | a value like `0.5` could mean 0.5% or 50%; check it |
| `suspicious_engagement` | over 25%; probably a data error |
| `missing_followers` / `missing_engagement_rate` | can't be scored |

> Keep real data **separate** from the synthetic file. Never mix the two.
> Real client data probably shouldn't be committed to Git. Add its path to `.gitignore`.

---

## Evaluation: measuring quality

The honest test is whether the agent picks the creators the client **actually** chose for past campaigns.

1. Add one JSON file per past campaign to `eval/briefs/` (aim for 10–15):

```json
{
  "name": "Glow serum launch, Mar 2026",
  "brief": "<the brief exactly as the client received it>",
  "picks": ["@creator1", "@creator2", "@creator3"]
}
```

2. Run:

```bash
python eval/run_eval.py              # with AI parsing
python eval/run_eval.py --rules-only # faster, no AI
```

3. Read the result: for each brief, how many of the client's picks were in the agent's top 10, plus the misses,
   then an overall **recall@10**.

```
brief                                          hits@10  missed
Glow serum launch, Mar 2026                      3/4     @creator3
Overall recall@10: 3/4 = 75%
```

The two `synthetic_example_*.json` files only show the format: fake brief, fake data, so their score means
nothing. Delete them once real briefs are in.

---

## Configuration reference

### `.env`

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `auto` | `auto` (use Ollama if the model is downloaded), `none`, `ollama`, `openai_compatible` |
| `LLM_BASE_URL` | `http://localhost:11434/v1` | any OpenAI-compatible chat endpoint |
| `LLM_MODEL` | `qwen3:4b` | model name (`ollama list` shows yours) |
| `LLM_API_KEY` | empty | only for hosted APIs; never printed or logged |
| `EMBEDDINGS_BACKEND` | `auto` | `auto` (Ollama if `EMBED_MODEL` is downloaded), `ollama`, `tfidf` |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama server |
| `EMBED_MODEL` | `nomic-embed-text` | embedding model |
| `CREATORS_CSV` | `data/clean/creators_clean.csv` | data file loaded by `rebuild-db` |
| `CREATORS_DB` | `data/creators.db` | SQLite database file |

### Config files

| File | Controls |
|---|---|
| `config/weights.yaml` | score weights per goal, follower tiers, shortlist size, widening, budget cap |
| `config/niche_map.yaml` | niche label clean-up, brief-word → niche links |

---

## Project layout

```
app.py                       Streamlit web app
creator_agent/
  config.py                  settings from .env, loads config files
  storage.py                 ALL database access: swap this one file to move to Postgres + pgvector
  brief.py                   Brief model (Pydantic); AI parsing + rule-based parsing
  llm.py                     minimal OpenAI-compatible client (Ollama by default), no SDK
  embeddings.py              creator profiles; semantic matching (Ollama embeddings or TF-IDF), cached in SQLite
  scoring.py                 the four score components and the weighted total
  tools.py                   search_creators / get_creator / build_package, plus automatic widening
  shortlist.py               AI rerank, reasons, trade-offs, budget split in code
  agent.py                   conversation session; follow-up handling
  cli.py                     command-line interface
config/
  weights.yaml               tuning
  niche_map.yaml             niche vocabulary
data/
  raw/synthetic_creators.csv     SYNTHETIC demo data (messy on purpose)
  clean/creators_clean.csv       cleaned output
  clean/data_quality_report.md   audit report
  creators.db                    SQLite database (generated, git-ignored)
scripts/
  generate_synthetic.py      makes the fake demo database
  clean_data.py              audit + clean any CSV/Excel export
eval/
  run_eval.py                recall@10 against the client's past picks
  briefs/                    one JSON per past campaign
tests/test_core.py           checks for parsing, filters, budget maths, follow-ups (no AI needed)
```

No agent frameworks such as LangChain: the pipeline is plain Python, so every step is easy to read and debug.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Sidebar says **AI off** but Ollama is installed | Is Ollama running (`ollama list`)? Does `LLM_MODEL` in `.env` exactly match a name in that list? |
| Says **matching: tfidf** | run `ollama pull nomic-embed-text` and make sure Ollama is running |
| "Read the brief using rules (LLM reply was unusable…)" | the model returned bad JSON; it falls back to rules automatically. A larger model helps. |
| Very slow with AI on | use a smaller model (`qwen3:4b`), or `LLM_PROVIDER=none` for instant rule-based results |
| "No creators match these hard rules" | budget too small for the deliverables, or too many exclusions |
| Results didn't change after editing data | run `python -m creator_agent.cli rebuild-db` |
| Many "ambiguous_engagement" flags | check how the source sheet records engagement rate and fix it there |
| Run the tests | `pytest -q` |

---

## Limitations and roadmap

**Current limitations**

- Demo data is synthetic. Rankings mean nothing until real data is loaded.
- Follower-tier cut-offs are placeholders until the client confirms them.
- Deliverables are interpreted **per creator** ("1 reel + 2 stories" = what each creator does).
- Small local models sometimes misread a brief. Check **"How I read the brief"** in the app.
- Only Instagram and YouTube are supported so far.
- Matching quality depends on how descriptive `content_style` and `niche` are in the data.

**Roadmap**

- FastAPI endpoint so other tools can call the agent
- Supabase Postgres + pgvector storage (only `storage.py` changes)
- One-click installer for non-technical users
- More platforms (e.g. LinkedIn, Moj, Josh)
- Weight tuning from evaluation results
