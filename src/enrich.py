"""
Polite fetching, exhibitor-list scraping, and per-company website reading.

Hard constraints from PROJECT.md section 3 live here: robots.txt is checked
before every fetch, requests are rate-limited to 1/second, and the user
agent identifies the tool honestly.
"""

import logging
import re
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from src.cache import Cache

USER_AGENT = "ExhibitorIntel/1.0 (B2B market research; contact: you@example.com)"
REQUEST_DELAY = 1.0
TIMEOUT = 20
ABOUT_HINTS = ("about", "company", "who-we-are", "profile", "overview")

log = logging.getLogger("exhibitor_intel")


@dataclass
class Exhibitor:
    name: str
    website: Optional[str] = None
    booth: Optional[str] = None
    source_event: str = ""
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


_robots_cache: dict = {}


def robots_allows(url: str) -> bool:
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


def fetch(url: str, cache: Optional[Cache] = None) -> Optional[str]:
    """Fetch a URL, honouring robots.txt and rate limiting. Cache-first."""
    if cache is not None:
        cached = cache.get_fetch(url)
        if cached is not None:
            return cached

    if not robots_allows(url):
        log.info("robots.txt disallows fetch: %s", url)
        return None

    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        time.sleep(REQUEST_DELAY)
        if r.status_code == 200 and "text/html" in r.headers.get("content-type", ""):
            if cache is not None:
                cache.set_fetch(url, r.text)
            return r.text
        log.info("non-HTML or bad status (%s) for %s", r.status_code, url)
    except Exception as e:
        log.warning("fetch failed for %s: %s", url, e)
    return None


def scrape_exhibitor_list(url: str, event_name: str,
                           item_selector: str,
                           name_selector: Optional[str] = None,
                           link_selector: Optional[str] = None,
                           booth_selector: Optional[str] = None,
                           cache: Optional[Cache] = None,
                           use_playwright: bool = False,
                           wait_selector: Optional[str] = None) -> list[Exhibitor]:
    """Generic exhibitor-directory scraper, driven by CSS selectors."""
    if use_playwright:
        from src.playwright_loader import load_rendered_html
        html = load_rendered_html(url, wait_selector=wait_selector)
    else:
        html = fetch(url, cache=cache)

    if not html:
        log.error("could not load exhibitor page: %s", url)
        return []

    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select(item_selector)
    log.info("found %d exhibitor cards on %s", len(cards), url)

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


def extract_site_text(website: str, cache: Optional[Cache] = None,
                       max_chars: int = 6000) -> tuple[str, str]:
    """Grab homepage + an about page, return (clean_text, linkedin_company_url)."""
    texts, linkedin = [], ""

    html = fetch(website, cache=cache)
    if not html:
        return "", ""

    soup = BeautifulSoup(html, "html.parser")

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "linkedin.com/company" in href:
            linkedin = href.split("?")[0]
            break

    for tag in soup(["script", "style", "nav", "footer", "noscript"]):
        tag.decompose()
    texts.append(soup.get_text(" ", strip=True))

    about_url = None
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        if any(h in a["href"].lower() for h in ABOUT_HINTS):
            about_url = urljoin(website, a["href"])
            break
    if about_url and about_url != website:
        ah = fetch(about_url, cache=cache)
        if ah:
            asoup = BeautifulSoup(ah, "html.parser")
            for tag in asoup(["script", "style", "nav", "footer", "noscript"]):
                tag.decompose()
            texts.append(asoup.get_text(" ", strip=True))

    combined = re.sub(r"\s+", " ", " ".join(texts))
    return combined[:max_chars], linkedin
