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
        fields.append({
            "name": f"{FLAG.get(r['country'], '✈️')} {r['city']} {r['airport']}",
            "value": (
                f"**NT${a['price']:,}**（2 人來回總價）\n{change}\n"
                f"桃園 TPE 出發\n去程：{r['depart_date']}　回程：{r['return_date']}\n"
                f"2 位成人・經濟艙・直飛・每人需求 1 件託運行李"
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


def send_discord(alerts: list[dict], dashboard_url: str | None = None) -> bool:
    if not alerts:
        return True
    webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if os.getenv("DRY_RUN", "").strip() == "1":
        print("[DRY_RUN] would send Discord embed for:",
              [a["route"]["airport"] for a in alerts])
        return True
    if not webhook:
        print("DISCORD_WEBHOOK_URL 未設定，不更新通知基準，下一輪再試。")
        return False
    payload = {"username": "機票雷達",
               "embeds": [build_embed(alerts, dashboard_url or config.DASHBOARD_URL)]}
    for attempt in range(1, 4):
        try:
            resp = requests.post(webhook, json=payload, timeout=30)
            if resp.status_code in (200, 204):
                print(f"Discord sent ({len(alerts)} routes).")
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
