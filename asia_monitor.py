"""桃園直飛亞洲機票監控（GitHub 版，只查機票，不查飯店/套裝）。

查香港、馬尼拉、澳門、沖繩，2 位大人、直飛、含 1 件託運的 Google Flights 顯示價。
只有比上次已通知價格便宜 NT$500 以上才發 Discord，避免一直吵。
飯店和機加酒套裝無法用純程式穩定查（網站會擋爬蟲），請用 Muse 降低頻率複查。
"""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from fast_flights import FlightQuery, Passengers, create_query
from fast_flights.parser import parse

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "asia_state.json"
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0 Safari/537.36",
    "Accept-Language": "zh-TW,zh;q=0.9",
}
# 城市: (出發日, 回程日, 中文名)
ROUTES = {
    "HKG": ("2027-02-08", "2027-02-12", "香港"),
    "MNL": ("2027-02-09", "2027-02-12", "馬尼拉"),
    "MFM": ("2027-02-09", "2027-02-13", "澳門"),
    "OKA": ("2027-02-10", "2027-02-14", "沖繩"),
}
DROP_THRESHOLD = 500


def fetch_cheapest(dest, dep, ret):
    query = create_query(
        flights=[
            FlightQuery(date=dep, from_airport="TPE", to_airport=dest, max_stops=0),
            FlightQuery(date=ret, from_airport=dest, to_airport="TPE", max_stops=0),
        ],
        trip="round-trip",
        seat="economy",
        passengers=Passengers(adults=2),
        language="zh-TW",
        currency="TWD",
        max_stops=0,
        checked_bags=1,
    )
    last_error = None
    for attempt in range(1, 4):
        try:
            resp = requests.get(
                "https://www.google.com/travel/flights",
                params=query.params(), headers=HEADERS, timeout=30,
            )
            resp.raise_for_status()
            results = parse(resp.text)
            if not results:
                raise ValueError("Google returned 0 flights")
            return min(results, key=lambda f: f.price)
        except Exception as e:
            last_error = e
            print(f"{dest} attempt {attempt} failed: {e}")
            time.sleep(10 * attempt)
    print(f"{dest} all attempts failed: {last_error}")
    return None


def send_discord(text):
    if not DISCORD_WEBHOOK_URL:
        print("Discord webhook not set, message only:\n" + text)
        return
    resp = requests.post(
        DISCORD_WEBHOOK_URL,
        json={"username": "機票雷達", "content": text[:1900]},
        timeout=30,
    )
    print(f"Discord response: {resp.status_code}")
    resp.raise_for_status()


def main():
    state = {}
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    alerts = []
    for dest, (dep, ret, name) in ROUTES.items():
        flight = fetch_cheapest(dest, dep, ret)
        time.sleep(5)
        if flight is None:
            continue
        price = flight.price
        print(f"{name} {dest} {dep}->{ret} 2人含託運 NT${price:,}")
        prev = state.get(dest, {})
        last_notified = prev.get("last_notified_price")
        state[dest] = {
            "last_price": price,
            "last_notified_price": last_notified,
            "last_checked_at": datetime.now(timezone.utc).isoformat(),
        }
        if last_notified is None or price <= last_notified - DROP_THRESHOLD:
            alerts.append(f"{name} {dest} {dep} 去 / {ret} 回，2 人直飛含託運 NT${price:,}")
            state[dest]["last_notified_price"] = price
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    if alerts:
        send_discord(
            "桃園直飛亞洲機票降價通知（只查機票，未含飯店）\n"
            + "\n".join(alerts)
            + "\n價格是 Google Flights 顯示價，訂票前請去航空公司或訂票網站確認，廉航行李規則也要再確認。"
        )
    else:
        print("No drop >= NT$500, no notification.")


if __name__ == "__main__":
    main()
