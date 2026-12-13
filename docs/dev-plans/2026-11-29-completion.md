# NTU Events 缺口補齊 Implementation Plan

Goal: 補齊稽核報告中的管理操作、容錯與資料庫保護，保留原技術架構及未提交修改。
Architecture: 原生 JavaScript → Python JSON API → SQLite／DBM。新增功能沿用原頁面及交易，不另建應用。
Spec: ../../project-audit.md 及使用者要求。

選擇：沿用 DBM 並補管理容錯；替換 MongoDB 會增加安裝與 migration 成本，不在此次進行。先補確定缺口；候補與簽到需新增業務規則，列為後續建議。

- [x] 新增失敗測試：Admin 帳號查詢不可洩漏 hash、NoSQL 故障仍可管理、SQL 日期與封存 guard、取消率與月份分析。
- [x] api.py / static/app.js：管理帳號列表與停權／恢復，行為統計失敗顯示提示，其他管理功能仍可用。
- [x] integrity.sql / db.py：日期格式與合法日曆驗證，Removed/Cancelled 禁止回 Draft/Published；新舊資料只阻擋未來無效寫入，不改舊資料。
- [x] event_queries.py / static/app.js：內部活動取消比例及每月報名統計，列出分母與現況快照限制。
- [x] 執行完整 HTTP、資料庫與 JS 驗證，更新文件，逐檔確認基準 hash 後套用原 repository。

Review Focus: 權限隔離；NoSQL 停機；歷史資料保留；非法日期；空資料及外部活動排除。
不 commit、不 push、不重置資料。既有先前修改須完整保留。

完成：獨立審查未發現重要缺陷；補連線佇列 64 與 32 個待接連線測試，先重現 reset，再驗證通過。月份報表名稱已改為報名人次。保留未提交變更。
