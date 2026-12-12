-- P1: enforce the existing soft-delete policy even for direct SQL DELETE.
-- Draft is also retained: the existing editor can move a published event back to Draft.
CREATE TRIGGER IF NOT EXISTS account_preserve BEFORE DELETE ON user_account
BEGIN SELECT RAISE(ABORT,'帳號須以狀態停用，不可刪除'); END;
CREATE TRIGGER IF NOT EXISTS organization_preserve BEFORE DELETE ON organization
BEGIN SELECT RAISE(ABORT,'組織須以狀態封存，不可刪除'); END;
CREATE TRIGGER IF NOT EXISTS event_preserve BEFORE DELETE ON event
BEGIN SELECT RAISE(ABORT,'活動須以狀態封存，不可刪除'); END;
CREATE TRIGGER IF NOT EXISTS registration_preserve BEFORE DELETE ON registration
BEGIN SELECT RAISE(ABORT,'報名須以狀態取消，不可刪除'); END;
CREATE TRIGGER IF NOT EXISTS legacy_request_preserve BEFORE DELETE ON organization_request
BEGIN SELECT RAISE(ABORT,'舊申請紀錄不可刪除'); END;
