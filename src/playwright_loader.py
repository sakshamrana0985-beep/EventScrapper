"""
Fallback loader for exhibitor lists rendered by JavaScript.

Many event platforms (Swapcard, Map Your Show, Expo Logic) load the exhibitor
directory via API calls after page load, so requests+BeautifulSoup returns an
empty list. Use this instead.

    pip install playwright && playwright install chromium
"""

import time
from playwright.sync_api import sync_playwright

USER_AGENT = "ExhibitorIntel/1.0 (B2B market research)"


def load_rendered_html(url: str, wait_selector: str | None = None,
                       scroll_passes: int = 10, headless: bool = True) -> str:
    """Load a JS-heavy page, auto-scroll to trigger lazy loading, return HTML."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page(user_agent=USER_AGENT)
        page.goto(url, wait_until="networkidle", timeout=60000)

        if wait_selector:
            try:
                page.wait_for_selector(wait_selector, timeout=15000)
            except Exception:
                print(f"[warn] selector {wait_selector} never appeared")

        # scroll to bottom repeatedly for infinite-scroll directories
        last_height = 0
        for _ in range(scroll_passes):
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(1.5)
            height = page.evaluate("document.body.scrollHeight")
            if height == last_height:
                break
            last_height = height

        html = page.content()
        browser.close()
        return html


def click_through_pagination(url: str, next_button_selector: str,
                             max_pages: int = 20) -> list[str]:
    """For directories with a 'Next' button. Returns HTML of every page."""
    pages = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=USER_AGENT)
        page.goto(url, wait_until="networkidle", timeout=60000)

        for i in range(max_pages):
            pages.append(page.content())
            btn = page.query_selector(next_button_selector)
            if not btn or not btn.is_enabled():
                break
            btn.click()
            page.wait_for_load_state("networkidle")
            time.sleep(1.5)
            print(f"  page {i + 2} loaded")

        browser.close()
    return pages


if __name__ == "__main__":
    html = load_rendered_html(
        "https://example-event.com/exhibitors",
        wait_selector="div.exhibitor-card",
    )
    print(f"Got {len(html)} chars of rendered HTML")
