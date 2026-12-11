> 副本：原檔為 `docs/referential-actions.md`，於 2026-12-11 複製；原檔未修改。

# 外鍵參照動作（P1 / schema v5）

依目前 DDL 實際讀取 SQLite metadata，19 張業務表共有 34 個 FK 約束（含 1 個複合 FK，共 35 個 FK 欄位）。所有 ON UPDATE 均為 RESTRICT。FK 動作與業務 trigger 是不同層級；CASCADE 只用於附屬或可拋棄的關聯，不用於報名及申請歷史。

| 子表與欄位 | 父表與欄位 | ON DELETE | ON UPDATE | 理由 |
|---|---|---|---|---|
| event(venue_id) | venue(venue_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| event(organization_id) | organization(organization_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| event(created_by) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| event_audience(event_id) | event(event_id) | CASCADE | RESTRICT | 清除附屬關聯；不刪除業務歷史 |
| event_cancellation(cancelled_by) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| event_cancellation(event_id) | event(event_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| event_category(category_id) | category(category_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| event_category(event_id) | event(event_id) | CASCADE | RESTRICT | 清除附屬關聯；不刪除業務歷史 |
| event_host(event_id) | event(event_id) | CASCADE | RESTRICT | 清除附屬關聯；不刪除業務歷史 |
| favorite(event_id) | event(event_id) | CASCADE | RESTRICT | 清除附屬關聯；不刪除業務歷史 |
| favorite(user_id) | user_account(user_id) | CASCADE | RESTRICT | 清除附屬關聯；不刪除業務歷史 |
| membership_application(reviewed_by) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| membership_application(organization_id) | organization(organization_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| membership_application(user_id) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| membership_history(organization_id, user_id) | organization_member(organization_id, user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| membership_history(legacy_request_id) | organization_request(request_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| membership_history(organization_application_id) | organization_application(application_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| membership_history(membership_application_id) | membership_application(application_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| membership_history(actor_id) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_application(reviewed_by) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_application(organization_id) | organization(organization_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_application(user_id) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_closure_request(reviewed_by) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_closure_request(organization_id) | organization(organization_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_closure_request(user_id) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_member(user_id) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_member(organization_id) | organization(organization_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_request(reviewed_by) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_request(organization_id) | organization(organization_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| organization_request(user_id) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| registration(event_id) | event(event_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| registration(user_id) | user_account(user_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| user_role(role_id) | role(role_id) | RESTRICT | RESTRICT | 保留歷史或仍被參照的資料 |
| user_role(user_id) | user_account(user_id) | CASCADE | RESTRICT | 清除附屬關聯；不刪除業務歷史 |

## 刪除與封存策略

- 帳號、組織、所有活動、報名與舊申請：v5 新增 BEFORE DELETE guards；維持狀態轉換。活動含 Draft，因既有編輯器可能將已發布活動暫時或持續改回 Draft，無可靠的曾發布標記，保守保留資料。帳號與組織的物理刪除也不開放。
- 成員關係保留同一複合 PK，離開／移除更新 status，重新加入復用原列；歷史 append-only。三類新申請及取消活動的附屬歷史不可刪除。
- user_role、event_category、event_host、event_audience、favorite 等附屬關聯維持原 CASCADE 定義；收藏可直接取消而刪除該關聯。核心父表的 DELETE guards 仍優先限制父表實刪。
- 應用連線啟用 foreign_keys 與 recursive_triggers，後者使 INSERT OR REPLACE 的隱含刪除也觸發 guards。外部 SQLite 工具也應啟用這兩項；可修改 DB 檔案或停用 guards 的 DBA 不屬應用授權邊界。
- soft delete 不會觸發 FK；組織關閉後權限、生效中 Manager 與申請原子性屬 P2；活動狀態、報名資格的完整流程屬 P3。本階段不改寫工作流程。

## 驗證方式

`test_phase1.Phase1IntegrityTests.test_every_foreign_key_action` 對 canonical DDL 的 34 個 FK 約束逐項讀取 metadata，再用隔離父子表執行 UPDATE/DELETE 語意測試。它不是逐一執行全部業務 trigger 的證明；另以真實 schema 的歷史保留測試、Migration 逐列比對、HTTP/API 回歸補足。完整欄位、基數、CHECK、索引與 DDL 見 [schema-reference.md](schema-reference.md)。
