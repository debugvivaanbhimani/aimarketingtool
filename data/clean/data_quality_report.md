# Data quality report

> **This file is SYNTHETIC test data. None of it describes real creators.**

Rows: **600**

## Columns

| column | type | missing |
|---|---|---|
| creator_id | str | 0 |
| name | str | 0 |
| handle | str | 0 |
| platform | str | 0 |
| niche | str | 0 |
| content_style | str | 0 |
| language | str | 0 |
| city | str | 39 |
| followers | int64 | 0 |
| avg_views | int64 | 0 |
| engagement_rate | str | 0 |
| cost_per_reel | float64 | 196 |
| cost_per_post | float64 | 196 |
| cost_per_story | float64 | 196 |
| cost_per_video | float64 | 421 |
| cost_per_short | float64 | 421 |
| audience_age | str | 23 |
| audience_female_pct | float64 | 41 |
| audience_top_city | str | 0 |
| past_brands | str | 245 |
| last_updated | str | 41 |
| is_synthetic | bool | 0 |

## Niche labels (29 distinct raw labels)

| raw label | rows | becomes |
|---|---|---|
| Beauty | 48 | Beauty |
| Travel | 43 | Travel |
| Gaming | 40 | Gaming |
| Comedy | 40 | Comedy |
| Lifestyle | 40 | Lifestyle |
| Mom Blogger | 28 | Parenting |
| Personal Finance | 28 | Finance |
| Parenting | 25 | Parenting |
| Education | 23 | Education |
| EdTech | 18 | Education |
| Finance | 18 | Finance |
| Makeup | 17 | Makeup |
| Gym | 17 | Fitness |
| Skin-Care | 17 | Skincare |
| Food | 16 | Food |
| Fitness | 16 | Fitness |
| Technology | 16 | Tech |
| Make-up | 16 | Makeup |
| Foodie | 15 | Food |
| Skincare | 15 | Skincare |
| food & recipes | 14 | Food |
| Gadgets | 14 | Tech |
| Fashion | 14 | Fashion |
| Tech | 13 | Tech |
| Style | 13 | Fashion |
| skin care | 10 | Skincare |
| make up | 9 | Makeup |
| fashion & style | 9 | Fashion |
| Health & Fitness | 8 | Fitness |

## Engagement rate format

- with a % sign: 312
- plain number of 1 or more (read as %): 167
- plain number under 1 (read as a fraction if 3+ decimals, else flagged): 121

Assumed meaning: (likes + comments) / followers, in percent. **Confirm with the data owner.**

## Flagged rows

- missing_all_prices: 17
- ambiguous_engagement: 13
