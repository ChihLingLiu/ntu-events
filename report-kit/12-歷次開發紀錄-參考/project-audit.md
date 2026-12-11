> 副本：原檔為 `docs/project-audit.md`，於 2026-12-11 複製；原檔未修改。這是當時的開發紀錄，描述的是那時候的系統狀態。

# NTU Events 稽核與修正（2026-11-28）

2026-12-03 更新：組織申請、主辦暱稱與成員限定活動已實作；目前 14 張表／18 個 FK。最新測試與限制見 [organization-workflow.md](organization-workflow.md)，以下保留原稽查階段證據。

後續更新：前後端補齊見 [completion-report.md](completion-report.md)，資料驗證、備份與重啟保護及最新完整測試見 [database-reliability.md](database-reliability.md)。以下保留原稽查階段證據；先前 HTTP 執行限制已於後續完整測試解除。

> 本文保留第一輪稽核紀錄。後續修正及最新驗證請見 [2026-12-01 完成報告](completion-report.md)，其中已補齊帳號管理畫面、日期／封存約束與 HTTP 重跑。

## 範圍與證據

基準 commit `4aea4e6`，原 repository 初始 `git status --short` 為空。已讀完整貼文、DB115-1_project.pdf（尤其第 3–6 頁）及 NTU_Events_Project_Proposal.pdf（尤其第 3、7–12 頁）。不修改 Proposal、不 push、不重置任何既有資料。測試在臨時 SQLite／DBM 目錄進行。原專案沒有 data/；不啟動其正式資料目錄。沿用 Python 標準函式庫、HTTP server、原生 JavaScript、SQLite WAL 與獨立 DBM。

## 發現、優先順序與修正

| 優先 | 發現及位置 | 處理 |
|---|---|---|
| P0 | schema.sql 全部 13 個 FK 缺明確 ON UPDATE | 明訂 RESTRICT；migrations.py 交易式重建舊表；逐列比對舊備份 |
| P0 | analytics._recent 僅下界，未來紀錄進榜；api.Events 同樣未限制收藏上界 | 兩庫使用同一查詢時間窗、排除未來值，邊界測試 |
| P0 | api.Events.recent_views 直接讀 DBM，故障會阻斷無關報名 | 非排行榜回傳 unavailable/null；熱門榜 503，交易不受統計故障阻斷 |
| P0 | schema.sql 更新 event_category 能繞過最後有效分類保護 | 新增 UPDATE guard，保留既有 DELETE／分類停用 guards |
| P0 | registration trigger 未強制 Active 帳號 | 新增 INSERT/UPDATE guards；API admin 帳號狀態管理保留歷史 |
| P0 | api.dispatch 已有 BEGIN IMMEDIATE，並非缺少併行保護 | 保留正確交易策略，補多客戶端與容量／狀態競爭測試，未改成無效 SELECT FOR UPDATE |
| P1 | 分析功能已有分類、組織、容量、個人、NoSQL 搜尋／熱門 | 整理實際 SQL、指令及營運用途；不製造假轉換率 |
| P1 | seed 與兩庫備份原已存在 | 驗證舊快照保留全部列及新 seed 超過萬筆，沿用現有資料 |
| P2 | 排行榜時間及權重散落 | settings.py 集中設定，保留既有明確權重 1，允許設定 3 |
| P2 | 原本僅 5 項整合測試 | 擴充為 15 項獨立案例（含原 5 項），真正同步 HTTP 請求 |
| P2 | 缺 FK matrix、正規化依據、查詢與當次效能證據 | 新增六份 docs，README 補 migration／測試／限制 |
| P3 | UI 視覺與非必要功能 | 未重構介面；管理帳號狀態目前以 API 操作 |

## 與 Proposal／貼文的差異

- 原 Proposal 沒有行為表；現有程式已有獨立 DBM view/search 日誌。此次保留此 NoSQL，補完整定義與錯誤處理，不替換成 MongoDB。
- Proposal 第 3、10 頁寫截止不晚於開始；貼文說應早於開始。此處以原始規格保留等號，文件明示。
- 現有 README 明確定義瀏覽＋收藏與 7 個曆日，故貼文「尚未明確定義才預設 3 倍」不適用；改成可設定而不擅自改既有分數。
- SQL 用 SQLite INTEGER/TEXT 對應 Proposal bigint/timestamp；API 統一臺北時間，資料庫尚未全面驗證日期字串格式。
- DBM 格式為鍵值 log，不是 MongoDB collection；明確對應 ID、時間、event_id、visitor hash，不宣稱具有 MongoDB 原生索引。

## 15 項老師要求的最終符合度

PASS 代表本次有程式與測試證據；PARTIAL 表示有功能但仍有限制；NOT VERIFIED 不表示通過。

