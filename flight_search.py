"""Google Flights 查價（沿用原本已在跑的 fast-flights 3.1.0 用法）。

查不到有效價格就回傳失敗原因，絕不產生假價格、不拿舊價冒充新價。
checked_bags 是搜尋時的行李需求條件（希望價格含託運費估算），
不代表最終訂票一定含託運，實際票價與行李額度仍須到訂票網站確認。
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import requests
from fast_flights import FlightQuery, Passengers, create_query
from fast_flights.parser import parse

import config

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/145.0 Safari/537.36",
    "Accept-Language": "zh-TW,zh;q=0.9",
}
TIMEOUT_SECONDS = 20
MAX_ATTEMPTS = 2  # 重試越多次越容易被 Google 擋，2 次夠了


@dataclass
class SearchResult:
    ok: bool
    price: int | None = None
    error: str | None = None
    attempts: int = 0


def build_query(route: dict, checked_bags: int | None = None):
    dest = route["airport"]
    origin = route.get("origin", config.ORIGIN)
    legs = [FlightQuery(date=route["depart_date"], from_airport=origin,
                        to_airport=dest, max_stops=config.MAX_STOPS)]
    if not route.get("oneway"):
        legs.append(FlightQuery(date=route["return_date"], from_airport=dest,
                                to_airport=origin, max_stops=config.MAX_STOPS))
    return create_query(
        flights=legs,
        trip="one-way" if route.get("oneway") else "round-trip",
        seat=config.CABIN,
        passengers=Passengers(adults=route.get("adults", config.ADULTS),
                              children=route.get("children", 0)),
        language="zh-TW",
        currency=config.CURRENCY,
        max_stops=config.MAX_STOPS,
        checked_bags=(route.get("checked_bags_per_person",
                                config.CHECKED_BAGS_PER_PERSON)
                      if checked_bags is None else checked_bags),
    )


def search_url(route: dict) -> str:
    """跟查價完全相同條件的 Google Flights 網址，給儀表板與 Discord 連結用。"""
    from urllib.parse import urlencode
    return "https://www.google.com/travel/flights?" + urlencode(build_query(route).params())


def extract_prices(html: str) -> list[int]:
    """從 Google Flights 頁面取出所有有效價格。

    fast-flights 的 parse() 遇到「有航班但沒價格」的項目（實測：釜山
    易斯達航空）會整條 IndexError，連其他有價格的航班一起丟掉。
    這裡先用 parse()，失敗就自己讀同一份 payload，跳過沒價格的項目，
    只收正整數價格；兩條路都拿不到就丟出例外讓上層重試，不編價格。
    """
    import json

    from selectolax.lexbor import LexborHTMLParser

    script = LexborHTMLParser(html).css_first(r"script.ds\:1")
    if script is None or "data:" not in script.text():
        raise ValueError("Google Flights 回傳頁面沒有航班資料（可能被擋或驗證頁）")
    data = script.text().split("data:", 1)[1].rsplit(",", 1)[0]
    if data.endswith("errorHasStatus: true"):
        raise ValueError("Google Flights 回傳錯誤（no flights found）")
    payload = json.loads(data)
    # payload[2] 是「熱門/最佳航班」（含最便宜那班），payload[3] 是
    # 「其他航班」。fast-flights 的 parse() 只讀 [3]，會漏掉最便宜價
    # （實測 NGO：[2] 有樂桃 31,780，parse() 只拿到 [3] 的 45,796 起），
    # 所以自己讀兩區，跳過沒價格的項目（實測釜山易斯達航空）。
    prices = []
    for section in (2, 3):
        try:
            items = payload[section][0] or []
        except (IndexError, TypeError, KeyError):
            continue
        for item in items:
            try:
                price = item[1][0][1]
            except (IndexError, TypeError, KeyError):
                continue  # 這班沒價格，跳過，不要拖垮整條航線
            # 合理範圍：2 人來回亞洲線，太低/太高多半是解析到別的數字
            if isinstance(price, (int, float)) and 2000 <= price <= 400000:
                prices.append(int(price))
    if prices:
        return prices
    if len(payload) < 4 or not (payload[2] or payload[3]):
        # 2026-12 起 Google 常只回空殼 ds:1，航班改非同步載入；
        # 明講是被擋/改版，不要丟 IndexError 讓人猜。
        raise ValueError("Google Flights 只回空殼資料（被擋或改版，稍後再試）")
    # 兩區都沒價格才退回 fast-flights parse() 當最後手段
    results = parse(html)
    return [int(f.price) for f in (results or [])
            if isinstance(getattr(f, "price", None), (int, float)) and f.price > 0]


def fetch_cheapest(route: dict, checked_bags: int | None = None,
                   max_attempts: int | None = None) -> SearchResult:
    dest = route["airport"]
    query = build_query(route, checked_bags=checked_bags)
    attempts_limit = max_attempts or MAX_ATTEMPTS
    last_error = "unknown"
    for attempt in range(1, attempts_limit + 1):
        try:
            resp = requests.get(
                "https://www.google.com/travel/flights",
                params=query.params(), headers=HEADERS, timeout=TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
            prices = extract_prices(resp.text)
            if not prices:
                raise ValueError("Google Flights 回傳 0 筆有效價格")
            return SearchResult(ok=True, price=min(prices), attempts=attempt)
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"[:200]
            print(f"[{dest}] attempt {attempt}/{attempts_limit} failed: {last_error}")
            if attempt < attempts_limit:
                time.sleep(3 * attempt)
    return SearchResult(ok=False, error=last_error, attempts=attempts_limit)
