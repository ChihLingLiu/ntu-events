# 系統架構與 NoSQL 設計

> 對應報告「系統設計」中的「前後端架構（client-server）」與「NoSQL 簡述」（必寫）。正規化分析見同資料夾 `database-design.md`，資料表欄位見 `資料字典.md`，關聯綱要圖見 `關聯綱要圖.md`。

## Client-server 架構

```
瀏覽器（static/index.html、app.js、styles.css，原生 JavaScript，同一個前端依角色顯示功能）
   │  HTTP + JSON（/api/...），登入狀態以 HttpOnly cookie 傳遞
   ▼
server.py（Python 標準函式庫 ThreadingHTTPServer，預設埠 8765；每個請求一條執行緒）
   │  api.dispatch：驗證身分與權限 → 寫入時先 BEGIN IMMEDIATE → 執行業務規則 → COMMIT
   ├──▶ SQLite events.sqlite3（關聯式資料：19 張表、外鍵、CHECK、觸發器；WAL 模式）
   ├──▶ DBM behavior.*（NoSQL 鍵值資料庫：活動瀏覽、搜尋紀錄）
   └──▶ SQLite official-events.sqlite3（臺大官方活動快取，背景定期同步）
            ▲ 背景同步：my.ntu.edu.tw 活動報名系統、ann.cc.ntu.edu.tw 校園公佈欄 RSS
```

報告可強調的重點：

- **前後端分離**：前端只透過 JSON API 存取資料，不直接連資料庫；同一個 API 也被測試程式直接呼叫。
- **只有一個前端**：學生、組織負責人、平台管理員共用同一個網站，登入後依權限顯示不同選單與按鈕，符合老師「只要一個前端系統」的要求。
- **每個 HTTP 請求取得自己的 SQLite 連線**：兩個瀏覽器同時操作時，衝突由資料庫交易處理，而不是靠前端（見 07 資料夾）。
- **不依賴第三方套件**：只用 Python 標準函式庫，助教安裝時只需要 Python 3.10 以上。

## NoSQL：DBM 鍵值資料庫

| 項目 | 說明 |
|---|---|
| 引擎 | Python `dbm`（GNU dbm，沒有時退回 `dbm.dumb`）；程式刻意禁止使用以 SQLite 實作的 DBM，確保真的是另一種資料庫 |
| 存什麼 | 登入使用者開啟活動詳情的瀏覽紀錄、搜尋關鍵字（訪客以 cookie 雜湊識別）。這類資料量大、只會新增、不需要 JOIN，適合鍵值資料庫 |
| 鍵 | `log/<帶時區的時間>/<uuid>`，每筆紀錄一個鍵 |
| 值 | JSON，例如 `["view", event_id, visitor_hash]`；使用者 ID 先雜湊，不存明文 |
| 次要索引 | `index/day/YYYY-MM-DD` 日期桶，值為當天的紀錄鍵。查詢「過去 168 小時」最多只讀 8 個日期桶，不用掃描全部紀錄 |
| 用在哪裡 | 排行榜「近期熱門」、首頁推薦的「近期最熱門」、後台「近期熱門搜尋」與「分類參與情形」的瀏覽數 |
| 跨庫一致性 | DBM 與 SQLite 沒有跨庫交易，也沒有外鍵；查詢時排除已不存在的活動與無效帳號，DBM 損壞時分析頁顯示「暫時無法使用」，其他功能照常 |

### 為什麼關聯式資料放 SQLite、行為資料放 DBM

- 報名、組織、帳號需要外鍵、唯一鍵與交易保護名額，適合關聯式資料庫。
- 瀏覽與搜尋紀錄寫入頻繁、格式簡單、主要依時間讀取，放進 SQLite 會讓主資料庫快速膨脹，也會與報名交易搶寫入鎖。

## 臺大官方活動同步（真實資料）

- 來源：臺大活動報名系統（my.ntu.edu.tw）與校園公佈欄 RSS（ann.cc.ntu.edu.tw）。
- 伺服器啟動時在背景同步，之後定期更新；存在獨立的 `official-events.sqlite3`，不影響主資料庫的 schema 與交易。
- 同步失敗只會在終端機顯示警告，網站其他功能照常運作。
- 這部分可以回應老師「使用真實資料」的要求。
