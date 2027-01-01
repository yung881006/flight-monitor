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
                prices = _trip_card_prices(text)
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


def trip_flights_cheapest(origin, dest, depart, ret, adults, children=0, bags=0):
    """Trip.com 機票搜尋頁備援（Google 被擋時）。回 (最低總價, 連結) 或 (None, 連結)。"""
    triptype = "rt" if ret else "ow"
    url = ("https://tw.trip.com/flights/showfarefirst"
           f"?dcity={origin.lower()}&acity={dest.lower()}&ddate={depart}"
           + (f"&rdate={ret}" if ret else "")
           + f"&triptype={triptype}&class=y&quantity={adults}"
           + f"&childqty={children}&babyqty=0&sort=price&locale=zh-TW&curr=TWD")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None, url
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
            page.goto(url, timeout=60000, wait_until="domcontentloaded")
            prices = []
            if bags:
                page.wait_for_timeout(8000)
                try:
                    page.get_by_text("已含託運行李").first.click(timeout=5000)
                    print("trip baggage filter clicked")
                except Exception as exc:
                    print(f"trip baggage filter failed: {exc}"[:150])
            for wait in (8000, 8000, 10000):
                page.wait_for_timeout(wait)
                text = page.inner_text("body")
                prices = _trip_card_prices(text)
                if prices:
                    break
            if not prices:
                print(f"trip no price; title={page.title()!r} "
                      f"text[:300]={text[:300]!r}")
            browser.close()
        return (min(prices) * max(1, adults) if prices else None), url
    except Exception as exc:
        print(f"playwright trip failed: {type(exc).__name__}: {exc}"[:200])
        return None, url


def _trip_card_prices(text):
    """只取航班卡價格：TWD 金額後緊跟「來回/單程」，排除廣告橫幅的平均可省金額。
    Trip 顯示的是每人價，呼叫端乘人數。"""
    out = []
    for m in re.finditer(r"TWD\s*([\d,]+)\s*\n?\s*(來回|單程)", text):
        v = int(m.group(1).replace(",", ""))
        if 2000 <= v <= 400000:
            out.append(v)
    return out


def trip_package_cheapest(origin, dest, depart, ret, adults, children=0):
    """Trip.com 機+酒結果頁：回 (每人最低價, 連結) 或 (None, 連結)。"""
    url = ("https://tw.trip.com/packages/list"
           f"?adult={adults}&child={children}&infants=0"
           f"&aCityCode={dest}&dCityCode={origin}&tripWay=round-trip"
           f"&classType=ys&dDate={depart}&rDate={ret}"
           f"&iDate={depart}&oDate={ret}&room=1&isOversea=true"
           "&locale=zh-TW&curr=TWD")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None, url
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
            page.goto(url, timeout=60000, wait_until="domcontentloaded")
            prices = []
            for wait in (8000, 8000, 10000):
                page.wait_for_timeout(wait)
                text = page.inner_text("body")
                prices = [int(m.group(1).replace(",", ""))
                          for m in re.finditer(
                              r"機＋酒\s*TWD\s*([\d,]+)", text)]
                prices = [v for v in prices if 3000 <= v <= 400000]
                if prices:
                    break
            if not prices:
                print(f"trip package no price; title={page.title()!r} "
                      f"text[:300]={text[:300]!r}")
            browser.close()
        return (min(prices) if prices else None), url
    except Exception as exc:
        print(f"playwright trip package failed: {type(exc).__name__}: {exc}"[:200])
        return None, url
