import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
import flight_search
import monitor
import storage
from notifications import build_embed, should_alert


class FakeResult:
    def __init__(self, price=None, error=None):
        self.ok = price is not None
        self.price = price
        self.error = error


class TestLogic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        storage.STATE_FILE = base / "data" / "asia_state.json"
        storage.HISTORY_FILE = base / "docs" / "data" / "asia_history.json"
        storage.save_json_atomic(storage.STATE_FILE, storage.empty_state())
        storage.save_json_atomic(storage.HISTORY_FILE, storage.empty_history())

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_listed_airports_present_and_independent(self):
        codes = [r["airport"] for r in config.ROUTES]
        self.assertEqual(codes, ["HKG", "MFM", "MNL", "NRT", "HND", "KIX", "FUK",
                                 "CTS", "NGO", "OKA", "ICN", "PUS", "SIN", "KUL"])
        keys = [config.route_key(r) for r in config.ROUTES]
        self.assertEqual(len(keys), len(set(keys)))  # NRT/HND 不混、日期不同不混

    def test_original_dates_preserved(self):
        by_code = {r["airport"]: r for r in config.ROUTES}
        self.assertEqual((by_code["HKG"]["depart_date"], by_code["HKG"]["return_date"]),
                         ("2027-02-08", "2027-02-12"))
        self.assertEqual((by_code["MNL"]["depart_date"], by_code["MNL"]["return_date"]),
                         ("2027-02-09", "2027-02-12"))
        self.assertEqual((by_code["MFM"]["depart_date"], by_code["MFM"]["return_date"]),
                         ("2027-02-09", "2027-02-13"))
        self.assertEqual((by_code["OKA"]["depart_date"], by_code["OKA"]["return_date"]),
                         ("2027-02-10", "2027-02-14"))

    def test_alert_rule(self):
        self.assertTrue(should_alert(10000, None))       # 首次
        self.assertTrue(should_alert(9500, 10000))       # 剛好跌 5%
        self.assertFalse(should_alert(9501, 10000))      # 跌不到 5%
        self.assertFalse(should_alert(10000, 10000))     # 持平
        self.assertFalse(should_alert(11000, 10000))     # 上漲

    def test_discord_failure_keeps_baseline_then_success_updates(self):
        route = config.ROUTES[0]
        sent = []
        monitor.run([route], fetcher=lambda r: FakeResult(10000),
                    notifier=lambda alerts: sent.append(alerts) or False,
                    health_notifier=lambda stale: True)
        state = storage.load_state()
        entry = state["routes"][config.route_key(route)]
        self.assertEqual(entry["latest_price"], 10000)
        self.assertIsNone(entry["last_notified_price"])  # 失敗不更新基準
        monitor.run([route], fetcher=lambda r: FakeResult(9900),
                    notifier=lambda alerts: True, force=True,
                    health_notifier=lambda stale: True)
        entry = storage.load_state()["routes"][config.route_key(route)]
        self.assertEqual(entry["last_notified_price"], 9900)  # 成功才更新

    def test_one_route_failure_does_not_block_others(self):
        routes = config.ROUTES[:3]
        prices = {"HKG": FakeResult(10000), "MFM": FakeResult(error="blocked"),
                  "MNL": FakeResult(15000)}
        summary = monitor.run(routes, fetcher=lambda r: prices[r["airport"]],
                              notifier=lambda alerts: True,
                              health_notifier=lambda stale: True)
        self.assertEqual(summary["last_run_success_count"], 2)
        self.assertEqual(summary["last_run_failure_count"], 1)
        history = storage.load_history()
        self.assertEqual(len(history["records"]), 2)  # 失敗不寫假價格

    def test_no_repeat_alert_without_5_percent_drop(self):
        route = config.ROUTES[0]
        calls = []
        monitor.run([route], fetcher=lambda r: FakeResult(10000),
                    notifier=lambda a: calls.append(len(a)) or True,
                    health_notifier=lambda stale: True)
        monitor.run([route], fetcher=lambda r: FakeResult(9800),
                    notifier=lambda a: calls.append(len(a)) or True,
                    force=True, health_notifier=lambda stale: True)
        self.assertEqual(calls, [1])  # 第二次只跌 2%，不通知、不洗版

    def test_stats_and_dedupe(self):
        history = storage.empty_history()
        rec = monitor.make_record(config.ROUTES[0], 10000, "2026-12-13T00:00:00+00:00")
        self.assertTrue(storage.add_record(history, rec))
        self.assertFalse(storage.add_record(history, dict(rec)))  # 重複不寫
        stats = storage.route_stats(history["records"], config.route_key(config.ROUTES[0]))
        self.assertEqual(stats["lowest_price"], 10000)
        self.assertIsNone(stats["trend_7d_percent"])  # 資料不足不假裝趨勢

    def test_extract_prices_skips_flight_without_price(self):
        # 實測釜山：易斯達航空那班沒價格，fast-flights parse() 會整條爆掉；
        # 寬容解析要跳過它，保留其他航班的有效價格。
        import json as _json
        payload = [None, None, None,
                   [[[[], [[None, 30004]]], [[], [[None, 30784]]],
                     [[], [[], "token-without-price"]]]]]
        html = ('<script class="ds:1">data:' + _json.dumps(payload)
                + ', sideChannel: {}</script>')
        self.assertEqual(flight_search.extract_prices(html), [30004, 30784])

    def test_embed_contents(self):
        embed = build_embed([{"route": config.ROUTES[3], "price": 12800,
                              "previous_notified_price": 13600}],
                            "https://example.github.io/flight-monitor/")
        text = str(embed)
        for needle in ["東京成田", "NRT", "NT$12,800", "降價 NT$800", "5.9%",
                       "2027-02-08", "直飛", "託運行李"]:
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()


