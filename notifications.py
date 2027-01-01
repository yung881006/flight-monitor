"""Discord 通知：首次出現或比上次通知價跌 5% 以上才發。

Webhook 只從環境變數 DISCORD_WEBHOOK_URL 讀（GitHub Secrets），不寫死。
發送失敗（含未設定 webhook）回傳 False，呼叫端不得更新通知基準，
下一輪會再嘗試，不會漏報、也不會洗版。
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

import requests

import config

FLAG = {"日本": "🇯🇵", "韓國": "🇰🇷", "香港": "🇭🇰", "澳門": "🇲🇴",
        "菲律賓": "🇵🇭", "新加坡": "🇸🇬", "馬來西亞": "🇲🇾"}


def should_alert(price: int, last_notified_price) -> bool:
    if last_notified_price is None:
        return True
    return price <= last_notified_price * (1 - config.DROP_PERCENT)


def build_embed(alerts: list[dict], dashboard_url: str) -> dict:
    fields = []
    for a in sorted(alerts, key=lambda x: x["price"]):
        r = a["route"]
        if a.get("previous_notified_price"):
            drop = a["previous_notified_price"] - a["price"]
            pct = drop / a["previous_notified_price"] * 100
            change = (f"📉 降價 NT${drop:,}（{pct:.1f}%）\n"
                      f"上次通知：NT${a['previous_notified_price']:,}")
        else:
            change = "🆕 首次查到價格"
        adults = r.get("adults", config.ADULTS)
        bags = r.get("checked_bags_per_person",
                     config.CHECKED_BAGS_PER_PERSON)
        bags_text = "不含託運" if bags == 0 else f"每人需求 {bags} 件託運行李"
        fields.append({
            "name": f"{FLAG.get(r['country'], '✈️')} {r['city']} {r['airport']}",
            "value": (
                f"**NT${a['price']:,}**（{adults} 人來回總價）\n{change}\n"
                f"桃園 TPE 出發\n去程：{r['depart_date']}　回程：{r['return_date']}\n"
                f"{adults} 位成人・經濟艙・直飛・{bags_text}"
                + (f"\n[在 Google Flights 查看／訂票]({a['search_url']})"
                   if a.get("search_url") else "")
            ),
            "inline": False,
        })
    return {
        "title": "✈️ 桃園亞洲熱門機票降價速報",
        "url": dashboard_url,
        "description": (
            "只查機票，未含飯店。行李為搜尋需求條件，實際票價與託運額度"
            "請到訂票網站確認。\n"
            f"📊 [查看歷史價格走勢]({dashboard_url})"
        ),
        "color": 0x16A34A,
        "fields": fields[:25],
        "footer": {"text": "Google Flights 顯示價・每小時查一次・首次或跌 5% 以上才通知"},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def build_health_embed(stale: list[dict], dashboard_url: str) -> dict:
    """停更警報：哪幾條航線多久沒查到新價，明講，不假裝還在監控。"""
    lines = []
    for s in stale:
        last = s.get("last_success_at") or "從未成功"
        try:
            from datetime import datetime, timedelta
            last = (datetime.fromisoformat(last) + timedelta(hours=8)).strftime("%m/%d %H:%M")
        except Exception:
            pass
        lines.append(f"⚠️ {s['city']} {s['airport']}：最後成功 {last}"
                     f"（{s['stale_hours']:.0f} 小時前）"
                     + (f"，最近錯誤：{s['last_error']}" if s.get("last_error") else ""))
    return {
        "title": "🩺 機票雷達健康警報：有航線查不到價",
        "url": dashboard_url,
        "description": ("以下航線超過 "
                        f"{config.STALE_ALERT_HOURS} 小時沒有查到新價格，"
                        "儀表板上的是舊價，請勿當即時價。\n" + "\n".join(lines)
                        + f"\n📊 [查看儀表板]({dashboard_url})"),
        "color": 0xDC2626,
        "footer": {"text": "同一批停更航線一天最多提醒一次；恢復查價後自動解除"},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _post_webhook(payload: dict, label: str) -> bool:
    webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if os.getenv("DRY_RUN", "").strip() == "1":
        print(f"[DRY_RUN] would send Discord {label}")
        return True
    if not webhook:
        print("DISCORD_WEBHOOK_URL 未設定，不更新通知基準，下一輪再試。")
        return False
    for attempt in range(1, 4):
        try:
            resp = requests.post(webhook, json=payload, timeout=30)
            if resp.status_code in (200, 204):
                print(f"Discord sent ({label}).")
                return True
            if resp.status_code == 429:
                wait = 5
                try:
                    wait = float(resp.json().get("retry_after", 5))
                except Exception:
                    pass
                print(f"Discord rate limited, wait {wait}s")
                time.sleep(min(wait, 30))
                continue
            print(f"Discord attempt {attempt} HTTP {resp.status_code}: {resp.text[:200]}")
        except Exception as exc:
            print(f"Discord attempt {attempt} failed: {exc}")
        if attempt < 3:
            time.sleep(3 * attempt)
    return False


def send_discord(alerts: list[dict], dashboard_url: str | None = None) -> bool:
    """降價通知。超過 Discord 單則 25 欄位上限就分多則發，
    全部成功才回 True（基準才更新），不靜默截斷。"""
    if not alerts:
        return True
    url = dashboard_url or config.DASHBOARD_URL
    for i in range(0, len(alerts), 25):
        chunk = alerts[i:i + 25]
        payload = {"username": "機票雷達",
                   "embeds": [build_embed(chunk, url)]}
        if not _post_webhook(payload, f"{len(chunk)} routes"):
            return False
    send_line_push(alerts_to_text(alerts))  # LINE 失敗不擋基準更新
    return True


def send_health(stale: list[dict], dashboard_url: str | None = None) -> bool:
    if not stale:
        return True
    payload = {"username": "機票雷達",
               "embeds": [build_health_embed(
                   stale, dashboard_url or config.DASHBOARD_URL)]}
    ok = _post_webhook(payload, f"health alert {len(stale)} routes")
    if ok:
        send_line_push(stale_to_text(stale))
    return ok


def send_line_push(text: str) -> bool:
    """選配：降價/停更時也推 LINE（主動推播，吃 LINE 每月額度，
    台灣免費方案 200 則/月；降價警報一個月通常個位數，夠用）。
    需要 GitHub Secrets：LINE_CHANNEL_ACCESS_TOKEN、LINE_USER_ID。
    沒設定就跳過（回 True，不擋 Discord 主通知）；設定了但失敗回 False。
    Token 只放 header，不寫進 log。"""
    token = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    user_id = os.getenv("LINE_USER_ID", "").strip()
    if not token or not user_id:
        return True
    if os.getenv("DRY_RUN", "").strip() == "1":
        print("[DRY_RUN] would send LINE push")
        return True
    try:
        resp = requests.post(
            "https://api.line.me/v2/bot/message/push",
            headers={"Authorization": f"Bearer {token}",
                     "Content-Type": "application/json"},
            json={"to": user_id,
                  "messages": [{"type": "text", "text": text[:4900]}]},
            timeout=30)
        if resp.status_code == 200:
            print("LINE push sent.")
            return True
        print(f"LINE push HTTP {resp.status_code}")
        return False
    except Exception as exc:
        print(f"LINE push failed: {type(exc).__name__}")
        return False


def alerts_to_text(alerts: list[dict]) -> str:
    lines = ["✈️ 機票降價速報"]
    for a in sorted(alerts, key=lambda x: x["price"]):
        r = a["route"]
        lines.append(
            f"{r['city']} {r['airport']} NT${a['price']:,} "
            f"({r['depart_date']} 去 {r['return_date']} 回)")
    lines.append(config.DASHBOARD_URL)
    return "\n".join(lines)


def stale_to_text(stale: list[dict]) -> str:
    lines = ["🩺 機票雷達健康警報：以下航線查不到新價"]
    for s in stale:
        lines.append(f"{s['city']} {s['airport']} 停更 {s['stale_hours']:.0f} 小時")
    lines.append(config.DASHBOARD_URL)
    return "\n".join(lines)
