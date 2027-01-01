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
        "origin": os.getenv("ORIGIN", "TPE").strip().upper(),
        "oneway": os.getenv("ONEWAY") == "1",
        "children": int(os.getenv("CHILDREN", "0")),
        "airport": dest,
        "depart_date": os.environ["DEPART_DATE"],
        "return_date": os.environ["RETURN_DATE"],
        "adults": int(os.getenv("ADULTS", "2")),
        "checked_bags_per_person": int(os.getenv("BAGS", "1")),
    }
    target = os.getenv("LINE_TARGET_ID", "")
    result = flight_search.fetch_cheapest(route)
    url = flight_search.search_url(route)
    source = "Google Flights"
    if not result.ok:
        price = browser_query.google_flights_cheapest(url)
        if price:
            result.ok, result.price = True, price
    if not result.ok:
        price, trip_url = browser_query.trip_flights_cheapest(
            route["origin"], dest, route["depart_date"],
            None if route["oneway"] else route["return_date"],
            route["adults"], route["children"], route.get("checked_bags_per_person", 0))
        if price:
            result.ok, result.price, url, source = True, price, trip_url, "Trip.com"
    head = (f"✈️ {route['origin']}→{dest} {route['depart_date']} 去" + ("" if route["oneway"] else f" {route['return_date']} 回") + "\n"
            f"{route['adults']} 人・"
            f"{'每人託運 ' + str(route['checked_bags_per_person']) + ' 件' if route['checked_bags_per_person'] else '不含託運'}")
    if result.ok:
        label = "純機票總價" if source == "Google Flights" else "純機票總價約"
        text = f"{head}\n{label} NT${result.price:,}（{source}）\n注意：同一航班有票價分級（不含託運／含託運／彈性退改），點連結選航班後選票價方案確認。\n{url}"
    else:
        text = f"{head}\n這次查不到價格（可能被擋或無航班），點連結自己看：\n{url}"
    if os.getenv("PACKAGE") == "1" and not route["oneway"]:
        pkg_price, pkg_url = browser_query.trip_package_cheapest(
            route["origin"], dest, route["depart_date"],
            route["return_date"], route["adults"], route["children"])
        if pkg_price:
            text += (f"\n🏨 機+酒每人約 NT${pkg_price:,}（Trip.com，"
                     f"{route['adults']} 人 1 房，飯店自選）\n{pkg_url}")
        else:
            text += f"\n🏨 機+酒這次查不到價，點連結看：\n{pkg_url}"
    line_push(target, text)
    # 寫回 Worker 快取，下次同條件秒回
    cache_token = os.getenv("CACHE_TOKEN", "").strip()
    if result.ok and cache_token:
        key = (f"cache:{route['origin']}-{dest}-{route['depart_date']}-"
               f"{route['return_date']}-{route['adults']}-{route['children']}-"
               f"{route['checked_bags_per_person']}-"
               f"{'pkg' if os.getenv('PACKAGE') == '1' else 'flt'}")
        try:
            requests.post(
                "https://flight-line-worker.yung881006.workers.dev/cache",
                headers={"x-cache-token": cache_token},
                json={"key": key, "text": text}, timeout=15)
        except Exception as exc:
            print(f"cache write failed: {exc}"[:150])
    return 0


if __name__ == "__main__":
    sys.exit(main())
