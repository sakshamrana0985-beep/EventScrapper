"""
Exhibitor Intel — turn any trade show exhibitor list into a scored B2B lead sheet.

Pipeline:
  1. Scrape exhibitor list from an event website
  2. Visit each exhibitor's own website
  3. Use a free LLM to classify industry, offering, size signals, ICP fit
  4. Export a sorted Excel/CSV lead sheet

Cost: zero. Uses Groq free tier with Gemini fallback.
"""

import csv
import json
import os
import re
import time
from dataclasses import dataclass, asdict, field
from typing import Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
import pandas as pd

USER_AGENT = "ExhibitorIntel/1.0 (B2B market research; contact: you@example.com)"
REQUEST_DELAY = 1.0          # seconds between requests — be a good citizen
TIMEOUT = 20

GROQ_KEY = os.getenv("GROQ_API_KEY")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")


# ----------------------------------------------------------------------------
# Data model
# ----------------------------------------------------------------------------

@dataclass
class Exhibitor:
    name: str
    website: Optional[str] = None
    booth: Optional[str] = None
    source_event: str = ""
    # enriched fields
    industry: str = ""
    sub_industry: str = ""
    what_they_do: str = ""
    products: str = ""
    company_size_signal: str = ""
    revenue_band_estimate: str = ""
    hq_location: str = ""
    tech_signals: str = ""
    linkedin_company_url: str = ""
    icp_fit_score: int = 0
    why_a_lead: str = ""
    confidence: str = ""
    notes: str = ""


# ----------------------------------------------------------------------------
# Polite fetching
# ----------------------------------------------------------------------------

_robots_cache: dict = {}


def robots_allows(url: str) -> bool:
    """Check robots.txt before fetching. Cached per domain."""
    parsed = urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    if base not in _robots_cache:
        rp = RobotFileParser()
        rp.set_url(urljoin(base, "/robots.txt"))
        try:
            rp.read()
        except Exception:
            _robots_cache[base] = None
            return True
        _robots_cache[base] = rp
    rp = _robots_cache[base]
    if rp is None:
        return True
    try:
        return rp.can_fetch(USER_AGENT, url)
    except Exception:
        return True


def fetch(url: str) -> Optional[str]:
    if not robots_allows(url):
        print(f"  [robots.txt disallows] {url}")
        return None
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        time.sleep(REQUEST_DELAY)
        if r.status_code == 200 and "text/html" in r.headers.get("content-type", ""):
            return r.text
    except Exception as e:
        print(f"  [fetch failed] {url}: {e}")
    return None


# ----------------------------------------------------------------------------
# Step 1 — scrape the exhibitor list
# ----------------------------------------------------------------------------

def scrape_exhibitor_list(url: str, event_name: str,
                          item_selector: str,
                          name_selector: Optional[str] = None,
                          link_selector: Optional[str] = None,
                          booth_selector: Optional[str] = None) -> list[Exhibitor]:
    """
    Generic exhibitor-directory scraper.

    Every event site has a different layout, so you pass CSS selectors.
    Open the exhibitor page, right-click one card -> Inspect, and read them off.

    Example (a typical card layout):
        item_selector  = "div.exhibitor-card"
        name_selector  = "h3.exhibitor-name"
        link_selector  = "a.website-link"
        booth_selector = "span.booth-number"

    If the list is rendered by JavaScript and comes back empty, switch to the
    Playwright loader in playwright_loader.py.
    """
    html = fetch(url)
    if not html:
        print("Could not load the exhibitor page.")
        return []

    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select(item_selector)
    print(f"Found {len(cards)} exhibitor cards on {url}")

    out = []
    for card in cards:
        name_el = card.select_one(name_selector) if name_selector else card
        name = name_el.get_text(strip=True) if name_el else None
        if not name:
            continue

        website = None
        if link_selector:
            a = card.select_one(link_selector)
            if a and a.get("href"):
                website = urljoin(url, a["href"])
        else:
            a = card.find("a", href=True)
            if a:
                website = urljoin(url, a["href"])

        booth = None
        if booth_selector:
            b = card.select_one(booth_selector)
            booth = b.get_text(strip=True) if b else None

        out.append(Exhibitor(name=name, website=website, booth=booth,
                             source_event=event_name))
    return out


# ----------------------------------------------------------------------------
# Step 2 — read each company's own website
# ----------------------------------------------------------------------------

ABOUT_HINTS = ("about", "company", "who-we-are", "profile", "overview")


def extract_site_text(website: str, max_chars: int = 6000) -> tuple[str, str]:
    """Grab homepage + an about page, return (clean_text, linkedin_company_url)."""
    texts, linkedin = [], ""

    html = fetch(website)
    if not html:
        return "", ""

    soup = BeautifulSoup(html, "html.parser")

    # company LinkedIn page is almost always linked in the footer — free, legal,
    # and no LinkedIn scraping required
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "linkedin.com/company" in href:
            linkedin = href.split("?")[0]
            break

    for tag in soup(["script", "style", "nav", "footer", "noscript"]):
        tag.decompose()
    texts.append(soup.get_text(" ", strip=True))

    # follow one "about" style link for better signal
    about_url = None
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        if any(h in a["href"].lower() for h in ABOUT_HINTS):
            about_url = urljoin(website, a["href"])
            break
    if about_url and about_url != website:
        ah = fetch(about_url)
        if ah:
            asoup = BeautifulSoup(ah, "html.parser")
            for tag in asoup(["script", "style", "nav", "footer", "noscript"]):
                tag.decompose()
            texts.append(asoup.get_text(" ", strip=True))

    combined = re.sub(r"\s+", " ", " ".join(texts))
    return combined[:max_chars], linkedin


