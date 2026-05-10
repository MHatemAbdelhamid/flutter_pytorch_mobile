# Museum Consultant Partnership — AI-Run Outreach System

End-to-end pipeline to find US museum consultants, score them for fit, and
send personalized partnership outreach for a **virtual AI tour guide** product
on a **revenue-share** model. Built to run with free tools + Python scripts.

## What it does

```
seeds.txt ──▶ discover.py ──▶ consultants.csv
                                    │
                                    ▼
                              enrich.py ──▶ enriched.csv + data/sites/*.txt
                                    │
                                    ▼
                              score.py  ──▶ scored.csv  (1–10 fit score + reasoning)
                                    │
                                    ▼
                              outreach.py ──▶ outreach.csv  (subject + body per consultant)
                                    │
                                    ▼
                              tracker.py ──▶ followup.csv  (send / replied / follow-up)
```

Each script is idempotent and caches to disk so you can stop/resume.

## Strategic plan

### Target profile
A "good partner" consultant has all of:
- **Active museum clients in last 24 months** (named on their site / case studies)
- **Tech or visitor-experience focus** (digital, interpretation, audience engagement)
- **Solo or small-firm structure** (fast decisions, motivated by rev share)
- **Visible network** (AAM/MCN speaker, board roles, podcast guest)

### Why a virtual AI tour guide sells well via consultants
- Replaces or augments docent programs — consultants are often hired to fix this exact gap
- Low-lift for museums (mobile app, no hardware)
- Consultants get a clean ROI story (visitor satisfaction up, docent burden down)
- Rev-share is attractive vs. hourly consulting income

### Discovery sources (free)
| Source | What you get | URL |
|---|---|---|
| AAM "Find a Pro" directory | Vetted consultants, filterable by specialty | aam-us.org/programs/find-a-pro |
| AASLH consultant directory | History/regional museum consultants | aaslh.org |
| MCN past speakers | Most tech-aligned conference | mcn.edu |
| AAM Annual Meeting speakers | Largest museum conference | annualmeeting.aam-us.org |
| LinkedIn via DuckDuckGo | `site:linkedin.com/in "museum consultant"` | duckduckgo.com |
| Google Scholar / press releases | Case studies naming consultant + museum | scholar.google.com |

### Outreach cadence
- **Day 0**: Personalized email (references their 2–3 most recent museum projects)
- **Day 4**: Short bump — one-line value prop + ask for 15 min
- **Day 11**: LinkedIn connect + voice note
- **Day 21**: Break-up email ("closing your file")
- **Conference catch**: If they speak at AAM/MCN, send 2 weeks before with "will you be at X?"

### Deal terms (default — edit in `config.py`)
- **20% rev share** of first-year contract value, paid quarterly
- **10% recurring** for years 2+ if they stay engaged in account
- **30-day attribution window** from intro
- **No exclusivity** required

## How to run

```bash
cd museum-consultant-research
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# One-time: edit config.py with your product info + deal terms
$EDITOR config.py

# 1. Discover ~100–200 candidate consultants
python discover.py

# 2. Scrape their websites for context
python enrich.py

# 3. Score fit with AI (uses ANTHROPIC_API_KEY if set, else writes prompts to file)
python score.py

# 4. Generate personalized emails for top 50
python outreach.py --top 50

# 5. After sending: log replies and generate follow-ups
python tracker.py --mark-sent
python tracker.py --generate-followups
```

### AI provider
Scripts use Claude if `ANTHROPIC_API_KEY` is set (Anthropic gives ~$5 free credit),
OpenAI if `OPENAI_API_KEY` is set, or write prompts to `data/prompts_to_run.txt`
for you to paste into claude.ai or chatgpt.com manually (truly free path).

## Files
- `config.py` — product, value prop, deal terms (edit before running)
- `seeds.txt` — search queries for the discovery phase
- `discover.py` — finds candidate consultants
- `enrich.py` — scrapes each consultant's site
- `score.py` — AI-scores fit 1–10
- `outreach.py` — generates personalized emails
- `tracker.py` — logs sends, replies, follow-ups
- `prompts/` — prompt templates (you can edit the tone here)
- `data/` — all generated CSVs and cached HTML

## Ethics / ToS notes
- LinkedIn scraping violates their ToS; we search via DuckDuckGo and visit only
  the public profile URL surface. Don't attempt logged-in scraping.
- Respects `robots.txt` and 1 req/sec rate limit per host.
- All extracted info is from public web pages.
