"""
Exhibitor Intel — turn any trade show exhibitor list into a scored B2B lead sheet.

Pipeline:
  1. Scrape exhibitor list from an event website
  2. Visit each exhibitor's own website
  3. Use a free LLM to classify industry, offering, size signals, ICP fit
  4. Export a sorted Excel/CSV lead sheet

Cost: zero. Uses Groq free tier with Gemini fallback. Run with --help for
CLI options, or see config.example.yaml for the full config file.
"""

import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from src.cache import Cache
from src.config import Config, build_config
from src.enrich import Exhibitor, extract_site_text, scrape_exhibitor_list
from src.export import export
from src.llm import classify
from src.scoring import parse_icp_score

log = logging.getLogger("exhibitor_intel")


def setup_logging(log_path: str) -> None:
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    log.setLevel(logging.INFO)
    log.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    file_handler = logging.FileHandler(log_path)
    file_handler.setFormatter(fmt)
    log.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(console_handler)


def enrich_one(ex: Exhibitor, icp: str, cache: Cache) -> None:
    """Enrich a single exhibitor in place. Never raises — failures are logged."""
    if not ex.website:
        ex.notes = "no website found in exhibitor listing"
        log.info("skip %s: no website", ex.name)
        return

    text, linkedin = extract_site_text(ex.website, cache=cache)
    ex.linkedin_company_url = linkedin
    if not text:
        ex.notes = "website unreachable or blocked"
        log.info("skip %s: website unreachable or blocked", ex.name)
        return

    data = classify(ex.name, ex.website, text, icp, cache=cache)
    if not data:
        ex.notes = "classification failed"
        log.warning("classification failed for %s", ex.name)
        return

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
    ex.icp_fit_score = parse_icp_score(data.get("icp_fit_score", 0))


def enrich_all(exhibitors: list[Exhibitor], icp: str, cache: Cache,
                event_url: str, resume: bool) -> list[Exhibitor]:
    total = len(exhibitors)
    for i, ex in enumerate(exhibitors, 1):
        company_key = ex.website or ex.name
        log.info("[%d/%d] %s", i, total, ex.name)

        if resume:
            state = cache.get_run_state(event_url, company_key)
            if state and state["status"] == "done" and state["result"]:
                for field_name, value in state["result"].items():
                    setattr(ex, field_name, value)
                log.info("resumed %s from previous run", ex.name)
                continue

        try:
            enrich_one(ex, icp, cache)
            cache.set_run_state(event_url, company_key, "done", vars(ex))
        except Exception as e:
            # A single company failing must never kill the run.
            ex.notes = f"unexpected error: {e}"
            log.exception("unexpected error enriching %s", ex.name)
            cache.set_run_state(event_url, company_key, "failed")

    return exhibitors


def run(config: Config) -> None:
    setup_logging(config.log_path)
    log.info("starting run for %r against %s", config.event_name, config.url)

    cache = Cache(config.cache_path)
    try:
        exhibitors = scrape_exhibitor_list(
            url=config.url,
            event_name=config.event_name,
            item_selector=config.item_selector,
            name_selector=config.name_selector,
            link_selector=config.link_selector,
            booth_selector=config.booth_selector,
            cache=cache,
            use_playwright=config.use_playwright,
            wait_selector=config.wait_selector,
        )

        if not exhibitors:
            log.error("no exhibitors found — check your selectors")
            return

        if config.limit:
            exhibitors = exhibitors[: config.limit]
            log.info("limited to first %d exhibitors", config.limit)

        enrich_all(exhibitors, config.icp, cache, config.url, config.resume)
        export(exhibitors, config.out)
    finally:
        cache.close()


def main(argv=None) -> None:
    load_dotenv()
    config = build_config(argv)
    run(config)


if __name__ == "__main__":
    main()