# ----------------------------------------------------------------------------
# Step 3 — LLM classification (free tier, with fallback)
# ----------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a B2B market research analyst. You read a company's website text and output structured firmographic data.

Rules:
- Output ONLY valid JSON. No markdown, no backticks, no preamble.
- If a field cannot be determined from the text, use "unknown". Never invent facts.
- revenue_band_estimate must be a rough band ("<$1M", "$1-10M", "$10-50M", "$50-250M", "$250M+", "unknown") and is an INFERENCE from signals like employee count, global offices, and customer logos — not a verified figure.
- confidence must be "high", "medium", or "low" based on how much usable text you were given.
"""

USER_TEMPLATE = """Company name: {name}
Website: {website}
Website text:
\"\"\"{text}\"\"\"

Our ICP (score fit against this): {icp}

Return JSON with exactly these keys:
industry, sub_industry, what_they_do, products, company_size_signal,
revenue_band_estimate, hq_location, tech_signals, icp_fit_score, why_a_lead, confidence

- what_they_do: one sentence, plain English
- products: comma-separated list, max 5
- company_size_signal: e.g. "50-200 employees (careers page)", or "unknown"
- tech_signals: any CAD/PLM/simulation/ERP/cloud tools mentioned, else "unknown"
- icp_fit_score: integer 0-100 for fit against our ICP
- why_a_lead: one sentence on why they are or are not worth contacting
"""


def call_groq(system: str, user: str) -> Optional[str]:
    if not GROQ_KEY:
        return None
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_KEY}",
                     "Content-Type": "application/json"},
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
            },
            timeout=60,
        )
        if r.status_code == 429:
            print("  [groq rate limited] falling back")
            return None
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"  [groq error] {e}")
        return None


def call_gemini(system: str, user: str) -> Optional[str]:
    if not GEMINI_KEY:
        return None
    try:
        r = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={GEMINI_KEY}",
            json={
                "system_instruction": {"parts": [{"text": system}]},
                "contents": [{"parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0.1,
                                     "responseMimeType": "application/json"},
            },
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        print(f"  [gemini error] {e}")
        return None


def classify(name: str, website: str, text: str, icp: str) -> dict:
    """Try Groq, fall back to Gemini. Never crash the pipeline."""
    user = USER_TEMPLATE.format(name=name, website=website or "unknown",
                                text=text[:6000], icp=icp)
    raw = call_groq(SYSTEM_PROMPT, user) or call_gemini(SYSTEM_PROMPT, user)
    if not raw:
        return {}
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        print(f"  [bad JSON] {name}")
        return {}


# ----------------------------------------------------------------------------
# Step 4 — run + export
# ----------------------------------------------------------------------------

def enrich_all(exhibitors: list[Exhibitor], icp: str) -> list[Exhibitor]:
    total = len(exhibitors)
    for i, ex in enumerate(exhibitors, 1):
        print(f"[{i}/{total}] {ex.name}")
        if not ex.website:
            ex.notes = "no website found in exhibitor listing"
            continue

        text, linkedin = extract_site_text(ex.website)
        ex.linkedin_company_url = linkedin
        if not text:
            ex.notes = "website unreachable or blocked"
            continue

        data = classify(ex.name, ex.website, text, icp)
        if not data:
            ex.notes = "classification failed"
            continue

        ex.industry = data.get("industry", "")
        ex.sub_industry = data.get("sub_industry", "")
        ex.what_they_do = data.get("what_they_do", "")
        ex.products = data.get("products", "")
        ex.company_size_signal = data.get("company_size_signal", "")
        ex.revenue_band_estimate = data.get("revenue_band_estimate", "")
        ex.hq_location = data.get("hq_location", "")
        ex.tech_signals = data.get("tech_signals", "")
        ex.why_a_lead = data.get("why_a_lead", "")
        ex.confidence = data.get("confidence", "")
        try:
            ex.icp_fit_score = int(data.get("icp_fit_score", 0))
        except (TypeError, ValueError):
            ex.icp_fit_score = 0
    return exhibitors


def export(exhibitors: list[Exhibitor], basename: str) -> None:
    df = pd.DataFrame([asdict(e) for e in exhibitors])
    df = df.sort_values("icp_fit_score", ascending=False)

    csv_path = f"{basename}.csv"
    xlsx_path = f"{basename}.xlsx"
    df.to_csv(csv_path, index=False, quoting=csv.QUOTE_MINIMAL)

    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Leads")
        hot = df[df["icp_fit_score"] >= 70]
        if not hot.empty:
            hot.to_excel(writer, index=False, sheet_name="Priority leads")
        summary = (df.groupby("industry")
                     .agg(companies=("name", "count"),
                          avg_fit=("icp_fit_score", "mean"))
                     .round(1)
                     .sort_values("companies", ascending=False))
        summary.to_excel(writer, sheet_name="Industry breakdown")

    print(f"\nWrote {csv_path} and {xlsx_path}")
    print(f"{len(df)} companies | {len(df[df['icp_fit_score'] >= 70])} priority leads")


# ----------------------------------------------------------------------------

if __name__ == "__main__":
    EVENT_URL = "https://example-event.com/exhibitor-list"
    EVENT_NAME = "Example Manufacturing Expo 2026"

    ICP = ("Mid-to-large manufacturing, automotive, aerospace and industrial "
           "engineering companies that design physical products and would "
           "benefit from CAD, simulation, PLM or digital twin software.")

    exhibitors = scrape_exhibitor_list(
        url=EVENT_URL,
        event_name=EVENT_NAME,
        item_selector="div.exhibitor-card",
        name_selector="h3",
        link_selector="a",
        booth_selector="span.booth",
    )

    if exhibitors:
        enrich_all(exhibitors, ICP)
        export(exhibitors, "data/output/exhibitor_intel")
