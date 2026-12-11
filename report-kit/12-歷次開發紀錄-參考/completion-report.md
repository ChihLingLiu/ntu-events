> 副本：原檔為 `docs/completion-report.md`，於 2026-12-11 複製；原檔未修改。這是當時的開發紀錄，描述的是那時候的系統狀態。

# 系統補齊與驗證（2026-12-01）

本輪依前一份 project-audit.md 補確定缺口，保留原生 JavaScript、Python、SQLite 與 DBM；沒有替換架構、修改 Proposal、commit、push、重置或遷移使用中的資料庫。原 repository 的所有未提交變更均保留，套用前逐檔確認內容雜湊未被其他工作改動。

## 需要修改的地方與已完成結果

| 原缺口 | 完成內容 | 程式位置 |
|---|---|---|
| 停權 API 缺前端操作 | Admin 帳號搜尋、狀態顯示、停權／停用／恢復，保留歷史並禁止修改自己的狀態；不回傳 password_hash | api.py:route、static/app.js:adminContent/submitted/clicked |
| DBM 故障導致整個管理後台失效 | SQL 報表及管理仍可用；未知瀏覽值為 null，畫面提示統計不可用 | api.py:admin_overview、static/app.js |
| 日期僅由 API 驗證 | 新增 6 張表共 12 個 INSERT/UPDATE 日期 triggers，拒絕非法日期、錯誤時間與非標準格式；包含取消時間 nullable 情況 | integrity.sql、db.py:init_db |
| 直接 SQL 能把封存活動改回 Draft | 新增封存 trigger，阻擋 Cancelled/Removed → Draft/Published | integrity.sql:event_archive_guard |
| 缺取消率、月份統計畫面 | 兩項實際 SQL 分析接入後台；排除 External，明示目前狀態及最後報名月份的口徑 | event_queries.py:reports、static/app.js |
| 同時請求可能在進入 DB 之前遭拒 | 共用 HTTP server subclass 將 accept backlog 設為 64；正式 server 與 HTTP 測試共用，沒有放寬容量斷言 | server.py、test_system.py、test_transport.py |

## 驗證結果

`python3 -m unittest discover -v`：**31 次測試執行，全部通過，41.085 秒**。其中 unittest discovery 會重複執行繼承／匯入的原五項案例；不是 31 種獨立情境（實際 21 種）。完整輸出見 [tests-completion.txt](tests-completion.txt)。

新增五項測試先觀察到缺功能或缺約束的失敗，再實作後通過。HTTP 併行測試初次有 TCP Connection reset；確認 Python 預設等候佇列為 5，32 個待接連線可重現該問題。改為 64 後突發連線及完整原搶位測試均通過；這是傳輸層處理，SQLite BEGIN IMMEDIATE／容量約束保持不變。

舊備份遷移逐列比對、外鍵、日期邊界、多人同步報名、取消對報名、容量修改對報名、活動取消對報名及 rollback 均在完整測試中執行。JavaScript `node --check`、Python compileall、git diff --check 亦通過。

瀏覽器實際確認：展示管理員登入、進入管理後台、新帳號管理頁、搜尋 student2 並取得正確帳號與狀態。停權／恢復的伺服器行為由自動測試驗證，未宣稱已在畫面逐一點過。雙獨立瀏覽器同時操作仍未人工驗證；多個獨立 HTTP clients 的真正同步請求已驗證。

獨立程式審查未發現重要缺陷；月份欄名已依意見改為「報名人次」。

## 資料庫更新與統計口徑

新增 triggers 是 additive、可重複初始化，與既有 schema 安裝處於同一交易。它不更改表結構、不增加 FK、不重寫舊列，因此原 13 個 FK matrix 仍有效。正常啟動會自動安裝；操作前仍建議停止服務並依 README 備份。沒有把已存在的不合法資料悄悄修掉；更新該列可能受新約束阻擋，需依真實業務資料判斷後修正。

取消率：每場內部活動，目前 Cancelled 的報名筆數／全部報名筆數，零分母回傳 0。取消後重新報名會改回 Confirmed，因此它不等於「歷來取消操作次數」。

月份：以 registered_at 前七碼分組，每個 user-event 最多一列。重新報名會更新 registered_at，故是最後一次報名月份的現況，不是歷史月份流量。避免把同一人跨場次的多筆紀錄說成唯一人數。

實際兩項查詢在 event_queries.py:reports；仍保留原本分類 CTE 預聚合，避免分類、收藏、報名 JOIN 乘開後重複計數。

## 仍應清楚揭露的限制

- DBM 行為分析仍掃描紀錄，未宣稱有二級索引或完成百萬筆效能測試。
- 瀏覽至報名的精確 cohort 轉換率及完整操作歷史尚未實作，不能用歷史報名總數除以近七天瀏覽人數替代。
- 公開活動來源需小組核對；此輪沒有重新抓取資料或把合成資料改標成真實。
- 課堂 localhost 系統仍非正式公開部署版本；多程序 session、TLS、流量限制等需另外設計。
- 正式書面報告、分工心得、影片、簡報及雙瀏覽器演練仍須小組準備。

## 建議下一批新增（尚未實作）

1. **REGISTRATION_HISTORY 報名狀態歷史**：每次報名、取消、重新報名記錄 registration_id、from_status、to_status、changed_at、actor_id，與主報名更新同一交易提交。能支援真正的取消次數、漏斗及歷史月份分析。優先度最高。
2. **ATTENDANCE 簽到紀錄**：registration_id 唯一鍵、checked_in_at、checked_in_by；只允許有效報名且有主辦權限者簽到。可分析到場率、缺席率，讓報名資料有後續業務用途。
3. **WAITLIST 候補**：event_id、user_id 唯一；排隊順序固定，釋出名額及遞補在同一交易內完成。適合展示更完整的併行控制，但必須先決定遞補通知及保留時間。
4. **視圖及資料品質檢查工具**：建立唯讀營運 views，產出非法時間、孤立行為 event_id、資料筆數及 FK 檢查報告；提升展示與交付可重現性。

先做好報名歷史與簽到，比再加裝飾性 UI 更能展示這門課的交易、完整性及分析能力。這些是後續設計建議，沒有在本輪任意改變既有報名業務規則。
