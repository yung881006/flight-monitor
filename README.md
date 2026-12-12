# 🚀 桃園亞洲熱門機票雷達 V2

每小時自動查桃園 TPE 直飛亞洲熱門航線機票（只查機票，不含飯店／套裝），
2 位成人、經濟艙、直飛、每人需求 1 件託運行李、TWD。
首次查到價格，或比上次通知價跌 5% 以上，才發 Discord 通知。
價格歷史存在 JSON，GitHub Pages 儀表板看走勢。

儀表板：https://yung881006.github.io/flight-monitor/

> 注意：需求清單實際列了 **14 個機場**（不是 13 個），V2 全部都監控：
> HKG、MFM、MNL、NRT、HND、KIX、FUK、CTS、NGO、OKA、ICN、PUS、SIN、KUL。
> 東京成田 NRT 與羽田 HND 獨立監控，不混合價格。

## 誰負責什麼

| 負責 | 做什麼 |
|---|---|
| GitHub Actions | 每小時第 13 分鐘自動查價、寫歷史、發 Discord，你不用開電腦 |
| Discord「機票雷達」 | 只在首次或跌 5% 以上時通知，平常不吵你 |
| GitHub Pages 儀表板 | 看最新價、歷史最低／平均、7／30／90 天走勢 |
| 你 | 設定一次 Discord Webhook Secret + Pages 目錄；想改日期時改 `config.py` |
| Muse | 改程式、加航線、解讀價格、查飯店／機加酒（不在這個程式裡） |

## 你要怎麼操作（第一次設定，約 3 分鐘）

1. **Discord Webhook**：repo → Settings → Secrets and variables → Actions →
   New repository secret，Name 填 `DISCORD_WEBHOOK_URL`，
   Value 貼 Discord 頻道的 Webhook URL。不要貼到聊天室、不要寫進程式碼。
   （舊版若已設定過，這步跳過。）
2. **GitHub Pages**：repo → Settings → Pages → Build and deployment →
   Deploy from a branch，Branch 選 `main`、資料夾選 `/docs`，Save。
   幾分鐘後開 https://yung881006.github.io/flight-monitor/
3. **第一次手動測試**：repo → Actions → 「Asia flight monitor V2」→
   Run workflow。跑完看：Discord 有沒有收到首次價格卡片（新增航線第一次會通知）、
   儀表板卡片有沒有價格、repo 有沒有自動 commit 更新 JSON。
4. 之後不用管，每小時自動跑。想確認有在跑就看 Actions 分頁綠色勾勾。

## 改日期／加航線

只改 `config.py` 的 `ROUTES`：

- 每條航線獨立 `depart_date` / `return_date`。
- 同一目的地多組日期：複製一筆改日期即可，價格基準各自獨立。
- 改日期後自動建立新的追蹤紀錄，舊日期歷史保留、不互相比較。
- HKG／MNL／MFM／OKA 是原本指定日期；其餘新增的 10 條
  先用 2027-02-08 去、2027-02-12 回的**預設日期**（`date_is_default: True`），
  不是你指定的日期，要改直接改 `config.py`。

## 通知規則（沒有固定預算上限）

- 每組「航線＋去回日期」第一次取得有效價格 → 通知。
- 之後比**上一次成功通知的價格**跌 5% 以上 → 再通知。
- 上漲、持平、查價失敗 → 不通知。不同目的地／日期不共用基準。
- Discord 發送失敗不會更新通知基準，下一輪會再嘗試，不漏報也不洗版。
- 查不到價格不會產生假價格、不會拿舊價冒充新價，歷史不會被清空。

## 檔案結構

```
├── .github/workflows/monitor.yml   每小時自動查價（舊 check_asia.yml 已改手動）
├── config.py                       航線與日期設定（改日期改這裡）
├── monitor.py                      主程式
├── flight_search.py                Google Flights 查價（fast-flights 3.1.0）
├── notifications.py                Discord Embed 通知
├── storage.py                      JSON 歷史／狀態／統計
├── asia_monitor.py                 相容舊入口，轉呼叫 monitor.py
├── data/asia_state.json            每條航線最新狀態與通知基準
├── docs/                           GitHub Pages 儀表板
│   ├── index.html / style.css / app.js
│   └── data/asia_history.json      完整價格歷史（公開資料，無秘密）
├── tests/test_logic.py             離線邏輯測試
└── requirements.txt
```

舊檔案 `monitor.py` 以外：根目錄舊 `asia_state.json`、`asia_history.json`、
高雄→東京的舊程式不在 V2 流程內，可刪可留，不影響運作。

## 注意事項

- `checked_bags` 是搜尋時的行李需求條件，不代表最終訂票一定含託運；
  實際票價與行李額度訂票時再確認，廉航尤其要看清楚。
- Google Flights 偶爾擋爬蟲，單條航線失敗會記錄原因、下一小時再查，
  不影響其他航線。
- 歷史統計只用實際累積的資料，剛開始監控的航線會顯示「尚無足夠歷史紀錄」。
- 本地測試：`python -m unittest discover tests`；
  不想真的發 Discord 時設環境變數 `DRY_RUN=1`。
