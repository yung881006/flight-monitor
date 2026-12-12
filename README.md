# 桃園直飛亞洲機票雷達（GitHub 版，只留亞洲組，每小時一次）

## 現在的操作流程（搬好之後，你不用管它）
1. GitHub 每小時第 13 分鐘自動跑 `asia_monitor.py`，查桃園直飛香港／馬尼拉／澳門／沖繩，2 人含託運機票價。
2. 價格寫進 `asia_state.json` 和 `asia_history.json`，自動 commit 回 repo，所以走勢圖有歷史資料。
3. 只有第一次、或比上次已通知價格跌 5% 以上，才發 Discord 美觀卡片到「機票雷達」頻道。沒跌就不吵你。
4. 你什麼都不用做。想看走勢圖就打開 GitHub Pages 網站（見下面），想確認有沒有在跑就去 repo 的 Actions 分頁看綠色勾勾。
5. 飯店和機加酒套裝不在這個程式裡（網站會擋爬蟲），要查時再找 Muse 降低頻率查，不要每小時查，會燒額度。
6. 高雄→東京那組已依使用者要求移掉，repo 裡舊的 `monitor.py`、`state.json` 可以刪掉，不刪也不會跑。

## Discord 美觀卡片 + 網站走勢圖（v4 新增）
- Discord 通知已改成 Embed 卡片：四個城市價格、漲跌、日期，一眼看完。這是 Discord 能做到的最美觀格式，互動地圖和走勢圖放不進 Discord。
- 走勢圖網站：把 `index.html` 上傳到 repo 後，Settings → Pages → Build and deployment 選 Deploy from a branch，Branch 選 main / (root)，Save。
  幾分鐘後網站會在 `https://yung881006.github.io/flight-monitor/`（把 yung881006 換成你的帳號）。
- 想讓 Discord 卡片附上網站連結：Settings → Secrets and variables → Actions → Variables 分頁不是，改在 workflow 的 env 加 `DASHBOARD_URL`，或直接改 `asia_monitor.py` 裡 DASHBOARD_URL 那行預設值。

## 第一次上傳／更新檔案
1. 解壓 zip，把裡面檔案和 `.github` 資料夾拖到 repo 的 uploading an existing file 頁面，同名檔案會覆蓋舊版。
2. `.github` 拖不上去時，用 Add file → Create new file，檔名打 `.github/workflows/check_asia.yml` 貼內容。
3. Settings → Secrets and variables → Actions → New repository secret，Name 填 `DISCORD_WEBHOOK_URL`，貼 Discord 頻道完整 Webhook URL，不要貼到聊天室。
4. Actions → Check Asia flights TPE → Run workflow 手動跑一次，Discord 收到卡片就代表通了。

## 額度
Private repo 每月 2,000 分鐘免費 Actions 額度，每小時一次約 720 次/月，在額度內。
Google Flights 爬蟲常失敗，程式重試 3 次，失敗那輪跳過，下一小時再查，log 紅字不用處理。
