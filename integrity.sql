-- Canonical Taipei local timestamps. Additive guards: existing rows are not rewritten.
CREATE TRIGGER IF NOT EXISTS user_account_dates_insert BEFORE INSERT ON user_account
WHEN (NEW.created_at IS NOT NULL AND (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS user_account_dates_update BEFORE UPDATE ON user_account
WHEN (NEW.created_at IS NOT NULL AND (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS organization_dates_insert BEFORE INSERT ON organization
WHEN (NEW.created_at IS NOT NULL AND (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS organization_dates_update BEFORE UPDATE ON organization
WHEN (NEW.created_at IS NOT NULL AND (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS organization_member_dates_insert BEFORE INSERT ON organization_member
WHEN (NEW.joined_at IS NOT NULL AND (length(NEW.joined_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.joined_at,'+0 seconds') IS NOT NEW.joined_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS organization_member_dates_update BEFORE UPDATE ON organization_member
WHEN (NEW.joined_at IS NOT NULL AND (length(NEW.joined_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.joined_at,'+0 seconds') IS NOT NEW.joined_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS event_dates_insert BEFORE INSERT ON event
WHEN (NEW.start_time IS NOT NULL AND (length(NEW.start_time)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.start_time,'+0 seconds') IS NOT NEW.start_time)) OR (NEW.end_time IS NOT NULL AND (length(NEW.end_time)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.end_time,'+0 seconds') IS NOT NEW.end_time)) OR (NEW.registration_start IS NOT NULL AND (length(NEW.registration_start)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.registration_start,'+0 seconds') IS NOT NEW.registration_start)) OR (NEW.registration_end IS NOT NULL AND (length(NEW.registration_end)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.registration_end,'+0 seconds') IS NOT NEW.registration_end)) OR (NEW.created_at IS NOT NULL AND (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS event_dates_update BEFORE UPDATE ON event
WHEN (NEW.start_time IS NOT NULL AND (length(NEW.start_time)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.start_time,'+0 seconds') IS NOT NEW.start_time)) OR (NEW.end_time IS NOT NULL AND (length(NEW.end_time)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.end_time,'+0 seconds') IS NOT NEW.end_time)) OR (NEW.registration_start IS NOT NULL AND (length(NEW.registration_start)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.registration_start,'+0 seconds') IS NOT NEW.registration_start)) OR (NEW.registration_end IS NOT NULL AND (length(NEW.registration_end)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.registration_end,'+0 seconds') IS NOT NEW.registration_end)) OR (NEW.created_at IS NOT NULL AND (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS registration_dates_insert BEFORE INSERT ON registration
WHEN (NEW.registered_at IS NOT NULL AND (length(NEW.registered_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.registered_at,'+0 seconds') IS NOT NEW.registered_at)) OR (NEW.cancelled_at IS NOT NULL AND (length(NEW.cancelled_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.cancelled_at,'+0 seconds') IS NOT NEW.cancelled_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS registration_dates_update BEFORE UPDATE ON registration
WHEN (NEW.registered_at IS NOT NULL AND (length(NEW.registered_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.registered_at,'+0 seconds') IS NOT NEW.registered_at)) OR (NEW.cancelled_at IS NOT NULL AND (length(NEW.cancelled_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.cancelled_at,'+0 seconds') IS NOT NEW.cancelled_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS favorite_dates_insert BEFORE INSERT ON favorite
WHEN (NEW.created_at IS NOT NULL AND (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS favorite_dates_update BEFORE UPDATE ON favorite
WHEN (NEW.created_at IS NOT NULL AND (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)) BEGIN SELECT RAISE(ABORT,'日期須為合法的臺北時間 YYYY-MM-DDTHH:MM:SS'); END;
CREATE TRIGGER IF NOT EXISTS event_archive_guard BEFORE UPDATE OF status ON event
WHEN OLD.status IN ('Cancelled','Removed') AND NEW.status IN ('Draft','Published')
BEGIN SELECT RAISE(ABORT,'已封存活動不可重新開放'); END;

-- Additive protection: preserve historical self-registrations, allow cancellation.
CREATE TRIGGER IF NOT EXISTS registration_creator_insert BEFORE INSERT ON registration
WHEN NEW.status='Confirmed' AND EXISTS (
 SELECT 1 FROM event WHERE event_id=NEW.event_id AND created_by=NEW.user_id)
BEGIN SELECT RAISE(ABORT,'無法報名自己建立的活動'); END;
CREATE TRIGGER IF NOT EXISTS registration_creator_update BEFORE UPDATE ON registration
WHEN NEW.status='Confirmed' AND EXISTS (
 SELECT 1 FROM event WHERE event_id=NEW.event_id AND created_by=NEW.user_id)
BEGIN SELECT RAISE(ABORT,'無法報名自己建立的活動'); END;
CREATE TRIGGER IF NOT EXISTS audience_valid_insert BEFORE INSERT ON event_audience BEGIN
 SELECT RAISE(ABORT,'限定成員活動須由組織主辦並使用站內報名') WHERE NOT EXISTS (
 SELECT 1 FROM event WHERE event_id=NEW.event_id AND organization_id IS NOT NULL AND registration_type='Internal');
 SELECT RAISE(ABORT,'已有非組織成員報名，不可改為限定成員') WHERE EXISTS (
 SELECT 1 FROM registration r JOIN event e USING(event_id) WHERE r.event_id=NEW.event_id AND r.status='Confirmed'
 AND NOT EXISTS(SELECT 1 FROM organization_member m WHERE m.organization_id=e.organization_id AND m.user_id=r.user_id AND m.status='Active'));
END;
CREATE TRIGGER IF NOT EXISTS audience_event_update BEFORE UPDATE ON event
WHEN EXISTS(SELECT 1 FROM event_audience WHERE event_id=NEW.event_id)
 AND (NEW.organization_id IS NULL OR NEW.organization_id IS NOT OLD.organization_id OR NEW.registration_type<>'Internal')
BEGIN SELECT RAISE(ABORT,'限定成員活動須保留組織與站內報名'); END;
CREATE TRIGGER IF NOT EXISTS registration_audience_insert BEFORE INSERT ON registration
WHEN NEW.status='Confirmed' AND EXISTS(SELECT 1 FROM event_audience WHERE event_id=NEW.event_id) BEGIN
 SELECT RAISE(ABORT,'你不屬於此組織，無法報名') WHERE NOT EXISTS (
 SELECT 1 FROM event e JOIN organization o USING(organization_id) JOIN organization_member m USING(organization_id)
 WHERE e.event_id=NEW.event_id AND o.status='Approved' AND m.user_id=NEW.user_id AND m.status='Active');
END;
CREATE TRIGGER IF NOT EXISTS registration_audience_update BEFORE UPDATE ON registration
WHEN NEW.status='Confirmed' AND EXISTS(SELECT 1 FROM event_audience WHERE event_id=NEW.event_id) BEGIN
 SELECT RAISE(ABORT,'你不屬於此組織，無法報名') WHERE NOT EXISTS (
 SELECT 1 FROM event e JOIN organization o USING(organization_id) JOIN organization_member m USING(organization_id)
 WHERE e.event_id=NEW.event_id AND o.status='Approved' AND m.user_id=NEW.user_id AND m.status='Active');
END;

CREATE TRIGGER IF NOT EXISTS audience_identity_update BEFORE UPDATE ON event_audience
BEGIN SELECT RAISE(ABORT,'活動報名資格不可移轉至其他活動'); END;

CREATE TRIGGER IF NOT EXISTS organization_request_dates_insert BEFORE INSERT ON organization_request
WHEN (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)
 OR (NEW.reviewed_at IS NOT NULL AND (length(NEW.reviewed_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.reviewed_at,'+0 seconds') IS NOT NEW.reviewed_at))
BEGIN SELECT RAISE(ABORT,'申請日期格式不正確'); END;
CREATE TRIGGER IF NOT EXISTS organization_request_review_insert BEFORE INSERT ON organization_request
WHEN NEW.reviewed_by=NEW.user_id OR (NEW.status='Rejected' AND length(trim(NEW.review_note))=0)
BEGIN SELECT RAISE(ABORT,'不得自行審核；拒絕時必須提供原因'); END;

CREATE TRIGGER IF NOT EXISTS organization_request_dates_update BEFORE UPDATE ON organization_request
WHEN (length(NEW.created_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.created_at,'+0 seconds') IS NOT NEW.created_at)
 OR (NEW.reviewed_at IS NOT NULL AND (length(NEW.reviewed_at)<>19 OR strftime('%Y-%m-%dT%H:%M:%S',NEW.reviewed_at,'+0 seconds') IS NOT NEW.reviewed_at))
BEGIN SELECT RAISE(ABORT,'申請日期格式不正確'); END;
CREATE TRIGGER IF NOT EXISTS organization_request_review_update BEFORE UPDATE ON organization_request
WHEN NEW.reviewed_by=NEW.user_id OR (NEW.status='Rejected' AND length(trim(NEW.review_note))=0)
BEGIN SELECT RAISE(ABORT,'不得自行審核；拒絕時必須提供原因'); END;

CREATE TRIGGER IF NOT EXISTS membership_preserve BEFORE DELETE ON organization_member
BEGIN SELECT RAISE(ABORT,'成員關係須以狀態保留歷史'); END;
CREATE TRIGGER IF NOT EXISTS membership_identity BEFORE UPDATE OF organization_id,user_id ON organization_member
WHEN NEW.organization_id<>OLD.organization_id OR NEW.user_id<>OLD.user_id
BEGIN SELECT RAISE(ABORT,'成員關係識別不可變更'); END;
CREATE TRIGGER IF NOT EXISTS membership_history_no_update BEFORE UPDATE ON membership_history
BEGIN SELECT RAISE(ABORT,'成員歷史不可改寫'); END;
CREATE TRIGGER IF NOT EXISTS membership_history_no_delete BEFORE DELETE ON membership_history
BEGIN SELECT RAISE(ABORT,'成員歷史不可刪除'); END;
CREATE TRIGGER IF NOT EXISTS cancellation_event_status BEFORE INSERT ON event_cancellation
WHEN NOT EXISTS(SELECT 1 FROM event WHERE event_id=NEW.event_id AND status='Cancelled')
BEGIN SELECT RAISE(ABORT,'取消資訊只能附屬已取消活動'); END;
CREATE TRIGGER IF NOT EXISTS cancellation_no_update BEFORE UPDATE ON event_cancellation
BEGIN SELECT RAISE(ABORT,'取消資訊不可改寫'); END;
CREATE TRIGGER IF NOT EXISTS cancellation_no_delete BEFORE DELETE ON event_cancellation
BEGIN SELECT RAISE(ABORT,'取消資訊不可刪除'); END;

CREATE TRIGGER IF NOT EXISTS organization_application_terminal BEFORE UPDATE ON organization_application
WHEN OLD.status<>'Pending'
BEGIN SELECT RAISE(ABORT,'已完成申請不可改寫'); END;
CREATE TRIGGER IF NOT EXISTS organization_application_preserve BEFORE DELETE ON organization_application
BEGIN SELECT RAISE(ABORT,'申請紀錄須保留'); END;
CREATE TRIGGER IF NOT EXISTS organization_application_identity BEFORE UPDATE ON organization_application
WHEN NEW.application_id<>OLD.application_id OR NEW.user_id<>OLD.user_id OR NEW.created_at<>OLD.created_at
BEGIN SELECT RAISE(ABORT,'申請識別與建立時間不可變更'); END;

CREATE TRIGGER IF NOT EXISTS membership_application_terminal BEFORE UPDATE ON membership_application
WHEN OLD.status<>'Pending'
BEGIN SELECT RAISE(ABORT,'已完成申請不可改寫'); END;
CREATE TRIGGER IF NOT EXISTS membership_application_preserve BEFORE DELETE ON membership_application
BEGIN SELECT RAISE(ABORT,'申請紀錄須保留'); END;
CREATE TRIGGER IF NOT EXISTS membership_application_identity BEFORE UPDATE ON membership_application
WHEN NEW.application_id<>OLD.application_id OR NEW.user_id<>OLD.user_id OR NEW.created_at<>OLD.created_at
BEGIN SELECT RAISE(ABORT,'申請識別與建立時間不可變更'); END;

CREATE TRIGGER IF NOT EXISTS organization_closure_request_terminal BEFORE UPDATE ON organization_closure_request
WHEN OLD.status<>'Pending'
BEGIN SELECT RAISE(ABORT,'已完成申請不可改寫'); END;
CREATE TRIGGER IF NOT EXISTS organization_closure_request_preserve BEFORE DELETE ON organization_closure_request
BEGIN SELECT RAISE(ABORT,'申請紀錄須保留'); END;
CREATE TRIGGER IF NOT EXISTS organization_closure_request_identity BEFORE UPDATE ON organization_closure_request
WHEN NEW.request_id<>OLD.request_id OR NEW.user_id<>OLD.user_id OR NEW.created_at<>OLD.created_at
BEGIN SELECT RAISE(ABORT,'申請識別與建立時間不可變更'); END;

CREATE TRIGGER IF NOT EXISTS membership_application_target BEFORE UPDATE ON membership_application
WHEN NEW.organization_id<>OLD.organization_id OR NEW.application_type<>OLD.application_type OR NEW.target_role<>OLD.target_role
BEGIN SELECT RAISE(ABORT,'申請對象與身分不可移轉'); END;
CREATE TRIGGER IF NOT EXISTS closure_request_target BEFORE UPDATE ON organization_closure_request
WHEN NEW.organization_id<>OLD.organization_id
BEGIN SELECT RAISE(ABORT,'註銷申請對象不可移轉'); END;
CREATE TRIGGER IF NOT EXISTS membership_history_application BEFORE INSERT ON membership_history BEGIN
 SELECT RAISE(ABORT,'成員歷史與加入申請對象不符') WHERE NEW.membership_application_id IS NOT NULL AND NOT EXISTS (
 SELECT 1 FROM membership_application a WHERE a.application_id=NEW.membership_application_id
 AND a.user_id=NEW.user_id AND a.organization_id=NEW.organization_id);
 SELECT RAISE(ABORT,'成員歷史與建立申請對象不符') WHERE NEW.organization_application_id IS NOT NULL AND NOT EXISTS (
 SELECT 1 FROM organization_application a WHERE a.application_id=NEW.organization_application_id
 AND a.user_id=NEW.user_id AND a.organization_id=NEW.organization_id);
 SELECT RAISE(ABORT,'成員歷史與舊申請對象不符') WHERE NEW.legacy_request_id IS NOT NULL AND NOT EXISTS (
 SELECT 1 FROM organization_request a WHERE a.request_id=NEW.legacy_request_id AND a.user_id=NEW.user_id
 AND (a.organization_id IS NULL OR a.organization_id=NEW.organization_id));
END;
