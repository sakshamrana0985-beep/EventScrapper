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
pip install requests beautifulsoup4 pandas openpyxl
pip install playwright && playwright install chromium   # only for JS-heavy sites

export GROQ_API_KEY=...      # console.groq.com — free, no credit card
export GEMINI_API_KEY=...    # aistudio.google.com — free fallback
```

Then edit the config block at the bottom of `src/exhibitor_intel.py`:
set `EVENT_URL`, `EVENT_NAME`, your `ICP` description, and the CSS selectors
for the event's exhibitor cards.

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

- [ ] `--event` CLI flag instead of editing the file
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
