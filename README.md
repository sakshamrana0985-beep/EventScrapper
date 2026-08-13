# Exhibitor Intel

Turn any trade show exhibitor list into a scored, enriched B2B lead sheet — automatically, for free.

## The problem

B2B companies exhibit at dozens of trade shows a year. Every event publishes a public exhibitor directory with hundreds of companies. Marketing and sales teams either:

- attend the show and manually collect cards, or
- skip the show and lose the entire audience, or
- pay a data vendor thousands per year for enrichment

Meanwhile the list is sitting on a public webpage. Nobody has time to research 400 companies by hand.

## What this does

```
Event exhibitor page
        ↓  scrape names, booths, websites
Each company's own website
        ↓  extract homepage + about page text
Free LLM (Groq / Gemini)
        ↓  classify + score against your ICP
Excel workbook
        ├── Leads (all companies, sorted by fit)
        ├── Priority leads (fit ≥ 70)
        └── Industry breakdown (pivot)
```

Output columns: company, website, booth, industry, sub-industry, what they do,
products, size signal, revenue band estimate, HQ, tech signals, company LinkedIn
page, ICP fit score, why they're a lead, confidence.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium   # only needed for JS-heavy exhibitor pages

cp .env.example .env          # fill in GROQ_API_KEY / GEMINI_API_KEY
cp config.example.yaml config.yaml
```

Edit `config.yaml`: set the event URL/name, your ICP description, and the
CSS selectors for the event's exhibitor cards (right-click one card in your
browser → Inspect, read the class names off).

Then run it:

```bash
python -m src.exhibitor_intel --limit 10          # quick sanity check
python -m src.exhibitor_intel                      # full run
python -m src.exhibitor_intel --resume              # continue an interrupted run
```

All config values can also be passed as flags (`--url`, `--event-name`,
`--icp`, `--out`, `--limit`), which override `config.yaml`.

Every fetch and LLM classification is cached in `data/cache.db`, so re-runs
are fast and free. `--resume` additionally skips companies a previous run
already finished, so a run that dies partway through picks up where it left
off. Logs land in `logs/run.log` and explain every skipped or blank row.

## Free tier maths

Groq free tier is roughly 1,000 requests/day, which is ~1,000 companies
classified per day at zero cost. Gemini picks up the overflow. A 400-exhibitor
show costs nothing and runs in about 45 minutes (rate-limited on purpose).

## Ground rules baked in

- `robots.txt` is checked before every fetch
- 1 request/second, honest user agent
- **No LinkedIn scraping.** Company LinkedIn URLs are read from the company's
  own website footer, which is public and freely linked.
- **Companies only, not people.** No individual names, emails, or personal data.
- Revenue is an explicitly labelled *estimate band* inferred from public signals,
  never presented as a verified figure

## Roadmap

- [x] CLI flags + `config.yaml` instead of editing the file
- [x] SQLite cache for fetches and LLM calls, plus `--resume`
- [ ] Site-specific adapters (Swapcard, Map Your Show) so selectors are automatic
- [ ] Swap the requests layer for Crawl4AI (cleaner markdown → better LLM output)
- [ ] Dedupe against a CRM export so known accounts are flagged
- [ ] Streamlit UI: paste a URL, download the sheet
- [ ] Multi-event mode: find companies exhibiting at 3+ shows (high intent signal)
- [ ] Auto-generate a first-touch email angle per company

## Why I built it

I work in B2B industrial marketing. Exhibition lead generation is expensive and
manual, and most of the qualifying work happens on data that is already public.
This automates the research layer so a small team can work a show's entire
exhibitor list without attending it.
