"""LINE 自訂查價：由 Cloudflare Worker 觸發 GitHub Actions 執行。
查 Google Flights 純機票，結果推播回 LINE（群組或個人）。
機加酒（Trip.com）查詢待從 flight-agent 搬移，目前附搜尋連結。
環境變數：ORIGIN/DESTINATION/DEPART_DATE/RETURN_DATE/ADULTS/BAGS/PACKAGE/
LINE_TARGET_ID，及 secrets LINE_CHANNEL_ACCESS_TOKEN。
"""
import os
import sys

import requests

import browser_query
import flight_search


def line_push(target_id: str, text: str) -> bool:
    token = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    if not token or not target_id:
        print("LINE push skipped: missing token/target")
        return False
    resp = requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"},
        json={"to": target_id,
              "messages": [{"type": "text", "text": text[:4900]}]},
        timeout=30)
    print(f"LINE push HTTP {resp.status_code}")
    return resp.status_code == 200


def main() -> int:
    dest = os.environ["DESTINATION"].strip().upper()
    route = {
        "airport": dest,
        "depart_date": os.environ["DEPART_DATE"],
        "return_date": os.environ["RETURN_DATE"],
        "adults": int(os.getenv("ADULTS", "2")),
        "checked_bags_per_person": int(os.getenv("BAGS", "1")),
    }
    target = os.getenv("LINE_TARGET_ID", "")
    result = flight_search.fetch_cheapest(route)
    url = flight_search.search_url(route)
    if not result.ok:
        price = browser_query.google_flights_cheapest(url)
        if price:
            result.ok, result.price = True, price
    head = (f"✈️ 桃園→{dest} {route['depart_date']} 去 {route['return_date']} 回\n"
            f"{route['adults']} 人・"
            f"{'每人託運 ' + str(route['checked_bags_per_person']) + ' 件' if route['checked_bags_per_person'] else '不含託運'}")
    if result.ok:
        text = f"{head}\n純機票來回總價 NT${result.price:,}\n{url}"
    else:
        text = f"{head}\n這次查不到價格（可能被擋或無航班），點連結自己看：\n{url}"
    if os.getenv("PACKAGE") == "1":
        text += ("\n🏨 機加酒即時查價施工中，先用 Trip.com 搜尋："
                 f"https://tw.trip.com/packages/")
    line_push(target, text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
