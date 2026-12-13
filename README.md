# Creator Shortlister

An AI agent for influencer-marketing firms. Paste a brand's campaign brief and it returns a shortlist of the
best-fit creators from the **whole** creator database, with a reason for each, trade-offs and a budget split.
Follow-ups like *"show cheaper options"* or *"swap out anyone under 50k followers"* refine the results.

**It costs nothing to run per use.** Everything runs on the user's machine: SQLite, local matching, and
optionally a free local AI model through [Ollama](https://ollama.com). No API key is required. A firm can
add its own API key if it wants stronger explanations.

> ⚠️ The included database (`data/raw/synthetic_creators.csv`) is **synthetic**: 600 made-up creators
> (handles start with `syn_`) for development. Replace it with real data before using results.

## How it works

```
brief text ──► 1. parse into a strict brief (AI, or rules if no AI) ──► asks for budget/platform/goal if missing
           ──► 2. hard filters in SQL over every creator (platform, prices for the deliverables, budget, exclusions, followers)
           ──► 3. semantic match of the brief against each creator's profile
           ──► 4. scores in code: fit · engagement (within follower tier) · value (₹ per expected engagement) · audience
           ──► 5. top 30 go to the AI to rerank and explain; budget split always recomputed in code
```

Design rule: **code does the numbers, the AI does understanding and judgement.** The AI never sees the full
database and is never trusted with maths. With no AI at all, everything still works: rule-based parsing and
reasons written from the scores.

## Setup

```bash
python3 -m venv .venv            # Python 3.10+
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # then edit if needed
```

### Optional: turn the AI on (free, local)

```bash
# install Ollama from https://ollama.com, then:
ollama pull qwen3:4b             # ~2.5 GB; or set LLM_MODEL in .env to a model you already have
ollama pull nomic-embed-text     # ~0.3 GB; better semantic matching than the built-in TF-IDF
```

The app picks these up automatically (`LLM_PROVIDER=auto`). The sidebar and CLI show which mode is active.
To use a customer's own key instead, set `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, `LLM_MODEL` and
`LLM_API_KEY` in `.env`. Any OpenAI-compatible endpoint works (OpenAI, Gemini, Groq, ...).

## Running each part

| Step | Command |
|---|---|
| Regenerate synthetic data | `python scripts/generate_synthetic.py` |
| Audit a data file (changes nothing) | `python scripts/clean_data.py path/to/file.csv --audit-only` |
| Clean it | `python scripts/clean_data.py path/to/file.csv` → `data/clean/creators_clean.csv` + `data_quality_report.md` |
| Load into the database | `python -m creator_agent.cli rebuild-db` |
| One brief from the command line | `python -m creator_agent.cli brief "Need Instagram creators for ... budget 4 lakh ..."` |
| A hand-written structured brief | `python -m creator_agent.cli brief-json my_brief.json` |
| Interactive chat in the terminal | `python -m creator_agent.cli chat` |
| Web app | `streamlit run app.py` |
| Tests | `pytest -q` |
| Evaluation | `python eval/run_eval.py` (add `--rules-only` to skip the AI) |

### Using real data

1. Export the creator sheet as CSV or Excel.
2. Run the audit and check the report: column names, missing values, niche labels, engagement format.
3. Add any unmapped niche labels to `config/niche_map.yaml`.
4. Clean, then `rebuild-db`.

Expected columns (the synthetic file shows the format): `creator_id, name, handle, platform, niche,
content_style, language, city, followers, avg_views, engagement_rate, cost_per_reel, cost_per_post,
cost_per_story, cost_per_video, cost_per_short, audience_age, audience_female_pct, audience_top_city,
past_brands, last_updated`. Optional fields can be blank or missing: the pipeline skips what it doesn't have
and scores unknown audience data as neutral, never as a match.

## Tuning

Everything lives in `config/weights.yaml`:

- **weights**: one set per campaign goal (awareness / engagement / conversions)
- **tiers**: follower cut-offs for nano / micro / mid / macro / mega. *These are placeholders: confirm with the client.*
- **shortlist size**, **rerank pool size**, **max budget share per creator**, **when to widen filters**,
  **minimum fit for the shortlist**

Workflow: add past campaigns to `eval/briefs/` (brief text + the creators the client actually picked), run
`python eval/run_eval.py`, change weights, run again, and compare recall@10.

## Scoring, explained

| Component | Meaning | Computed as |
|---|---|---|
| fit | How well the profile matches the brief | embedding (or TF-IDF) similarity, scaled within the candidate pool |
| engagement | Engagement compared with similar-size creators | ER percentile within the same platform + follower tier, across the whole database |
| value | Cost efficiency | package cost ÷ (followers × ER × deliverables); cheapest = 1 |
| audience | Audience match | age band, gender split, top city, only where both brief and data have them |

Every component is stored and shown in the results table, so any ranking can be explained.

## Follow-ups the agent understands without AI

*show cheaper options* · *swap out anyone under 50k followers* · *only creators under 1M followers* ·
*remove @handle* · *only YouTube* / *add Instagram* · *budget 6 lakh* · *focus on engagement* ·
*15 creators* · *tell me more about @handle*. With AI on, free-form requests work too.

If a search finds too few creators, the agent widens the filters itself (its own budget-share cap first, then
language, city and follower limits) and says what it changed. It never relaxes the platform, the total budget
or exclusions.

## Project layout

```
app.py                      Streamlit UI
creator_agent/
  config.py                 settings (.env) and config loading
  storage.py                ALL database access (swap for Postgres + pgvector here)
  brief.py                  Brief model (Pydantic) + AI and rule-based parsing
  llm.py                    minimal OpenAI-compatible client (Ollama by default)
  embeddings.py             creator profiles + semantic matching (Ollama or TF-IDF)
  scoring.py                transparent scoring
  tools.py                  search_creators / get_creator / build_package
  shortlist.py              rerank, reasons, trade-offs, budget split in code
  agent.py                  session + follow-ups
  cli.py                    command line
config/weights.yaml         weights, tiers and limits
config/niche_map.yaml       niche label clean-up + related terms
scripts/                    synthetic data generator, audit/cleaner
eval/                       evaluation script + briefs
tests/                      pytest
```

## Roadmap

- FastAPI endpoint so other tools can call it
- Postgres + pgvector storage (only `storage.py` changes)
- Packaged installer for non-technical users
