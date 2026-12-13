# Phase 1 Database Foundation Implementation Plan

**Goal:** 在既有系統上完成資料模型、完整性與安全版本升級；不實作 Phase 2 UI/API 流程。
**Architecture:** 保留 SQLite/DBM、Python API 與原生前端。Schema v4 保留 legacy organization_request，新增三種明確申請及 membership_history；organization 增加 Closing/Closed，member 增加 Active/Left/Removed。
**Tech Stack:** Python 3.10+ 標準函式庫、SQLite WAL、DBM。
**Spec:** NTU_EVENTS_DEVELOPMENT_PLAN.md Phase 1；DEVELOPMENT_PROGRESS.md Phase 0。

## 決策與界線

- 使用者已指定既有開發計畫並授權實作 Phase 1；沿目前工作目錄保留未提交成果，不建立只含舊 HEAD 的工作副本、不 commit/push。
- 不將舊混合申請猜測轉成新流程。舊端點維持過渡相容；新表沒有對外端點，Phase 2 再切換。舊資料原值保留，新寫入補日期／自審／拒絕理由 guards。
- 三張新申請表各具審核者／時間／拒絕理由／撤回時間；加入與升任共用 membership_application。名稱去重採 SQLite lower(trim(name))，不合併台/臺、Unicode 異體；舊衝突停止升級。
- organization 保留 Pending/Approved/Suspended 內碼，新增 Closing/Closed；不另存重複 lifecycle。
- membership 保留 composite PK，新 status default Active；移除改 Removed，再加入復用同列。history 保留 baseline、角色狀態前後、actor、時間與可選申請 FK；舊未知歷史不杜撰。
- 歷史由後端集中 mutation helper 與主異動同交易寫入；新 history append-only、member 禁止實刪。現有授權入口只做 schema 相容調整；最後負責人規則與完整生命週期服務仍屬 Phase 2。
- cancellation metadata 以 event_cancellation 附屬表預留，舊活動取消不偽造原因時間，Phase 3 接入。
- migration 對 v1/v2/v3 原子升到 v4；完整副本測試後保留自動啟動升級機制，本次不升級使用中的 data。未知版本／未標版本非空庫／資料衝突安全拒絕。

## Tasks

- [ ] 1. RED：新表與約束、未知版本拒絕、v1/v2/v3 保留原欄位、失敗 rollback、重複升級測試。
- [ ] 2. GREEN：schema v4、版本化 migration、舊備份格式相容、member 狀態讀寫及歷史 helper。
- [ ] 3. 驗證：新申請狀態／日期／唯一／自審、所有 FK、membership history、角色隔離、舊核心 API、真正 HTTP concurrency。
- [ ] 4. 文件：資料字典及正確 0..1 ER 基數、全表 normalization、完整 FK matrix、README 升級復原、進度交接。
- [ ] 5. 最終獨立審查及必要修正，確認實際 data／Proposal／原備份未改；停止 Phase 1。

## Review Focus

- migration 任一步失敗不得改舊資料／版本／自訂 schema objects；外鍵連線設定須恢復。
- 舊申請資料不可靠時不得假造歷史或清空；名稱衝突拒絕而非合併。
- inactive membership 不得因漏改 SQL 仍可管理／報名限定活動。
- 新表 status/NULL/date CHECK 不得因 SQLite NULL 三值邏輯繞過。
- 備份驗證須依來源版本，既能還原 v1，又拒絕未支援未來版本。

## Ledger

- 2026-12-03：原程式與文件複製至 /tmp/ntu-phase1-baseline 作增量比對；Phase 0 已有 46 獨立方法基線。Phase 1 不重啟使用中服務。
