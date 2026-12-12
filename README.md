# 機票雷達 GitHub 版（不用打指令，網頁上傳就好）

這個包裡有兩組監控，都只查價、不訂票：
1. 高雄 KHH → 東京成田 NRT，2027-03-15 去、03-20 回，1 人，低於 NT$10,000 才發 Discord，每 1 小時查一次（v2 安全版，原因見下方額度說明）。
2. 桃園 TPE 直飛香港／馬尼拉／澳門／沖繩，2 人含託運機票價，每 3 小時查一次，跌 NT$500 以上才發 Discord。飯店和機加酒套裝不在這個包裡，那部分網站會擋爬蟲，要用 Muse 降低頻率查。

## 你要做的事，只有 5 步，大約 5 分鐘

### 第 1 步：建一個 private repo
1. 打開 https://github.com ，登入（沒有帳號先註冊一個，免費）。
2. 右上角 + → New repository。
3. Repository name 填 `flight-monitor`，選 **Private**（一定要 private，不要 public）。
4. 其他都不要勾，按 Create repository。

### 第 2 步：把檔案上傳上去
1. 先把 Muse 給你的 zip 解壓縮。如果解壓後多了一層資料夾，要**打開那層資料夾**，裡面才是 `monitor.py`、`asia_monitor.py`、`requirements.txt`、`state.json`、`asia_state.json`、`README.md` 和 `.github` 資料夾。千萬不要把外層資料夾整個拖上 GitHub，那樣 `.github` 不在 repo 根目錄，Actions 不會出現。
   - 注意：`.github` 是隱藏資料夾，解壓後如果看不到，要在檔案總管打開「顯示隱藏項目」。
2. 回到 GitHub repo 頁面，點 `uploading an existing file` 連結（或 Add file → Upload files）。
3. 把解壓出來的**所有檔案和 `.github` 資料夾**一起拖進去上傳。
   - 如果 `.github` 資料夾拖不上去，改用這個方法：在 repo 按 Add file → Create new file，檔名打 `.github/workflows/check_flights.yml`，把 Muse 給的同名檔案內容貼上；`check_asia.yml` 也照做一次。
4. 按 Commit changes。

### 第 3 步：放 Discord 通知地址（Secret）
1. 先去 Discord，你要收通知的頻道「機票雷達」→ 編輯頻道 → 整合 → Webhook → 複製 Webhook URL。
   - 完整一條，長得像 `https://discord.com/api/webhooks/數字/亂碼`。
   - 這條不要貼到聊天室、不要寫進任何檔案，只放進下一步的 Secret。
2. 回 GitHub repo → Settings → Secrets and variables → Actions → New repository secret。
3. Name 填 `DISCORD_WEBHOOK_URL`，Secret 貼上剛複製的完整 URL，按 Add secret。

### 第 4 步：手動測試一次
1. Repo 上方 Actions 分頁 → 左邊選 `Check flights KHH-NRT` → Run workflow → Run workflow。
2. 等 1–2 分鐘，點進去看有沒有綠色勾勾，log 裡會印目前最低價。
   - 現在價格約 NT$14,140，高於 NT$10,000，所以 Discord 不會收到通知，這是正常的。
   - 想確認 Discord 通不通，可以先在 Actions 裡跑 Asia 那組，第一次跑會把四個城市的價格都發到 Discord，因為是第一次通知。
3. `Check Asia flights TPE` 也照樣 Run workflow 測試一次。

### 第 5 步：回來告訴 Muse
GitHub 那邊綠色勾勾跑完後，回 Muse 跟我說「GitHub 跑起來了」，我再幫你把 Muse 這邊重複的排程停掉或降頻，省額度，也避免兩邊重複通知。

## 常見問題
- Actions 沒自動跑？GitHub 排程常延遲，private repo 第一次要先手動 Run 一次，之後才會照排程跑。
- 價格查不到、log 紅字？Google Flights 爬蟲本來就常失敗，程式會重試 3 次，失敗那輪跳過，下一輪再查，不用處理。
- Discord 沒收到？先確認 Secret 名稱拼字是 `DISCORD_WEBHOOK_URL`，而且貼的是完整 URL 不是只有後半段。
- 額度（重要）：GitHub Free 的 private repo 每月只有 2,000 分鐘免費 Actions 額度，每次執行以分鐘為單位進位。高雄組若每 30 分鐘跑一次，一個月約 1,440 次，光這一組就可能吃掉甚至超過額度。所以 v2 把高雄組改成每小時一次（約 720 次/月），加上亞洲組每 3 小時（約 240 次/月），比較安全。想要每 30 分鐘又不花錢，另一條路是把 repo 改 public（標準 runner 免費，Secret 仍然不會公開，但程式碼和你的旅遊日期會公開），要不要這樣做先跟 Muse 確認。
