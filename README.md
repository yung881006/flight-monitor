# 桃園直飛亞洲機票監控 GitHub 版（只留亞洲組，每小時一次）

只查機票、不訂票：桃園 TPE 直飛香港／馬尼拉／澳門／沖繩，2 人含託運，
2027-02-08~02-14 春節檔期日期，每小時查一次，跌 NT$500 以上才發 Discord。
飯店和機加酒套裝不在這個包裡，那部分網站會擋爬蟲，用 Muse 降低頻率查。
高雄→東京那組已依使用者要求移掉。

## 上傳步驟
1. GitHub repo（Private）→ 點 uploading an existing file。
2. 解壓 zip，把裡面的檔案和 .github 資料夾一起拖上去（不要拖外層資料夾，v3 檔案已在最上層）。
   .github 看不到時，在檔案總管打開「檢視 → 顯示 → 隱藏的項目」。
3. Commit changes。
4. Settings → Secrets and variables → Actions → New repository secret，
   Name 填 DISCORD_WEBHOOK_URL，貼 Discord 頻道「機票雷達」的完整 Webhook URL，不要貼到聊天室。
5. Actions 分頁 → Check Asia flights TPE → Run workflow 手動跑一次，
   第一次會把四個城市價格發到 Discord，收到就代表通了。