| # | 要求 | 結果 | 證據／限制 |
|---|---|---|---|
| 1 | Frontend、Backend、Database | PASS | static/、server.py、db.py、analytics.py；HTTP 整合測試 |
| 2 | client-server／API 分離 | PASS | static/app.js 呼叫 JSON API，瀏覽器不直連 DB |
| 3 | 同一前端依角色提供功能 | PASS | static/app.js、api.require_admin／can_manage；後端權限測試 |
| 4 | 關聯式與 NoSQL | PASS | SQLite＋非 SQLite DBM，真實儲存及去重分析 |
| 5 | 至少十張表 | PASS | schema.sql 11 張業務表 |
| 6 | 一張表上萬筆 | PASS | registration 14,346 筆，seed 與舊備份均驗證 |
| 7 | 真實或合理資料 | PARTIAL | DATA.md 區分 3 筆公開來源與合成資料；來源本次未重驗 |
| 8 | 正規化與完整性 | PARTIAL | database-design.md 明列候選鍵／FD 假設；後續 integrity.sql 已加入日期格式／日曆約束，舊資料未自動清理，完整業務相依仍需小組確認 |
| 9 | 完整 FK actions | PASS | referential-actions.md；13 個 FK metadata 與動作測試 |
| 10 | Index 與可重現測試 | PASS | benchmark.py、performance-benchmark.md，含不同 SQL 寫法；大規模尚未驗證 |
| 11 | 交易與併行控制 | PASS | dispatch BEGIN IMMEDIATE、DB triggers、多使用者同步測試 |
| 12 | 兩前端同步展示 | PARTIAL | 多 HTTP clients 已驗證，UI 8 秒刷新與操作步驟存在；雙瀏覽器人工演練未執行 |
| 13 | 五項業務 SQL | PASS | sql-analysis.md 五項操作與實作位置 |
| 14 | 五項分析含 NoSQL | PASS | 四種 SQL 報表＋DBM 熱門及搜尋；沒有宣稱未實作的 cohort 轉換率 |
| 15 | 兩庫備份與 README | PASS | 原 demo-backup.zip 可還原並升級；backup.py 與 README 說明完整 |

## 實際測試與效能

執行 `python3 -m unittest test_audit.AuditTests test_audit.StorageTests -v`，最終結果見 tests-result.txt。包含原 5 項 HTTP 整合、新增 8 項 API 回歸及 2 項儲存測試。程式語法亦經 compileall 驗證。測試中的真實併行含 6 clients × 5 回合，另有同帳號、取消、容量及狀態競爭。

舊備份 migration 測試逐列比對全部 11 張業務表，保留 14,346 筆報名與 9,509 筆收藏，重複初始化不重複 seed。SQLite ANALYZE 統計會重建，非業務資料遺失。測試最初曾因本機 socket 權限及測試 fixture／URL 編碼問題失敗，調整執行權限與隔離 fixture 後重新驗證，未把失敗當通過。

效能：100 次報名 count 中位數 42.847 → 0.865 ms；相關子查詢 0.580 ms、預聚合 1.215 ms，結果相同。環境、暖機／計時輪次及計畫見 performance-benchmark.md。這不是公開部署吞吐量或百萬筆 benchmark。

## 尚未完成／無法驗證

- 真正雙瀏覽器的視覺與同步演練、公開部署、Windows 多程序：NOT VERIFIED。
- 行為大資料量二級索引、寫入成本、百萬筆效能：NOT VERIFIED；目前 DBM 掃描適用小型展示資料。
- 精確的瀏覽至報名 cohort 轉換率及完整報名狀態歷史未新增；目前至少五項分析已滿足課程要求。
- NoSQL 原始 page views 可能含詳情重試；unique 排行不重複計數。匿名 cookie 與登入身分無法跨裝置合併。
- 日期 TEXT 的完整格式約束、非 API 管道的所有狀態轉換與業務規則尚未全部提升為 DB 約束；直接 SQL 寫入須受控。
- 正式 20 頁報告、更新後 ER/schema 圖整合、分工心得、10–15 分鐘影片、摘要／截圖／簡報不在本次程式修改交付內，須由小組完成；未修改已交 Proposal。

## 建議期末展示

先展示學生搜尋／收藏／報名、主辦者發布與 Admin 下架；再用兩個登入狀態搶最後一席並查資料庫驗證。接著示範相同訪客兩次瀏覽只增加一次 unique、切換排行、展示 FK matrix／實際約束，最後執行 benchmark 解釋索引計畫與 SQLite 寫入鎖的取捨。使用新資料目錄或還原到新目錄，避免展示重置既有資料。

## 最後驗證與交付狀態

修改已套用到原 repository；套用前對每個原檔核對 SHA-256，沒有覆蓋他人新變更。保留未提交狀態，未 commit、push 或操作遠端。原 demo-backup.zip 及兩份 PDF 未修改，原資料庫未啟動／遷移。

15 項測試全數通過後，另調整詳情瀏覽記錄後的統計上下界一致性。最終版本新增驗證：8 項直接 dispatch 回歸、2 項儲存測試通過；Python 語法、前端 JavaScript 語法及 diff 空白檢查通過。最終 HTTP 重跑遭自動核准系統因服務額度不足阻擋，未執行；先前的 HTTP 成功結果與後續直接呼叫測試分開記錄於 tests-result.txt。雙瀏覽器人工演練仍 NOT VERIFIED。

安全檢查：密碼為 PBKDF2-SHA256、600,000 iterations、每人隨機 salt，使用 constant-time 比較。SQL 資料值綁定參數，動態欄位由固定程式清單產生；HTML 使用 escapeHTML，外部連結限 HTTP/HTTPS。回傳使用者 profile 不含 password_hash，名單與 email 限授權者。變更帳號角色／狀態由後端驗證，不信任 payload 的 user_id。既有示範密碼刻意公開於 README，不是正式秘密；未發現外部資料庫密碼或私鑰設定。登入 session 在記憶體，Cookie 未設 Secure，僅適用目前 localhost HTTP 展示；公開部署尚未驗證。

修改／新增檔案：

- README.md：升級、設定、測試及文件入口。
- analytics.py、settings.py：時間邊界、集中排行政策。
- api.py、event_queries.py：故障處理、統計一致性、帳號狀態管理。
- schema.sql、migrations.py、db.py：13 個 FK 動作、增補 guards、保留資料遷移。
- static/app.js：呈現實際排行天數與權重。
- test_audit.py：新增回歸、併行、遷移及時間邊界測試。
- benchmark.py：比較等價查詢寫法及執行計畫。
- docs/project-audit.md、database-design.md、referential-actions.md、sql-analysis.md、concurrency-control.md、performance-benchmark.md、tests-result.txt：需求符合度、設計、證據與限制。
