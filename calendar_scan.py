"""每日日期掃描：等效 Google Flights 日期網格／價格走勢圖。

Google 的 GetCalendarGraph 請求自 2026-08 起要求瀏覽器即時簽名，
GitHub Actions 抓不回來；改用現有查價逐日期掃描拼出等效資料：
每條航線掃出發日 ±7 天（15 格）、回程維持原天數，2 人經濟艙直飛、
不含託運基本價（checked_bags=0，與 Google 日期網格口徑一致；
每小時雷達的含託運價口徑不同，兩邊不要混比）。

單格失敗標 null 跳過，不中斷、不編價格。每日跑一次即可
（.github/workflows/calendar.yml），輸出 docs/data/calendar.json。
本機只跑一條驗證：CALENDAR_ONLY=NGO python calendar_scan.py
（會與既有 calendar.json 合併，不清掉其他航線）。"""
from __future__ import annotations

import json
import os
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import config
import flight_search

SPAN_DAYS = 7
OUTPUT_FILE = Path(__file__).resolve().parent / "docs" / "data" / "calendar.json"


def scan_dates(route: dict, span: int = SPAN_DAYS) -> list[dict]:
    """出發日 ±span 天、回程維持原天數的日期格（不含價格）。"""
    depart = date.fromisoformat(route["depart_date"])
    ret = date.fromisoformat(route["return_date"])
    nights = (ret - depart).days
    cells = []
    for offset in range(-span, span + 1):
        d = depart + timedelta(days=offset)
        cells.append({
            "depart_date": d.isoformat(),
            "return_date": (d + timedelta(days=nights)).isoformat(),
        })
    return cells


def scan_route(route: dict, fetcher=None, delay: float = 0.8,
               sleep=time.sleep) -> dict:
    """掃一條航線 15 格；fetcher 可注入供離線測試。"""
    if fetcher is None:
        fetcher = lambda r: flight_search.fetch_cheapest(  # noqa: E731
            r, max_attempts=1)
    depart = date.fromisoformat(route["depart_date"])
    ret = date.fromisoformat(route["return_date"])
    cells = []
    for i, cell in enumerate(scan_dates(route)):
        probe = dict(route, depart_date=cell["depart_date"],
                     return_date=cell["return_date"])
        try:
            result = fetcher(probe)
            price = result.price if getattr(result, "ok", False) else None
        except Exception as exc:  # 單格失敗不中斷整條航線
            print(f"[{route['airport']}] {cell['depart_date']} failed: {exc}")
            price = None
        cells.append({**cell, "price": price})
        print(f"[{route['airport']}] {i + 1}/15 {cell['depart_date']} "
              f"-> {cell['return_date']}: {price if price else '查不到'}")
        if delay and i < 14:
            sleep(delay)
    return {
        "key": config.route_key(route),
        "airport": route["airport"],
        "city": route["city"],
        "base_depart": route["depart_date"],
        "base_return": route["return_date"],
        "nights": (ret - depart).days,
        "cells": cells,
    }


def build_calendar(routes: list[dict], fetcher=None, delay: float = 0.8,
                   sleep=time.sleep, now: datetime | None = None) -> dict:
    scanned = []
    for route in routes:
        print(f"=== {route['city']} {route['airport']} "
              f"基準 {route['depart_date']} 去 {route['return_date']} 回 ===")
        scanned.append(scan_route(route, fetcher=fetcher, delay=delay,
                                  sleep=sleep))
    return {
        "generated_at": (now or datetime.now(timezone.utc)).isoformat(),
        "note": "與每小時雷達相同口徑（人數/託運照 settings.json 自選），"
                "週一三五掃描一次。",
        "routes": scanned,
    }


def merge_calendar(existing: dict | None, fresh: dict) -> dict:
    """只跑部分航線時保留舊資料；順序依 config.ROUTES。"""
    by_key = {}
    for route in (existing or {}).get("routes", []):
        by_key[route.get("key")] = route
    for route in fresh["routes"]:
        by_key[route["key"]] = route
    order = [config.route_key(r) for r in config.effective_routes()]
    routes = [by_key[k] for k in order if k in by_key]
    routes += [r for k, r in by_key.items() if k not in order]
    return {**fresh, "routes": routes}


def main() -> int:
    only = os.environ.get("CALENDAR_ONLY", "").strip().upper()
    routes = [r for r in config.effective_routes()
              if not only or r["airport"] == only]
    if not routes:
        print(f"CALENDAR_ONLY={only} 找不到航線，結束。")
        return 1
    delay = float(os.environ.get("CALENDAR_DELAY", "1.5"))
    fresh = build_calendar(routes, delay=delay)
    existing = None
    if OUTPUT_FILE.exists():
        try:
            existing = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            existing = None
    calendar = merge_calendar(existing, fresh)
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUTPUT_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(calendar, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(OUTPUT_FILE)
    priced = sum(1 for r in fresh["routes"] for c in r["cells"]
                 if c["price"] is not None)
    total = sum(len(r["cells"]) for r in fresh["routes"])
    print(f"完成：{len(fresh['routes'])} 條航線，{priced}/{total} 格有價格，"
          f"寫入 {OUTPUT_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
