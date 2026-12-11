> 副本：原檔為 `docs/database-reliability.md`，於 2026-12-11 複製；原檔未修改。

# 資料可靠性與課程知識對照（2026-12-01）

本輪依專案 SKILL.md 繼續檢查資料完整性與可還原性。保留 Python、SQLite、DBM 與原生 JavaScript 架構；沒有修改已繳交 Proposal、使用中的資料或原始 demo-backup.zip。前一輪前後端功能與測試見 [完成報告](completion-report.md)，老師 15 項要求見 [稽查報告](project-audit.md)。

## 已修正的實際問題

| 優先級 | 問題與影響 | 修正及程式位置 |
|---|---|---|
| P0 | DBM 中的錯誤 JSON 結構、無時區時間或非法 event_id 會讓 Python 統計錯誤穿透 SQLite 函式，連報名也失敗 | analytics.decode_record／validate_log 統一驗證，轉為 API 已處理的統計不可用錯誤；原紀錄保留 |
| P0 | 缺少 DBM 時，統計或備份會默默建立空資料庫 | 讀寫既有行為紀錄及匯出一律使用 create=False；缺檔明確失敗 |
| P0 | 重新啟動替遺失的 DBM 自動製造示範瀏覽，掩蓋歷史遺失 | db.init_db 回傳首次 seed 狀態；server.initialize 僅首次允許自動初始化，其餘顯示警告並維持 SQL 功能 |
| P0 | 無效行為備份可能匯入部分資料 | analytics.import_log 在開啟目的資料庫前完整驗證；backup.restore 於暫存目錄完成兩庫驗證後才安裝 |
| P0 | 空白或不完整的 SQLite 仍能通過檔案完整性檢查，備份成功卻無法正常還原 | backup.validate_sql 供 save／restore 共用，檢查 integrity_check、foreign_key_check，以及 schema.sql 定義的全部必要表與欄位 |
| P1 | 手寫資料字典與實作容易不同步 | schema_docs.py 從實際 DDL 建立記憶體 DB，產生 ER 圖、全欄位字典、13 個 FK、索引、CHECK 與 triggers；附 DDL 雜湊 |

沒有新增業務表或修改 FK；原本 11 張表及 [Referential Action Matrix](referential-actions.md) 保持有效。行為資料實體格式保持相容，新舊備份皆可驗證。版本標記缺失、未知紀錄種類、非法訪客雜湊、bool／非正整數 ID 會遭拒絕；不因「看得懂部分資料」而顯示不完整排行。

## 知識、功能與證據

| Knowledge | Feature | Code Location | Status | Evidence |
|---|---|---|---|---|
| ER、M:N、資料字典 | 活動分類、成員、報名 | schema.sql、schema_docs.py | Implemented and Verified | 在記憶體執行實際 DDL 產生 [schema-reference.md](schema-reference.md)；測試建立 11 表 |
| PK、FK、UNIQUE、CHECK、Referential Actions | 去重、歷史保留、容量與狀態限制 | schema.sql、integrity.sql、migrations.py | Implemented and Verified | StorageTests 的 13 FK 動作及舊備份逐列遷移；CompletionTests 日期／封存限制 |
| FD、候選鍵、正規化 | 關係與多值屬性拆分 | database-design.md、schema.sql | Partially Implemented | 文件依業務假設分析；未用少量樣本宣稱證明所有 FD／MVD |
| ACID、Locking、Rollback | 報名、取消、容量修改 | api.dispatch、api.Events、schema.sql | Implemented and Verified | test_audit.py 同步多客戶端、重複報名、容量／取消競爭與中途失敗 rollback |
| JOIN、CTE、Aggregation | 分類與主辦單位表現、取消率、月份 | event_queries.py:reports | Implemented and Verified | test_completion.py:test_reports_reconcile；sql-analysis.md 可重現查詢 |
| NoSQL、COUNT DISTINCT 語意 | 真正詳情瀏覽、近期排行 | analytics.py、api.py、event_queries.py | Implemented and Verified | 去重、區間邊界、未來紀錄排除、活動狀態及故障測試 |
| Domain Integrity、故障隔離 | 壞行為資料不阻斷核心報名 | analytics.decode_record、api.Events | Implemented and Verified | test_behavior_integrity.py 以真實 SQLite／DBM 注入壞資料，確認報名正常、排行 503 |
| Backup／Recovery | 兩庫可攜備份與安全還原 | backup.py、analytics.import_log | Implemented and Verified | 正常 roundtrip 完整比較 DBM、核對 14,346 筆報名；無效匯入／缺庫拒絕 |
| Index、EXPLAIN、SQL 改寫 | 報名計數查詢 | benchmark.py | Implemented and Verified | 既有 [效能實測](performance-benchmark.md)；本輪未重跑、未宣稱驗證器帶來加速 |
| RBAC、參數化 SQL、Hashing | 登入、組織隔離、帳號管理 | api.py、db.py、static/app.js | Implemented and Verified | HTTP 權限／停用與資料保留測試；不等同正式網路安全認證 |
| 大規模 OLAP、快取、分散式交易 | 未有本輪具體需求 | — | Not Applicable | 保持現有規模；不為技術數量增加第二套分析引擎 |

## 代表性技術決策

### 行為資料驗證與故障隔離

