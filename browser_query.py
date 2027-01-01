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


def google_flights_cheapest(url: str, timeout_ms: int = 60000) -> int | None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled",
                      "--no-sandbox"])
            ctx = browser.new_context(
                locale="zh-TW", timezone_id="Asia/Taipei",
                user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/131.0.0.0 Safari/537.36"),
                viewport={"width": 1366, "height": 900})
            page = ctx.new_page()
            page.add_init_script(
                "Object.defineProperty(navigator,'webdriver',"
                "{get:()=>undefined})")
            page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
            for wait in (6000, 6000, 8000):
                page.wait_for_timeout(wait)
                text = page.inner_text("body")
                prices = _prices_from_text(text)
                if prices:
                    browser.close()
                    return min(prices)
            print(f"playwright no price; title={page.title()!r} "
                  f"text[:300]={text[:300]!r}")
            browser.close()
        return None
    except Exception as exc:
        print(f"playwright google failed: {type(exc).__name__}: {exc}"[:200])
        return None
