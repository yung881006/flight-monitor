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
from notifications import send_discord, should_alert

# 排程每小時排四次備援（GitHub 免費排程常整輪被跳過），
# 距上次成功查價未滿這個分鐘數的輪次直接跳過，避免重複查價灌水。
MIN_INTERVAL_MINUTES = 45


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
        "adults": config.ADULTS,
        "cabin": config.CABIN,
        "direct_only": True,
        "checked_bags_per_person": config.CHECKED_BAGS_PER_PERSON,
        "checked_at": checked_at,
        "source": "Google Flights via fast-flights",
    }


def run(routes=None, fetcher=None, notifier=send_discord,
        force=None, now=None) -> dict:
    routes = routes if routes is not None else config.ROUTES
    state = storage.load_state()
    history = storage.load_history()
    now = now or datetime.now(timezone.utc)
    if force is None:  # 手動觸發時 workflow 會傳 FORCE_CHECK=1
        force = os.environ.get("FORCE_CHECK", "").strip() in ("1", "true", "yes")
    last_success = last_success_time(state, history)
    if should_skip(last_success, now, force):
        minutes = (now - last_success).total_seconds() / 60
        print(f"跳過本輪：距上次成功查價僅 {minutes:.0f} 分鐘"
              f"（未滿 {MIN_INTERVAL_MINUTES} 分鐘），避免備援排程重複查價。"
              "手動 Run workflow 可強制執行。")
        return {**state.get("summary", {}), "skipped": True,
                "skip_reason": f"距上次成功查價 {minutes:.0f} 分鐘"}
    if fetcher is None:  # 需要查價時才載入 fast-flights，方便離線測試
        from flight_search import fetch_cheapest
        fetcher = fetch_cheapest
    checked_at = now.isoformat()
    alerts, successes, failures = [], 0, []

    for route in routes:
        key = config.route_key(route)
        entry = state["routes"].setdefault(key, {
            **config.public_route(route),
            "latest_price": None, "last_notified_price": None,
            "last_notified_at": None, "last_success_at": None,
            "last_attempt_at": None, "last_error": None,
        })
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
        time.sleep(1)  # 航線之間稍等，降低被 Google 擋的機會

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

    summary = {
        "updated_at": checked_at,
        "route_count": len(routes),
        "last_run_success_count": successes,
        "last_run_failure_count": len(failures),
        "last_run_failures": failures,
        "today_success_count": storage.today_success_count(history["records"], now),
        "last_notification_at": state["summary"].get("last_notification_at"),
        "last_notified_airports": state["summary"].get("last_notified_airports", []),
        "pending_alert_count": 0 if notified_ok else len(alerts),
    }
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
