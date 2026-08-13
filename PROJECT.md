# Exhibitor Intel — Build Brief

> Hand this file to Claude Code as the project spec. It contains the goal, the
> free stack, phased tasks, acceptance criteria, and hard constraints.
> Total infrastructure cost: ₹0.

---

## 1. Goal

Build a tool that takes a public trade-show exhibitor directory URL and returns
an enriched, ICP-scored B2B lead sheet in Excel/CSV.

**Input:** one event exhibitor page URL
**Output:** `.xlsx` with three sheets — Leads, Priority leads, Industry breakdown

This is a portfolio project for a B2B industrial-tech marketer. It must be
**demoable in 60 seconds** and **explainable to a non-technical hiring manager**.
Working and shipped beats architecturally perfect.

---

## 2. The free stack (all verified free tiers, no credit card)

| Layer | Tool | Cost | Notes |
|---|---|---|---|
| Static scraping | `requests` + `beautifulsoup4` | Free | Start here always |
| JS-rendered pages | `playwright` (chromium) | Free | Only when BS4 returns empty |
| LLM-ready extraction | `crawl4ai` (Apache 2.0) | Free | Phase 3 upgrade — clean markdown out |
| LLM (primary) | Groq — `console.groq.com` | Free | ~30 RPM / 1,000 req/day, no card |
| LLM (fallback) | Google AI Studio — Gemini Flash | Free | ~1,500 req/day, no card |
| LLM (last resort) | Ollama, local | Free | Offline, no rate limit, slower |
| Data handling | `pandas` + `openpyxl` | Free | Excel writing |
| UI (Phase 4) | `streamlit` | Free | Local, or free Streamlit Community Cloud |
| Hosting/repo | GitHub public repo | Free | This IS the portfolio |
| Secrets | `.env` + `python-dotenv` | Free | Never commit keys |

**Avoid:** Firecrawl self-hosted (AGPL — licensing friction on a public repo),
any paid enrichment API (ZoomInfo, Apollo, Clearbit), paid proxies.

```bash
pip install requests beautifulsoup4 pandas openpyxl python-dotenv
pip install playwright && playwright install chromium
pip install crawl4ai streamlit   # phases 3-4
```

---

## 3. Hard constraints — do not violate these

These are non-negotiable. They protect the user legally and keep the scraper
from being blocked mid-run.

1. **Never scrape LinkedIn.** It breaks their ToS and gets IPs banned. Company
   LinkedIn URLs are read from the company's *own website footer* only.
2. **Companies only, never individuals.** No personal names, personal emails,
   phone numbers, or job titles of specific people. Firmographic data only.
   (India DPDP Act / GDPR exposure otherwise.)
3. **Check `robots.txt` before every fetch.** Skip disallowed URLs, log it.
4. **Rate limit: 1 request/second minimum delay.** Never parallelise fetches
   against a single domain.
5. **Honest User-Agent** identifying the tool and a contact address.
6. **Revenue is an ESTIMATE BAND, always labelled as such.** The LLM infers it
   from public signals. Never present it as a verified figure, never output a
   precise number.
7. **LLM must return "unknown" rather than guess.** Set `temperature=0.1`,
   enforce JSON mode, and state the no-invention rule in the system prompt.
8. **Never commit API keys.** `.env` in `.gitignore` from commit one.

---

## 4. Phased build

Ship each phase before starting the next. Phase 1 alone is a valid portfolio
piece — do not let scope creep delay the first real run.

### Phase 1 — Working core (target: 1 weekend)

Starting code already exists in `src/exhibitor_intel.py` and
`src/playwright_loader.py`. Tasks:

- [ ] Move config out of `__main__` into a `config.yaml` + CLI args
      (`--url`, `--event-name`, `--icp`, `--out`, `--limit`)
- [ ] Move secrets to `.env` via `python-dotenv`
- [ ] Add SQLite cache (`data/cache.db`) keyed on URL so re-runs don't re-fetch
      or re-spend LLM quota. This matters — you will re-run many times.
- [ ] Add resumability: if the run dies at company 240 of 400, `--resume`
      continues instead of restarting
- [ ] Structured logging to `logs/run.log` (which URLs skipped and why)
- [ ] Graceful degradation: any single company failing must never kill the run

**Acceptance:** run against one real event, produce a populated .xlsx, zero
crashes, log explains every blank row.

### Phase 2 — Selector intelligence

Every event site has a different layout. Right now the user hand-writes CSS
selectors, which is the main friction point.

- [ ] `--auto-detect` mode: heuristically find the repeating card element
      (look for the most common repeated DOM structure containing an outbound
      link and a heading), propose selectors, print them for confirmation
- [ ] Adapter pattern in `src/adapters/` with prebuilt configs for the common
      event platforms: Swapcard, Map Your Show, Expo Logic, ExpoFP, a1000×
      generic fallback
- [ ] Auto-detect pagination vs infinite scroll vs single page
- [ ] `--dry-run` that prints the first 5 parsed exhibitors so the user can
      verify selectors before spending LLM quota on 400 companies

**Acceptance:** works on three structurally different real event sites without
hand-editing selectors.

