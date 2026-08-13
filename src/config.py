"""Config loading: config.yaml provides defaults, CLI args override them."""

import argparse
import os
from dataclasses import dataclass
from typing import Optional

import yaml


@dataclass
class Config:
    url: str
    event_name: str
    icp: str
    item_selector: str
    name_selector: Optional[str]
    link_selector: Optional[str]
    booth_selector: Optional[str]
    use_playwright: bool
    wait_selector: Optional[str]
    out: str
    limit: Optional[int]
    cache_path: str
    log_path: str
    resume: bool


def _load_yaml(path: str) -> dict:
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def build_config(argv=None) -> Config:
    parser = argparse.ArgumentParser(
        description="Turn a trade-show exhibitor directory into a scored B2B lead sheet."
    )
    parser.add_argument("--config", default="config.yaml",
                         help="path to config.yaml (default: ./config.yaml)")
    parser.add_argument("--url", help="exhibitor directory URL")
    parser.add_argument("--event-name", help="event name, used as source_event")
    parser.add_argument("--icp", help="ideal customer profile description")
    parser.add_argument("--out", help="output basename (no extension)")
    parser.add_argument("--limit", type=int, help="cap the number of exhibitors processed")
    parser.add_argument("--resume", action="store_true",
                         help="skip companies already completed in a previous run")
    parser.add_argument("--use-playwright", action="store_true",
                         help="render the exhibitor page with headless Chromium first")
    args = parser.parse_args(argv)

    cfg = _load_yaml(args.config)
    event = cfg.get("event", {}) or {}
    selectors = cfg.get("selectors", {}) or {}
    render = cfg.get("render", {}) or {}
    output = cfg.get("output", {}) or {}
    cache = cfg.get("cache", {}) or {}
    logging_cfg = cfg.get("logging", {}) or {}

    url = args.url or event.get("url")
    event_name = args.event_name or event.get("name")
    icp = args.icp or cfg.get("icp")
    out = args.out or output.get("out", "data/output/exhibitor_intel")
    limit = args.limit if args.limit is not None else output.get("limit")
    use_playwright = args.use_playwright or bool(render.get("use_playwright", False))

    if not url or not event_name or not icp:
        parser.error(
            "--url/--event-name/--icp are required, either as CLI flags or "
            "in config.yaml (see config.example.yaml)"
        )

    return Config(
        url=url,
        event_name=event_name,
        icp=icp,
        item_selector=selectors.get("item", "div.exhibitor-card"),
        name_selector=selectors.get("name"),
        link_selector=selectors.get("link"),
        booth_selector=selectors.get("booth"),
        use_playwright=use_playwright,
        wait_selector=render.get("wait_selector"),
        out=out,
        limit=limit,
        cache_path=cache.get("path", "data/cache.db"),
        log_path=logging_cfg.get("path", "logs/run.log"),
        resume=args.resume,
    )