class TestRollingAndHealth(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        storage.STATE_FILE = base / "data" / "asia_state.json"
        storage.HISTORY_FILE = base / "docs" / "data" / "asia_history.json"
        storage.save_json_atomic(storage.STATE_FILE, storage.empty_state())
        storage.save_json_atomic(storage.HISTORY_FILE, storage.empty_history())

    def tearDown(self):
        self.tmp.cleanup()

    def test_rolling_keeps_weekday_and_offsets(self):
        from datetime import date
        # 2027-01-01：範本週 02-08 距今 38 天，不推
        r = config.effective_route(config.ROUTES[0], date(2027, 1, 1))
        self.assertEqual(r["depart_date"], "2027-02-08")
        # 2027-01-20：距今 19 天 < 35，推 3 週到 03-01（仍是週一）
        r = config.effective_route(config.ROUTES[0], date(2027, 1, 20))
        self.assertEqual(r["depart_date"], "2027-03-01")
        self.assertEqual(r["return_date"], "2027-03-05")
        # 澳門範本晚一天出發，滾動後偏移保留
        mfm = config.effective_route(config.ROUTES[1], date(2027, 1, 20))
        self.assertEqual(mfm["depart_date"], "2027-03-02")

    def test_rolled_week_carries_baseline_no_first_alert_spam(self):
        route = config.ROUTES[0]
        calls = []
        monitor.run([route], fetcher=lambda r: FakeResult(10000),
                    notifier=lambda a: calls.append(len(a)) or True,
                    health_notifier=lambda stale: True)
        rolled = config.effective_route(route, __import__("datetime").date(2027, 1, 20))
        monitor.run([rolled], fetcher=lambda r: FakeResult(9800),
                    notifier=lambda a: calls.append(len(a)) or True,
                    force=True, health_notifier=lambda stale: True)
        self.assertEqual(calls, [1])  # 只跌 2%，換週不重發首次通知

    def test_stale_health_alert_once_per_day(self):
        from datetime import datetime, timedelta, timezone
        route = config.ROUTES[0]
        now = datetime(2027, 1, 10, tzinfo=timezone.utc)
        sent = []
        monitor.run([route], fetcher=lambda r: FakeResult(error="blocked"),
                    notifier=lambda a: True,
                    health_notifier=lambda stale: sent.append(stale) or True,
                    force=True, now=now)
        self.assertEqual(len(sent), 1)  # 從未成功，停更警報
        monitor.run([route], fetcher=lambda r: FakeResult(error="blocked"),
                    notifier=lambda a: True,
                    health_notifier=lambda stale: sent.append(stale) or True,
                    force=True, now=now + timedelta(hours=2))
        self.assertEqual(len(sent), 1)  # 同一批一天最多一則


class TestSelfSelectedTime(unittest.TestCase):
    def test_lead_days_self_selected(self):
        from datetime import date
        # 自選 14 天後：2027-01-01 時範本 02-08 已在 14 天外，不推；
        # 02-01 時推到距今至少 14 天的那週（02-15）
        s = {"lead_days": 14, "fixed_depart_date": None}
        r = config.effective_route(config.ROUTES[0], date(2027, 2, 1), s)
        self.assertEqual(r["depart_date"], "2027-02-15")

    def test_fixed_depart_date_self_selected(self):
        from datetime import date
        s = {"lead_days": 35, "fixed_depart_date": "2027-03-01"}
        r = config.effective_route(config.ROUTES[0], date(2027, 1, 1), s)
        self.assertEqual((r["depart_date"], r["return_date"]),
                         ("2027-03-01", "2027-03-05"))
        mfm = config.effective_route(config.ROUTES[1], date(2027, 1, 1), s)
        self.assertEqual(mfm["depart_date"], "2027-03-02")  # 偏移保留

    def test_fixed_date_passed_falls_back_to_rolling(self):
        from datetime import date
        s = {"lead_days": 35, "fixed_depart_date": "2027-02-08"}
        r = config.effective_route(config.ROUTES[0], date(2027, 2, 20), s)
        self.assertGreaterEqual(r["depart_date"], "2027-03-27")


class TestSelfSelectedTrip(unittest.TestCase):
    def test_nights_adults_bags_self_selected(self):
        from datetime import date
        s = {"lead_days": 35, "fixed_depart_date": "2027-03-01",
             "nights": 6, "adults": 3, "checked_bags_per_person": 0}
        r = config.effective_route(config.ROUTES[0], date(2027, 1, 1), s)
        self.assertEqual((r["depart_date"], r["return_date"], r["nights"]),
                         ("2027-03-01", "2027-03-07", 6))
        self.assertEqual((r["adults"], r["checked_bags_per_person"]), (3, 0))
        self.assertIn("-a3b0", config.route_key(r))

    def test_embed_reflects_selection(self):
        from datetime import date
        s = {"lead_days": 35, "fixed_depart_date": None, "nights": None,
             "adults": 1, "checked_bags_per_person": 0}
        route = config.effective_route(config.ROUTES[3], date(2027, 1, 1), s)
        embed = build_embed([{"route": route, "price": 12800,
                              "previous_notified_price": None}],
                            "https://example.github.io/flight-monitor/")
        text = str(embed)
        self.assertIn("1 人來回總價", text)
        self.assertIn("不含託運", text)


class TestLinePushOptional(unittest.TestCase):
    def test_line_push_skipped_without_secrets(self):
        import os
        from unittest.mock import patch
        from notifications import send_line_push, alerts_to_text
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(send_line_push("test"))  # 沒設定不擋主通知
        route = config.effective_route(config.ROUTES[0])
        text = alerts_to_text([{"route": route, "price": 9999}])
        self.assertIn("香港", text)
        self.assertIn("NT$9,999", text)
