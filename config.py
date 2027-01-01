"""桃園亞洲熱門機票雷達 V2 設定。

改日期只改這裡。同一目的地要監控多組日期，就複製一筆 ROUTES，
改 depart_date / return_date；程式會用「目的地＋去回日期」當獨立 key，
不同日期不會共用價格基準，改日期也會自動建立新的追蹤紀錄。

注意：HKG / MNL / MFM / OKA 是使用者原本指定的日期。
其餘 9 條是 V2 新增航線，使用者尚未指定日期，先用 2027-02-08 去、
2027-02-12 回作為可修改的預設值（date_is_default=True），不是使用者指定日期。
"""
from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path

ORIGIN = "TPE"
ORIGIN_NAME = "桃園"
ADULTS = 2
CABIN = "economy"
CURRENCY = "TWD"
MAX_STOPS = 0  # 只查直飛
CHECKED_BAGS_PER_PERSON = 1  # 每人需求 1 件託運；實際額度訂票時再確認
DROP_PERCENT = 0.05  # 首次出現，或比上次通知價跌 5% 以上才通知
DASHBOARD_URL = "https://yung881006.github.io/flight-monitor/"

# 滾動日期：ROUTES 裡的 depart_date/return_date 是「範本週」
# （2027-02-08 那週，各航線相對偏移與天數照範本保留）。
# 當範本出發日距今天不到 ROLLING_LEAD_DAYS 天，就整組往後推
# 7 的倍數天（星期幾不變），讓監控永遠看約 5–6 週後的同一組
# 星期組合，不會查到過去的日期。推週後是新 key，monitor 會把
# 上一組的通知基準接過來，不會每週重發「首次查到價格」。
ROLLING_LEAD_DAYS = 35
STALE_ALERT_HOURS = 24  # 任一航線超過這麼久沒查成功就發健康警報
SETTINGS_FILE = Path(__file__).resolve().parent / "settings.json"


def load_settings() -> dict:
    """使用者自選時間（settings.json）：lead_days 滾動週數、
    fixed_depart_date 固定出發週。檔案壞掉就用預設，不停擺。"""
    settings = {"lead_days": ROLLING_LEAD_DAYS, "fixed_depart_date": None,
                "nights": None, "adults": ADULTS,
                "checked_bags_per_person": CHECKED_BAGS_PER_PERSON}
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if isinstance(raw.get("lead_days"), (int, float)) and raw["lead_days"] >= 0:
            settings["lead_days"] = int(raw["lead_days"])
        nights = raw.get("nights")
        if isinstance(nights, (int, float)) and 1 <= nights <= 30:
            settings["nights"] = int(nights)
        adults = raw.get("adults")
        if isinstance(adults, (int, float)) and 1 <= adults <= 9:
            settings["adults"] = int(adults)
        bags = raw.get("checked_bags_per_person")
        if isinstance(bags, (int, float)) and 0 <= bags <= 2:
            settings["checked_bags_per_person"] = int(bags)
        fixed = raw.get("fixed_depart_date")
        if fixed:
            date.fromisoformat(str(fixed))  # 驗證格式，壞的就忽略
            settings["fixed_depart_date"] = str(fixed)
    except Exception:
        pass
    return settings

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


def _apply_nights(route: dict, settings: dict) -> dict:
    """自選來回天數：nights 有值就全部航線統一幾晚（回程=去程+晚數）；
    沒值保留各航線範本天數。"""
    nights = settings.get("nights")
    if nights:
        depart = date.fromisoformat(route["depart_date"])
        route = {**route, "nights": int(nights),
                 "return_date": (depart + timedelta(days=int(nights))).isoformat()}
    else:
        route = {**route, "nights": (date.fromisoformat(route["return_date"])
                                     - date.fromisoformat(route["depart_date"])).days}
    return route


def effective_route(route: dict, today: date | None = None,
                    settings: dict | None = None) -> dict:
    """把範本日期滾動到「距今至少 ROLLING_LEAD_DAYS 天」的那一週。

    只往後推 7 的倍數天，所以每條航線的星期組合、天數、
    相對偏移（澳門晚一天、沖繩晚兩天等）全部保留。
    還沒到滾動時機就原樣回傳（2027-01-01 時範本週 02-08
    距今 38 天，不推；01-05 起推到 02-15 那週）。
    """
    today = today or date.today()
    settings = settings if settings is not None else load_settings()
    route = {**route,
             "adults": settings.get("adults", ADULTS),
             "checked_bags_per_person": settings.get(
                 "checked_bags_per_person", CHECKED_BAGS_PER_PERSON)}
    depart = date.fromisoformat(route["depart_date"])
    ret = date.fromisoformat(route["return_date"])
    fixed = settings.get("fixed_depart_date")
    if fixed:
        fixed_date = date.fromisoformat(fixed)
        if fixed_date >= today:
            # 固定週：範本最早出發日（2027-02-08）對齊使用者選的日期，
            # 各航線相對偏移與天數保留。
            anchor = min(date.fromisoformat(r["depart_date"]) for r in ROUTES)
            shift = fixed_date - anchor
            return _apply_nights({**route,
                    "depart_date": (depart + shift).isoformat(),
                    "return_date": (ret + shift).isoformat(),
                    "fixed": True}, settings)
        # 固定日期已過，自動回到滾動，不查過去的日期。
    earliest = today + timedelta(
        days=settings.get("lead_days", ROLLING_LEAD_DAYS))
    if depart >= earliest:
        return _apply_nights(dict(route), settings)
    weeks = math.ceil((earliest - depart).days / 7)
    shift = timedelta(days=7 * weeks)
    return _apply_nights({**route,
            "depart_date": (depart + shift).isoformat(),
            "return_date": (ret + shift).isoformat(),
            "rolled_weeks": weeks}, settings)


def effective_routes(today: date | None = None,
                     settings: dict | None = None) -> list[dict]:
    settings = settings if settings is not None else load_settings()
    return [effective_route(r, today, settings) for r in ROUTES]


def route_key(route: dict) -> str:
    """每組航線＋日期的獨立 key；NRT/HND、不同日期都不會混在一起。"""
    adults = route.get("adults", ADULTS)
    bags = route.get("checked_bags_per_person", CHECKED_BAGS_PER_PERSON)
    return (f"{ORIGIN}-{route['airport']}-{route['depart_date']}"
            f"_{route['return_date']}-a{adults}b{bags}")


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
        "adults": route.get("adults", ADULTS),
        "nights": route.get("nights"),
        "cabin": CABIN,
        "currency": CURRENCY,
        "direct_only": True,
        "checked_bags_per_person": route.get(
            "checked_bags_per_person", CHECKED_BAGS_PER_PERSON),
    }
