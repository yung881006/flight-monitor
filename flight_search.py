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
MAX_ATTEMPTS = 3


@dataclass
class SearchResult:
    ok: bool
    price: int | None = None
    error: str | None = None
    attempts: int = 0


def build_query(route: dict):
    dest = route["airport"]
    return create_query(
        flights=[
            FlightQuery(date=route["depart_date"], from_airport=config.ORIGIN,
                        to_airport=dest, max_stops=config.MAX_STOPS),
            FlightQuery(date=route["return_date"], from_airport=dest,
                        to_airport=config.ORIGIN, max_stops=config.MAX_STOPS),
        ],
        trip="round-trip",
        seat=config.CABIN,
        passengers=Passengers(adults=config.ADULTS),
        language="zh-TW",
        currency=config.CURRENCY,
        max_stops=config.MAX_STOPS,
        checked_bags=config.CHECKED_BAGS_PER_PERSON,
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
    try:
        results = parse(html)
        prices = [int(f.price) for f in (results or [])
                  if isinstance(getattr(f, "price", None), (int, float)) and f.price > 0]
        if prices:
            return prices
    except Exception:
        pass  # 落到下面的寬容解析

    import json

    from selectolax.lexbor import LexborHTMLParser

    script = LexborHTMLParser(html).css_first(r"script.ds\:1")
    if script is None:
        raise ValueError("Google Flights 回傳頁面沒有航班資料（可能被擋或驗證頁）")
    data = script.text().split("data:", 1)[1].rsplit(",", 1)[0]
    if data.endswith("errorHasStatus: true"):
        raise ValueError("Google Flights 回傳錯誤（no flights found）")
    payload = json.loads(data)
    items = payload[3][0] or []
    prices = []
    for item in items:
        try:
            price = item[1][0][1]
        except (IndexError, TypeError, KeyError):
            continue  # 這班沒價格，跳過，不要拖垮整條航線
        if isinstance(price, (int, float)) and price > 0:
            prices.append(int(price))
    return prices


def fetch_cheapest(route: dict) -> SearchResult:
    dest = route["airport"]
    query = build_query(route)
    last_error = "unknown"
    for attempt in range(1, MAX_ATTEMPTS + 1):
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
            print(f"[{dest}] attempt {attempt}/{MAX_ATTEMPTS} failed: {last_error}")
            if attempt < MAX_ATTEMPTS:
                time.sleep(3 * attempt)
    return SearchResult(ok=False, error=last_error, attempts=MAX_ATTEMPTS)
