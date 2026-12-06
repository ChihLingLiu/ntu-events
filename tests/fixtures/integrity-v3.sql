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
 AND NOT EXISTS(SELECT 1 FROM organization_member m WHERE m.organization_id=e.organization_id AND m.user_id=r.user_id));
END;
CREATE TRIGGER IF NOT EXISTS audience_event_update BEFORE UPDATE ON event
WHEN EXISTS(SELECT 1 FROM event_audience WHERE event_id=NEW.event_id)
 AND (NEW.organization_id IS NULL OR NEW.organization_id IS NOT OLD.organization_id OR NEW.registration_type<>'Internal')
BEGIN SELECT RAISE(ABORT,'限定成員活動須保留組織與站內報名'); END;
CREATE TRIGGER IF NOT EXISTS registration_audience_insert BEFORE INSERT ON registration
WHEN NEW.status='Confirmed' AND EXISTS(SELECT 1 FROM event_audience WHERE event_id=NEW.event_id) BEGIN
 SELECT RAISE(ABORT,'你不屬於此組織，無法報名') WHERE NOT EXISTS (
 SELECT 1 FROM event e JOIN organization o USING(organization_id) JOIN organization_member m USING(organization_id)
 WHERE e.event_id=NEW.event_id AND o.status='Approved' AND m.user_id=NEW.user_id);
END;
CREATE TRIGGER IF NOT EXISTS registration_audience_update BEFORE UPDATE ON registration
WHEN NEW.status='Confirmed' AND EXISTS(SELECT 1 FROM event_audience WHERE event_id=NEW.event_id) BEGIN
 SELECT RAISE(ABORT,'你不屬於此組織，無法報名') WHERE NOT EXISTS (
 SELECT 1 FROM event e JOIN organization o USING(organization_id) JOIN organization_member m USING(organization_id)
 WHERE e.event_id=NEW.event_id AND o.status='Approved' AND m.user_id=NEW.user_id);
END;

CREATE TRIGGER IF NOT EXISTS audience_identity_update BEFORE UPDATE ON event_audience
BEGIN SELECT RAISE(ABORT,'活動報名資格不可移轉至其他活動'); END;
