"""JSON 歷史與狀態保存：安全寫入、去重、統計。

- data/asia_state.json：每組航線＋日期的最新狀態與通知基準。
- docs/data/asia_history.json：給 GitHub Pages 讀的完整歷史（只放票價，無秘密）。
單一航線失敗不會清空歷史；寫入用暫存檔 + os.replace，避免寫一半損壞。
"""
from __future__ import annotations

import json
import os
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "data" / "asia_state.json"
HISTORY_FILE = BASE_DIR / "docs" / "data" / "asia_history.json"
TAIPEI = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_json(path: Path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # 檔案壞掉時不清空、不覆蓋，先報錯讓人處理
        raise RuntimeError(f"無法讀取 {path}: {exc}") from exc
    return default


def save_json_atomic(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def empty_state() -> dict:
    return {"version": 2, "updated_at": None, "summary": {}, "routes": {}}


def empty_history() -> dict:
    return {"version": 2, "generated_at": None, "routes": [], "records": [], "summary": {}}


def load_state() -> dict:
    state = load_json(STATE_FILE, empty_state())
    if not isinstance(state, dict) or "routes" not in state:
        # 舊版格式（以機場代碼為 key）在 monitor 啟動時由 migrate 處理；
        # 這裡只接受 V2，舊檔已在升級包中轉換好。
        raise RuntimeError("asia_state.json 不是 V2 格式，請確認升級包已完整覆蓋")
    return state


def load_history() -> dict:
    history = load_json(HISTORY_FILE, empty_history())
    if isinstance(history, list):  # 舊版是 list，轉成 V2 容器但保留每筆紀錄
        history = {"version": 2, "generated_at": None, "routes": [],
                   "records": history, "summary": {}}
    history.setdefault("records", [])
    return history


def add_record(history: dict, record: dict) -> bool:
    """加入一筆成功查價；同 key+時間+價格視為重複，不重複寫。"""
    rid = record["id"]
    if any(r.get("id") == rid for r in history["records"]):
        return False
    history["records"].append(record)
    history["records"].sort(key=lambda r: r.get("checked_at", ""))
    return True


def _parse_time(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None


def route_stats(records: list[dict], key: str, now: datetime | None = None) -> dict:
    """同一目的地＋同一去回日期的統計；沒有資料就回空值，不假裝有歷史。"""
    rows = [r for r in records if r.get("route_key") == key and isinstance(r.get("price"), (int, float))]
    if not rows:
        return {"count": 0, "lowest_price": None, "highest_price": None,
                "average_price": None, "trend_7d_percent": None, "trend_30d_percent": None}
    prices = [r["price"] for r in rows]
    now = now or datetime.now(timezone.utc)

    def trend(days: int):
        cutoff = now - timedelta(days=days)
        window = [r for r in rows if (_parse_time(r.get("checked_at")) or now) >= cutoff]
        if len(window) < 2 or not window[0]["price"]:
            return None
        return round((window[-1]["price"] - window[0]["price"]) / window[0]["price"] * 100, 2)

    return {
        "count": len(rows),
        "lowest_price": min(prices),
        "highest_price": max(prices),
        "average_price": round(statistics.fmean(prices)),
        "trend_7d_percent": trend(7),
        "trend_30d_percent": trend(30),
    }


def today_success_count(records: list[dict], now: datetime | None = None) -> int:
    now_tpe = (now or datetime.now(timezone.utc)).astimezone(TAIPEI)
    count = 0
    for r in records:
        t = _parse_time(r.get("checked_at"))
        if t and t.astimezone(TAIPEI).date() == now_tpe.date():
            count += 1
    return count


def prune_history(history: dict, now: datetime, keep_days: int) -> int:
    """刪掉太舊的歷史紀錄，避免 JSON 與 repo 無上限長大。"""
    cutoff = now - timedelta(days=keep_days)
    before = len(history.get("records", []))
    history["records"] = [
        r for r in history.get("records", [])
        if (_parse_time(r.get("checked_at")) or now) >= cutoff]
    return before - len(history["records"])
