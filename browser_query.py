"""用真瀏覽器（Playwright）查價，突破 Google 對雲端 IP 的空殼擋。
查不到就回 None，絕不編價格。"""
import re


def _prices_from_text(text: str) -> list[int]:
    out = []
    for m in re.finditer(r"(?:NT\$|TWD|\$)\s?([\d,]{4,7})", text):
        v = int(m.group(1).replace(",", ""))
        if 2000 <= v <= 400000:
            out.append(v)
    return out


def google_flights_cheapest(url: str, timeout_ms: int = 45000) -> int | None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(locale="zh-TW")
            page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
            page.wait_for_timeout(8000)
            text = page.inner_text("body")
            browser.close()
        prices = _prices_from_text(text)
        return min(prices) if prices else None
    except Exception as exc:
        print(f"playwright google failed: {type(exc).__name__}: {exc}"[:200])
        return None
