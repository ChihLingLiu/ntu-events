# 外鍵參照動作

所有 18 個 FK 的實際 DDL 均明訂 ON UPDATE RESTRICT。RESTRICT 保護歷史及被使用的字典值；CASCADE 僅清除當前關聯。Soft delete 不觸發 FK，後端另讀帳號與組織狀態。

| 子表.欄位 | 父表 | ON DELETE | ON UPDATE | 理由 |
|---|---|---|---|---|
| user_role.role_id | role | RESTRICT | RESTRICT | 保護歷史／仍被參照的資料 |
| user_role.user_id | user_account | CASCADE | RESTRICT | 只移除當前關聯，不刪歷史報名 |
| organization_member.user_id | user_account | CASCADE | RESTRICT | 只移除當前關聯，不刪歷史報名 |
| organization_member.organization_id | organization | CASCADE | RESTRICT | 只移除當前關聯，不刪歷史報名 |
| event.venue_id | venue | RESTRICT | RESTRICT | 保護歷史／仍被參照的資料 |
| event.organization_id | organization | RESTRICT | RESTRICT | 保護歷史／仍被參照的資料 |
| event.created_by | user_account | RESTRICT | RESTRICT | 保護歷史／仍被參照的資料 |
| event_category.category_id | category | RESTRICT | RESTRICT | 保護歷史／仍被參照的資料 |
| event_category.event_id | event | CASCADE | RESTRICT | 只移除當前關聯，不刪歷史報名 |
| registration.event_id | event | RESTRICT | RESTRICT | 保護歷史／仍被參照的資料 |
| registration.user_id | user_account | RESTRICT | RESTRICT | 保護歷史／仍被參照的資料 |
| favorite.event_id | event | CASCADE | RESTRICT | 只移除當前關聯，不刪歷史報名 |
| favorite.user_id | user_account | CASCADE | RESTRICT | 只移除當前關聯，不刪歷史報名 |

| event_host.event_id | event | CASCADE | RESTRICT | 主辦暱稱僅附屬該活動 |
| event_audience.event_id | event | CASCADE | RESTRICT | 報名資格僅附屬該活動 |
| organization_request.user_id | user_account | RESTRICT | 保留申請人的審核歷史 |
| organization_request.organization_id | organization | RESTRICT | 保留申請及授權目標 |
| organization_request.reviewed_by | user_account | RESTRICT | 保留審核者責任紀錄 |

驗證：`StorageTests.test_migration_preserves_backup_and_all_fk_actions` 對舊備份升級，逐列比對所有業務表、重複啟動、檢查 13 個 FK metadata，再依各實際動作建立隔離的父子表，實測父鍵 UPDATE 拒絕與 DELETE 的 CASCADE/RESTRICT。這驗證 DBMS 動作語意；複合業務 trigger 另由 HTTP 測試覆蓋，不宣稱逐一測完所有 trigger 組合。

2026-12-03：新增五個 FK 已於記憶體解析實際 DDL，連同舊 FK 共 18 個逐項以隔離父子表驗證 ON UPDATE／DELETE 語意；完整 schema 見 schema-reference.md。
