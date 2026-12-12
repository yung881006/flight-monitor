"""Low-price flight monitor: KHH -> NRT, 2027-03-15 / 2027-03-20."""
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from fast_flights import FlightQuery, Passengers, create_query
from fast_flights.parser import parse

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "state.json"
FROM_AIRPORT = os.getenv("FROM_AIRPORT", "KHH")
TO_AIRPORT = os.getenv("TO_AIRPORT", "NRT")
DEPART_DATE = os.getenv("DEPART_DATE", "2027-03-15")
RETURN_DATE = os.getenv("RETURN_DATE", "2027-03-20")
THRESHOLD_TWD = int(os.getenv("THRESHOLD_TWD", "10000"))
ADULTS = int(os.getenv("ADULTS", "1"))
DRY_RUN = os.getenv("DRY_RUN", "false").lower() == "true"
LINE_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
LINE_USER_ID = os.getenv("LINE_USER_ID", "").strip()
LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0 Safari/537.36",
    "Accept-Language": "zh-TW,zh;q=0.9",
}


def load_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_cheapest():
    query = create_query(
        flights=[
            FlightQuery(date=DEPART_DATE, from_airport=FROM_AIRPORT, to_airport=TO_AIRPORT),
            FlightQuery(date=RETURN_DATE, from_airport=TO_AIRPORT, to_airport=FROM_AIRPORT),
        ],
        trip="round-trip",
        seat="economy",
        passengers=Passengers(adults=ADULTS),
        language="zh-TW",
        currency="TWD",
    )
    last_error = None
    for attempt in range(1, 4):
        try:
            resp = requests.get("https://www.google.com/travel/flights", params=query.params(), headers=HEADERS, timeout=30)
            resp.raise_for_status()
            results = parse(resp.text)
            if not results:
                raise ValueError("Google returned 0 flights")
            cheapest = min(results, key=lambda f: f.price)
            return cheapest, list(results)
        except Exception as e:
            last_error = e
            print(f"Attempt {attempt} failed: {e}")
            time.sleep(10 * attempt)
    raise RuntimeError(f"3 attempts failed: {last_error}")


def format_flight(flight):
    legs = []
    for leg in flight.flights:
        d = leg.departure
        a = leg.arrival
        legs.append(f"{leg.from_airport.code} {d.date[0]}/{d.date[1]}/{d.date[2]} {d.time[0]:02d}:{d.time[1]:02d} -> {leg.to_airport.code} {a.date[0]}/{a.date[1]}/{a.date[2]} {a.time[0]:02d}:{a.time[1]:02d} ({leg.duration} min)")
    airlines = ",".join(flight.airlines)
    return f"[{airlines}] NT${flight.price:,}\n" + "\n".join(legs)


def send_line(text):
    if not LINE_TOKEN or not LINE_USER_ID:
        print("LINE token/user ID not set, skip sending:")
        print(text)
        return
    resp = requests.post(
        LINE_PUSH_URL,
        headers={"Authorization": f"Bearer {LINE_TOKEN}", "Content-Type": "application/json", "X-Line-Retry-Key": str(uuid.uuid4())},
        json={"to": LINE_USER_ID, "messages": [{"type": "text", "text": text}]},
        timeout=30,
    )
    print(f"LINE response: {resp.status_code} {resp.text[:200]}")
    resp.raise_for_status()


def send_discord(text):
    if not DISCORD_WEBHOOK_URL:
        print("Discord webhook not set, skip sending.")
        return
    resp = requests.post(
        DISCORD_WEBHOOK_URL,
        json={"username": "機票雷達", "content": text[:1900]},
        timeout=30,
    )
    print(f"Discord response: {resp.status_code} {resp.text[:200]}")
    resp.raise_for_status()


def send_notification(text):
    sent = False
    if LINE_TOKEN and LINE_USER_ID:
        send_line(text)
        sent = True
    if DISCORD_WEBHOOK_URL:
        send_discord(text)
        sent = True
    if not sent:
        print("No LINE or Discord configured, message only:")
        print(text)


def main():
    print(f"Checking {FROM_AIRPORT} -> {TO_AIRPORT} {DEPART_DATE} / {RETURN_DATE}, threshold NT${THRESHOLD_TWD:,}")
    cheapest, results = fetch_cheapest()
    print(f"Cheapest now: NT${cheapest.price:,}, {len(results)} results")
    print(format_flight(cheapest))
    state = load_state()
    state["last_price"] = cheapest.price
    state["last_checked_at"] = datetime.now(timezone.utc).isoformat()
    save_state(state)
    if cheapest.price >= THRESHOLD_TWD:
        print(f"Not below threshold NT${THRESHOLD_TWD:,}, no notification.")
        return
    last_notified = state.get("last_notified_price")
    if last_notified is not None and cheapest.price >= last_notified:
        print(f"Already notified NT${last_notified:,}, not sending again.")
        return
    text = (
        "Flight price alert\n"
        f"{FROM_AIRPORT} -> {TO_AIRPORT}\n"
        f"Out {DEPART_DATE} / Back {RETURN_DATE} / {ADULTS} adult\n"
        f"Round-trip NT${cheapest.price:,}, below threshold NT${THRESHOLD_TWD:,}\n\n"
        f"{format_flight(cheapest)}\n\n"
        "Price is Google Flights display price only, please confirm on airline / booking site before paying."
    )
    if DRY_RUN:
        print("DRY_RUN=true, message would be:")
        print(text)
        return
    send_notification(text)
    state["last_notified_price"] = cheapest.price
    save_state(state)
    print("Notification sent.")


if __name__ == "__main__":
    main()