### Phase 3 — Better enrichment

- [ ] Swap the raw-HTML text extraction for `crawl4ai` markdown output
      (materially better LLM input → better classification)
- [ ] Fetch 3 pages per company, not 2: homepage, about, products/solutions
- [ ] Tech-signal detection: regex + LLM pass for CAD/PLM/simulation/ERP
      mentions (CATIA, SOLIDWORKS, NX, Abaqus, Ansys, SAP, Teamcenter, ENOVIA).
      **This is the highest-value column for an industrial-software employer.**
- [ ] Confidence-weighted ICP scoring: penalise the score when the LLM reports
      low confidence, so thin-data companies don't rank falsely high
- [ ] Retry-with-backoff wrapper around both LLM providers on 429
- [ ] Optional: enrich country/size from OpenCorporates free tier where
      available (rate-limited, treat as best-effort)

**Acceptance:** on a 50-company sample, manual spot-check of 10 rows shows
correct industry classification on at least 8.

### Phase 4 — Product layer (this is what makes it shareable)

- [ ] Streamlit UI: paste URL → pick/confirm selectors → set ICP → progress bar
      → download .xlsx
- [ ] `--events` multi-event mode: run N events, then flag companies appearing
      at 3+ shows. **This is the standout feature** — cross-event presence is a
      real buying-intent signal that no single exhibitor list reveals.
- [ ] CRM dedupe: `--crm existing.csv` flags rows already in the pipeline so
      sales sees only net-new accounts
- [ ] Per-company first-touch email angle generated from `what_they_do`
      (draft only, clearly labelled as a draft)
- [ ] Summary dashboard sheet: industry mix, fit-score distribution, top 20

**Acceptance:** a non-technical marketer can run it start to finish without
touching code.

---

## 5. Repo structure

```
exhibitor-intel/
├── README.md              # problem → demo gif → how it works → setup
├── PROJECT.md             # this file
├── requirements.txt
├── .env.example           # GROQ_API_KEY=  GEMINI_API_KEY=
├── .gitignore             # .env, data/, logs/, __pycache__
├── config.example.yaml
├── src/
│   ├── exhibitor_intel.py     # pipeline orchestration
│   ├── playwright_loader.py   # JS-rendered pages
│   ├── llm.py                 # provider abstraction + fallback chain
│   ├── enrich.py              # site reading + classification
│   ├── scoring.py             # ICP fit logic
│   ├── export.py              # Excel/CSV writing
│   ├── cache.py               # SQLite fetch + LLM cache
│   └── adapters/              # per-platform selector configs
├── app.py                     # Streamlit UI (phase 4)
├── tests/
│   └── fixtures/              # saved HTML from 3 real events
└── data/output/               # gitignored
```

---

## 6. Prompts to give Claude Code

Work one phase at a time. Suggested opening prompts:

**Phase 1**
> Read PROJECT.md. Refactor src/exhibitor_intel.py into the module structure in
> section 5. Add CLI args, .env secrets, a SQLite cache for fetches and LLM
> responses, --resume, and structured logging. Keep all hard constraints in
> section 3. Don't add features beyond Phase 1.

**Phase 2**
> Implement Phase 2. Build the adapter pattern and --auto-detect. Save the HTML
> of three real event exhibitor pages into tests/fixtures/ and write tests that
> assert the parser extracts the right number of exhibitors from each.

**Phase 3**
> Implement Phase 3. Replace the text extraction with crawl4ai, add tech-signal
> detection for CAD/PLM/simulation tools, and add confidence-weighted scoring.

**Phase 4**
> Implement Phase 4, starting with the multi-event intent module, then the
> Streamlit UI.

**Useful throughout**
> Run it end to end against <real event URL> with --limit 10 and show me the
> output sheet before we scale up.

---

## 7. Definition of done

- Runs on three structurally different real event sites
- 400-company event completes in under an hour without a crash
- Zero rupees spent
- Public GitHub repo with a README that opens with the *problem*, not the code
- A demo GIF or 60-second Loom in the README
- One real output sheet (sensitive columns redacted) shared as proof

---

## 8. What to post when it's done

Do not wait for Phase 4 to post. After Phase 1's first real run:

1. The problem in two lines (400 exhibitors, nobody has time to research them)
2. A screenshot of the output sheet
3. The pipeline diagram
4. What surprised you in the data
5. Repo link in the first comment, not the post body

Then post again at Phase 2 and Phase 4. Three posts from one project beats
three unrelated posts.

---

## 9. Interview framing

**Problem:** exhibition lead gen is expensive and manual; the qualifying data is
already public.
**What I built:** a pipeline that scrapes public exhibitor directories, reads
each company's website with an LLM, and outputs an ICP-scored lead sheet.
**Hard part:** every event site has a different DOM, so I built an adapter
system with heuristic selector detection, plus a caching and resume layer so a
400-company run survives failures.
**Why it matters:** a small team can work an entire show's exhibitor list
without attending it.
**What I'd do next:** cross-event intent scoring — companies exhibiting at
three or more shows in a sector are actively investing there.
