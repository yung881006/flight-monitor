"""桃園亞洲熱門機票雷達 V2 設定。

改日期只改這裡。同一目的地要監控多組日期，就複製一筆 ROUTES，
改 depart_date / return_date；程式會用「目的地＋去回日期」當獨立 key，
不同日期不會共用價格基準，改日期也會自動建立新的追蹤紀錄。

注意：HKG / MNL / MFM / OKA 是使用者原本指定的日期。
其餘 9 條是 V2 新增航線，使用者尚未指定日期，先用 2027-02-08 去、
2027-02-12 回作為可修改的預設值（date_is_default=True），不是使用者指定日期。
"""
from __future__ import annotations

ORIGIN = "TPE"
ORIGIN_NAME = "桃園"
ADULTS = 2
CABIN = "economy"
CURRENCY = "TWD"
MAX_STOPS = 0  # 只查直飛
CHECKED_BAGS_PER_PERSON = 1  # 每人需求 1 件託運；實際額度訂票時再確認
DROP_PERCENT = 0.05  # 首次出現，或比上次通知價跌 5% 以上才通知
DASHBOARD_URL = "https://yung881006.github.io/flight-monitor/"

# category 供儀表板篩選：hk_mo_ph / japan / korea / southeast_asia
ROUTES = [
    # 香港、澳門、菲律賓（原有日期，保留）
    {"country": "香港", "city": "香港", "airport": "HKG", "category": "hk_mo_ph",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": False},
    {"country": "澳門", "city": "澳門", "airport": "MFM", "category": "hk_mo_ph",
     "depart_date": "2027-02-09", "return_date": "2027-02-13", "date_is_default": False},
    {"country": "菲律賓", "city": "馬尼拉", "airport": "MNL", "category": "hk_mo_ph",
     "depart_date": "2027-02-09", "return_date": "2027-02-12", "date_is_default": False},
    # 日本（OKA 為原有日期；其餘為預設日期，可改）
    {"country": "日本", "city": "東京成田", "airport": "NRT", "category": "japan",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    {"country": "日本", "city": "東京羽田", "airport": "HND", "category": "japan",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    {"country": "日本", "city": "大阪關西", "airport": "KIX", "category": "japan",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    {"country": "日本", "city": "福岡", "airport": "FUK", "category": "japan",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    {"country": "日本", "city": "札幌新千歲", "airport": "CTS", "category": "japan",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    {"country": "日本", "city": "名古屋", "airport": "NGO", "category": "japan",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    {"country": "日本", "city": "沖繩", "airport": "OKA", "category": "japan",
     "depart_date": "2027-02-10", "return_date": "2027-02-14", "date_is_default": False},
    # 韓國（預設日期，可改）
    {"country": "韓國", "city": "首爾仁川", "airport": "ICN", "category": "korea",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    {"country": "韓國", "city": "釜山", "airport": "PUS", "category": "korea",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    # 東南亞（預設日期，可改）
    {"country": "新加坡", "city": "新加坡", "airport": "SIN", "category": "southeast_asia",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
    {"country": "馬來西亞", "city": "吉隆坡", "airport": "KUL", "category": "southeast_asia",
     "depart_date": "2027-02-08", "return_date": "2027-02-12", "date_is_default": True},
]


def route_key(route: dict) -> str:
    """每組航線＋日期的獨立 key；NRT/HND、不同日期都不會混在一起。"""
    return f"{ORIGIN}-{route['airport']}-{route['depart_date']}_{route['return_date']}"


def public_route(route: dict) -> dict:
    """給儀表板 JSON 用的航線資訊（不含任何秘密）。"""
    return {
        "key": route_key(route),
        "origin": ORIGIN,
        "origin_name": ORIGIN_NAME,
        "country": route["country"],
        "city": route["city"],
        "airport": route["airport"],
        "category": route["category"],
        "depart_date": route["depart_date"],
        "return_date": route["return_date"],
        "date_is_default": bool(route.get("date_is_default")),
        "adults": ADULTS,
        "cabin": CABIN,
        "currency": CURRENCY,
        "direct_only": True,
        "checked_bags_per_person": CHECKED_BAGS_PER_PERSON,
    }