- **Feature／Requirement**：近期熱門排行榜需要可信的唯一訪客數，報名不能因分析資料故障失敗。
- **Problem**：DBM 無欄位約束；讀入 list、null 或無時區時間會在計算時出錯。
- **Database Concept**：Domain Integrity、OLTP 與分析工作分離、跨資料庫一致性限制。
- **Implementation**：analytics.decode_record 在讀取／匯入共用格式規則；錯誤交由 API 既有 unavailable 流程回報。公開排行仍透過 SQL 活動狀態過濾，孤立 ID 不上榜。
- **Rationale**：集中規則可避免備份能匯入但排行不能計算，並維持現有儲存格式。
- **Alternative**：略過壞紀錄繼續計算；或直接換成 MongoDB。
- **Trade-off**：任一壞紀錄會讓統計暫停，需人工還原／查核；換取不默默低估分數。掃描與驗證仍為 O(N)，沒有二級索引加速。
- **Validation／Result**：在臨時資料中注入錯誤結構與時間，驗證報名仍 Confirmed、排行榜 503、紀錄未刪除；完整結果見下節。

### 備份驗證與初始化邊界

- **Feature／Requirement**：交付的備份應能還原兩個資料庫，不能將資料遺失偽裝成正常空值。
- **Problem**：SQLite 檔案完整不代表包含應用 schema；DBM 自動建立／seed 會掩蓋遺失。
- **Database Concept**：Backup／Recovery、Schema Validation、跨庫非原子性。
- **Implementation**：save／restore 共用 SQL 驗證；匯入前驗證全部行為紀錄；還原只安裝已驗證的暫存目錄。自動 seed 僅允許首次建立 SQL；缺失既有 DBM 只警告。
- **Rationale**：沿用現有備份格式，容許 v1 備份再遷移，不要求 FK 動作已是 v2。
- **Alternative**：啟動時一律補造示範資料，或直接覆蓋現有目錄還原。
- **Trade-off**：首次初始化若在 SQL／DBM 之間中斷，須明確決定補建示範資料或從備份還原。必要表／欄位檢查不等於驗證所有舊列的業務語意，也不是跨庫原子快照。
- **Validation／Result**：缺庫、缺欄位、損壞匯入、重啟後不補造及正常 roundtrip 均由 test_behavior_integrity.py 驗證；原 demo 備份亦在 StorageTests 還原遷移。

若只執行過 `python3 db.py` 或首次初始化中斷，且確認無真實瀏覽歷史需保留，可執行 `python3 server.py --init-demo-behavior`。這會建立示範紀錄，不是恢復原始歷史；非空且缺版本的 DBM 仍拒絕補寫。正式資料缺失應先保留現場，再將完整備份還原到新目錄比對。需要跨庫同一時間點的備份，仍須先停止服務。

## 測試與未驗證事項

本輪新增測試全部使用臨時目錄。先觀察壞紀錄、缺庫、重啟補造、缺 schema 的失敗，再修正程式；沒有清空使用中的資料。最終完整執行結果記錄於 [tests-reliability.txt](tests-reliability.txt)。

`python3 -m unittest discover -v` 實際結果：**40 次測試執行全部通過，52.120 秒**。包含本輪 9 個新測試方法；既有測試匯入／繼承導致 10 次重複執行，因此總計 30 個獨立方法，不能宣稱 40 種獨立情境。測試包含真正平行 HTTP 報名、權限、日期約束、FK 遷移與兩庫備份還原。

本輪修改／新增檔案：analytics.py、backup.py、db.py、server.py、test_behavior_integrity.py、test_audit.py（合法版本標記 fixture）、schema_docs.py、README.md、DATA.md、docs/database-design.md、docs/project-audit.md、docs/database-reliability.md、docs/schema-reference.md、docs/tests-reliability.txt、docs/superpowers/plans/2026-12-01-data-reliability.md。其他既有未提交修改保留。

語法、前端 JavaScript 語法與 git diff 空白檢查已執行。資料字典生成只使用記憶體資料庫；未對使用中的 schema 執行變更。ER 圖已生成 Mermaid 原始碼，尚未逐一人工確認圖形渲染。

本輪沒有宣稱重新完成雙瀏覽器人工展示、大量 DBM 效能測試、公開資料來源查核或正式部署。先前 SQL 效能數據維持原日期與環境。報名歷史、簽到、候補、精確 cohort 轉換率仍是尚未實作的後續功能。

## 下一步與期末展示

1. 先以首頁搜尋、收藏、報名、管理後台串接完整操作，再以兩個獨立登入視窗搶最後一席；對照自動 HTTP 併行測試與最終 DB 人數。
2. 展示 schema-reference.md 與 13 FK Matrix，說明取消採狀態保存歷史，實體刪除由 FK 約束。
3. 在獨立展示目錄模擬 NoSQL 不可用，確認 SQL 管理與報名可繼續，排行明確顯示不可用；不要對真實資料目錄做破壞示範。
4. 以 backup.py 備份後還原到新目錄，核對兩庫資料；說明跨庫一致快照必須停服。
5. 後續優先考慮 REGISTRATION_HISTORY：在既有報名交易內記錄每次狀態轉換，讓取消率與月份報表能分析歷史事件。其次是 ATTENDANCE 簽到與資料品質報告；候補需先決定遞補規則。這些建議未擅自加入本輪業務流程。
