"""桃園亞洲熱門機票雷達 V2 主程式。

每小時由 GitHub Actions 執行：逐條航線查 Google Flights（直飛、2 人、
經濟艙、TWD、每人需求 1 件託運），成功就寫歷史；首次或比上次通知價
跌 5% 以上才發 Discord，Discord 成功後才更新通知基準。
單條失敗不影響其他航線，失敗不通知、不拿舊價冒充新價。
排程每小時四次備援，距上次成功查價未滿 45 分鐘自動跳過（去重）；
手動執行帶 FORCE_CHECK=1 一律查。
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone

import config
import storage
from notifications import send_discord, send_health, should_alert

# 排程每小時排四次備援（GitHub 免費排程常整輪被跳過），
# 距上次成功查價未滿這個分鐘數的輪次直接跳過，避免重複查價灌水。
MIN_INTERVAL_MINUTES = 45
# 整輪全失敗（多半被 Google 擋）時拉長間隔，不要每 15 分鐘重打，
# 越打越被擋；手動 Run workflow（FORCE_CHECK）不受影響。
ALL_FAIL_BACKOFF_MINUTES = 180
HISTORY_KEEP_DAYS = 180  # 歷史只留半年，repo 不無上限長大


def _parse_time(value):
    """容錯解析 ISO 時間；解析失敗回 None（照常查價，不因壞資料停擺）。"""
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def last_success_time(state: dict, history: dict):
    """上次成功查價時間：優先看各航線 last_success_at，退而看歷史紀錄。

    全失敗的輪次不算成功，所以下一輪備援（15 分鐘後）會再試，
    不會被去重擋住。
    """
    times = [t for t in (_parse_time(e.get("last_success_at"))
                         for e in state.get("routes", {}).values()) if t]
    if not times:
        times = [t for t in (_parse_time(r.get("checked_at"))
                             for r in history.get("records", [])) if t]
    return max(times) if times else None


def should_skip(last_success, now: datetime, force: bool) -> bool:
    """去重判斷：強制執行或無歷史就不跳；未滿 45 分鐘才跳。"""
    if force or last_success is None:
        return False
    return now - last_success < timedelta(minutes=MIN_INTERVAL_MINUTES)


def make_record(route: dict, price: int, checked_at: str) -> dict:
    key = config.route_key(route)
    return {
        "id": f"{key}|{checked_at}|{price}",
        "route_key": key,
        "origin": config.ORIGIN,
        "country": route["country"],
        "city": route["city"],
        "airport": route["airport"],
        "depart_date": route["depart_date"],
        "return_date": route["return_date"],
        "price": price,
        "currency": config.CURRENCY,
        "adults": route.get("adults", config.ADULTS),
        "cabin": config.CABIN,
        "direct_only": True,
        "checked_bags_per_person": route.get("checked_bags_per_person", config.CHECKED_BAGS_PER_PERSON),
        "checked_at": checked_at,
        "source": "Google Flights via fast-flights",
    }


def stale_routes(state: dict, routes: list[dict], now: datetime) -> list[dict]:
    """超過 STALE_ALERT_HOURS 沒查成功的航線（從未成功也算）。"""
    stale = []
    for route in routes:
        entry = state.get("routes", {}).get(config.route_key(route), {})
        last = _parse_time(entry.get("last_success_at"))
        hours = ((now - last).total_seconds() / 3600 if last
                 else float("inf"))
        if hours >= config.STALE_ALERT_HOURS:
            stale.append({"airport": route["airport"], "city": route["city"],
                          "last_success_at": entry.get("last_success_at"),
                          "last_error": entry.get("last_error"),
                          "stale_hours": min(hours, 9999)})
    return stale


def maybe_health_alert(state: dict, routes: list[dict], now: datetime,
                       health_notifier) -> None:
    """停更警報：同一批停更航線一天最多一則；名單變了才再發。
    發送成功才記錄，失敗下一輪再試。全部走既有 Webhook，零額度。"""
    stale = stale_routes(state, routes, now)
    summary = state.setdefault("summary", {})
    if not stale:
        summary.pop("health_alert_signature", None)
        return
    signature = ",".join(sorted(s["airport"] for s in stale))
    last_at = _parse_time(summary.get("last_health_alert_at"))
    if (summary.get("health_alert_signature") == signature and last_at
            and now - last_at < timedelta(hours=24)):
        return
    if health_notifier(stale):
        summary["health_alert_signature"] = signature
        summary["last_health_alert_at"] = now.isoformat()


def run(routes=None, fetcher=None, notifier=send_discord,
        health_notifier=send_health, force=None, now=None) -> dict:
    now = now or datetime.now(timezone.utc)
    if routes is None:  # 滾動日期：永遠查約 5–6 週後的那一週
        routes = config.effective_routes(now.date())
    state = storage.load_state()
    history = storage.load_history()
    if force is None:  # 手動觸發時 workflow 會傳 FORCE_CHECK=1
        force = os.environ.get("FORCE_CHECK", "").strip() in ("1", "true", "yes")
    last_success = last_success_time(state, history)
    # 上一輪整輪全失敗：退避 3 小時再試，不要每 15 分鐘重打 Google。
    prev = state.get("summary", {})
    last_attempt = _parse_time(prev.get("last_attempt_at"))
    if (not force and prev.get("last_run_success_count") == 0
            and prev.get("last_run_failure_count") and last_attempt
            and now - last_attempt < timedelta(
                minutes=ALL_FAIL_BACKOFF_MINUTES)):
        maybe_health_alert(state, routes, now, health_notifier)
        storage.save_json_atomic(storage.STATE_FILE, state)
        print("跳過本輪：上一輪整輪查價失敗，退避中（避免被 Google 擋更兇）。")
        return {**prev, "skipped": True, "skip_reason": "全失敗退避"}
    if should_skip(last_success, now, force):
        minutes = (now - last_success).total_seconds() / 60
        print(f"跳過本輪：距上次成功查價僅 {minutes:.0f} 分鐘"
              f"（未滿 {MIN_INTERVAL_MINUTES} 分鐘），避免備援排程重複查價。"
              "手動 Run workflow 可強制執行。")
        return {**state.get("summary", {}), "skipped": True,
                "skip_reason": f"距上次成功查價 {minutes:.0f} 分鐘"}
    if fetcher is None:  # 需要查價時才載入，方便離線測試
        from flight_search import SearchResult, fetch_cheapest, search_url
        def fetcher(route):
            result = fetch_cheapest(route)
            if not result.ok:
                try:
                    import browser_query
                    price = browser_query.google_flights_cheapest(search_url(route))
                    if not price:
                        price, _ = browser_query.trip_flights_cheapest(
                            route.get("origin", "TPE"), route["airport"],
                            route["depart_date"], route["return_date"],
                            route.get("adults", 2), route.get("children", 0), route.get("checked_bags_per_person", 1))
                    if price:
                        return SearchResult(ok=True, price=price)
                except Exception:
                    pass
            return result
    checked_at = now.isoformat()
    alerts, successes, failures = [], 0, []

    for route in routes:
        key = config.route_key(route)
        is_new_key = key not in state["routes"]
        entry = state["routes"].setdefault(key, {
            **config.public_route(route),
            "latest_price": None, "last_notified_price": None,
            "last_notified_at": None, "last_success_at": None,
            "last_attempt_at": None, "last_error": None,
        })
        if is_new_key:
            # 滾動換週（或改日期）的新 key：把同機場上一組的通知基準
            # 接過來，避免每週重發「首次查到價格」洗版；真的跌 5%
            # 以上照樣通知。last_success_at 也接，避免誤報停更。
            prior = [e for k, e in state["routes"].items()
                     if k != key and e.get("airport") == route["airport"]
                     and e.get("last_notified_price")
                     and e.get("adults", config.ADULTS) == route.get("adults", config.ADULTS)
                     and e.get("checked_bags_per_person", config.CHECKED_BAGS_PER_PERSON)
                     == route.get("checked_bags_per_person", config.CHECKED_BAGS_PER_PERSON)]
            if prior:
                latest = max(prior, key=lambda e: e.get("last_notified_at")
                             or "")
                entry["last_notified_price"] = latest["last_notified_price"]
                entry["last_notified_at"] = latest.get("last_notified_at")
                entry["last_success_at"] = latest.get("last_success_at")
                entry["baseline_carried_from"] = latest.get("key")
        entry.update(config.public_route(route))  # 設定改了就同步顯示資訊
        try:
            from flight_search import search_url
            entry["search_url"] = search_url(route)
        except Exception:
            pass  # 拿不到連結不影響查價，儀表板有備援連結
        entry["last_attempt_at"] = checked_at
        try:
            result = fetcher(route)
        except Exception as exc:  # fetcher 本身出錯也不能拖垮其他航線
            result = type("R", (), {"ok": False, "price": None, "error": str(exc)})()
        if not result.ok or not result.price:
            failures.append({"airport": route["airport"], "error": result.error})
            entry["last_error"] = result.error
            print(f"[{route['airport']}] 查價失敗：{result.error}")
            continue

        successes += 1
        price = int(result.price)
        storage.add_record(history, make_record(route, price, checked_at))
        previous_notified = entry.get("last_notified_price")
        entry["latest_price"] = price
        entry["last_success_at"] = checked_at
        entry["last_error"] = None
        entry["drop_percent_vs_notified"] = (
            round((previous_notified - price) / previous_notified * 100, 2)
            if previous_notified else None
        )
        print(f"[{route['airport']}] NT${price:,}"
              + (f"（上次通知 NT${previous_notified:,}）" if previous_notified else "（首次）"))
        if should_alert(price, previous_notified):
            alerts.append({"route": route, "key": key, "price": price,
                           "previous_notified_price": previous_notified,
                           "search_url": entry.get("search_url")})
        time.sleep(2)  # 航線之間稍等，降低被 Google 擋的機會

    # 先發 Discord，成功才更新通知基準；失敗就保留舊基準，下一輪再報。
    notified_ok = notifier(alerts) if alerts else True
    if alerts and notified_ok:
        for a in alerts:
            entry = state["routes"][a["key"]]
            entry["last_notified_price"] = a["price"]
            entry["last_notified_at"] = checked_at
            entry["drop_percent_vs_notified"] = 0.0
        state["summary"]["last_notification_at"] = checked_at
        state["summary"]["last_notified_airports"] = [a["route"]["airport"] for a in alerts]

    for route in routes:
        key = config.route_key(route)
        state["routes"][key].update(storage.route_stats(history["records"], key, now))

    # 健康警報（停更）走同一支 Webhook；先算好再寫 summary，
    # 警報的去重紀錄要一起存進 state。
    maybe_health_alert(state, routes, now, health_notifier)
    old_summary = state.get("summary", {})
    summary = {
        "updated_at": checked_at,
        "last_attempt_at": checked_at,
        "route_count": len(routes),
        "last_run_success_count": successes,
        "last_run_failure_count": len(failures),
        "last_run_failures": failures,
        "stale_airports": [s["airport"]
                           for s in stale_routes(state, routes, now)],
        "today_success_count": storage.today_success_count(history["records"], now),
        "last_notification_at": old_summary.get("last_notification_at"),
        "last_notified_airports": old_summary.get("last_notified_airports", []),
        "health_alert_signature": old_summary.get("health_alert_signature"),
        "last_health_alert_at": old_summary.get("last_health_alert_at"),
        "pending_alert_count": 0 if notified_ok else len(alerts),
    }
    storage.prune_history(history, now, HISTORY_KEEP_DAYS)
    state["updated_at"] = checked_at
    state["summary"] = summary
    history["generated_at"] = checked_at
    history["routes"] = [
        {**config.public_route(r),
         "search_url": state["routes"][config.route_key(r)].get("search_url")}
        for r in routes
    ]
    history["summary"] = summary
    # 儀表板需要每條航線的最新狀態，附在 history 裡一起給 Pages 讀。
    history["route_state"] = {config.route_key(r): state["routes"][config.route_key(r)]
                              for r in routes}
    storage.save_json_atomic(storage.STATE_FILE, state)
    storage.save_json_atomic(storage.HISTORY_FILE, history)
    print(f"完成：成功 {successes}、失敗 {len(failures)}、"
          f"通知 {len(alerts) if notified_ok else 0}（待重試 {summary['pending_alert_count']}）")
    return summary


if __name__ == "__main__":
    run()
