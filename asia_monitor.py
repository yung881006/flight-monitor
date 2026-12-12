"""桃園直飛亞洲機票監控（GitHub 版，只查機票）。

每小時查香港、馬尼拉、澳門、沖繩，2 人直飛含 1 件託運。
跌 5% 以上（或第一次）才發 Discord 美觀卡片（Embed），並把價格寫進
asia_history.json，給 GitHub Pages 網站畫走勢圖。飯店/套裝不在此程式內。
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
HISTORY_FILE = BASE_DIR / "asia_history.json"
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
# GitHub Pages 網址，開好 Pages 後把這行改成你的網址，例如
# https://yung881006.github.io/flight-monitor/
DASHBOARD_URL = os.getenv("DASHBOARD_URL", "").strip()
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0 Safari/537.36",
    "Accept-Language": "zh-TW,zh;q=0.9",
}
ROUTES = {
    "HKG": ("2027-02-08", "2027-02-12", "香港"),
    "MNL": ("2027-02-09", "2027-02-12", "馬尼拉"),
    "MFM": ("2027-02-09", "2027-02-13", "澳門"),
    "OKA": ("2027-02-10", "2027-02-14", "沖繩"),
}
DROP_PERCENT = 0.05  # 跌 5% 以上才通知


def fetch_cheapest(dest, dep, ret):
    query = create_query(
        flights=[
            FlightQuery(date=dep, from_airport="TPE", to_airport=dest, max_stops=0),
            FlightQuery(date=ret, from_airport=dest, to_airport="TPE", max_stops=0),
        ],
        trip="round-trip", seat="economy",
        passengers=Passengers(adults=2),
        language="zh-TW", currency="TWD",
        max_stops=0, checked_bags=1,
    )
    for attempt in range(1, 4):
        try:
            resp = requests.get(
                "https://www.google.com/travel/flights",
                params=query.params(), headers=HEADERS, timeout=15,
            )
            resp.raise_for_status()
            results = parse(resp.text)
            if not results:
                raise ValueError("Google returned 0 flights")
            return min(results, key=lambda f: f.price)
        except Exception as e:
            print(f"{dest} attempt {attempt} failed: {e}")
            time.sleep(3 * attempt)
    return None


def send_discord_embed(rows):
    """rows: list of dict(name, dest, dep, ret, price, prev)"""
    if not DISCORD_WEBHOOK_URL:
        print("Discord webhook not set, rows:", rows)
        return
    fields = []
    for r in sorted(rows, key=lambda x: x["price"]):
        change = ""
        if r.get("prev"):
            diff = r["price"] - r["prev"]
            change = f"（{'跌' if diff < 0 else '漲'} NT${abs(diff):,}）" if diff else "（不變）"
        fields.append({
            "name": f"{r['name']} {r['dest']}",
            "value": f"**NT${r['price']:,}** {change}\n{r['dep']} 去 / {r['ret']} 回\n2 人直飛含託運",
            "inline": True,
        })
    embed = {
        "title": "✈️ 桃園直飛亞洲機票雷達",
        "description": "春節檔期 2027-02-08～02-14，只查機票、未含飯店。訂票前請去航空公司或訂票網站確認，廉航行李規則也要再確認。",
        "color": 0x2ECC71,
        "fields": fields,
        "footer": {"text": "Google Flights 顯示價 · 每小時查一次 · 跌 5% 以上才通知"},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if DASHBOARD_URL:
        embed["url"] = DASHBOARD_URL
        embed["description"] += f"\n📊 走勢圖：{DASHBOARD_URL}"
    resp = requests.post(
        DISCORD_WEBHOOK_URL,
        json={"username": "機票雷達", "embeds": [embed]},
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
    history = []
    if HISTORY_FILE.exists():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            history = []
    now = datetime.now(timezone.utc).isoformat()
    rows, alerts = [], []
    for dest, (dep, ret, name) in ROUTES.items():
        flight = fetch_cheapest(dest, dep, ret)
        time.sleep(1)
        if flight is None:
            continue
        price = flight.price
        prev_notified = state.get(dest, {}).get("last_notified_price")
        print(f"{name} {dest} NT${price:,}")
        row = {"name": name, "dest": dest, "dep": dep, "ret": ret,
               "price": price, "prev": prev_notified}
        rows.append(row)
        history.append({"at": now, "dest": dest, "name": name, "price": price})
        is_alert = prev_notified is None or price <= prev_notified * (1 - DROP_PERCENT)
        state[dest] = {
            "last_price": price,
            "last_notified_price": price if is_alert else prev_notified,
            "last_checked_at": now,
        }
        if is_alert:
            alerts.append(row)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    HISTORY_FILE.write_text(json.dumps(history[-2000:], ensure_ascii=False, indent=2), encoding="utf-8")
    if alerts:
        send_discord_embed(rows)
    else:
        print("No drop >= 5%, no notification.")


if __name__ == "__main__":
    main()
