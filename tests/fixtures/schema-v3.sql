-- SQLite INTEGER PRIMARY KEY is a signed 64-bit ID.
CREATE TABLE IF NOT EXISTS user_account (
    user_id INTEGER PRIMARY KEY, user_name TEXT NOT NULL CHECK(length(trim(user_name)) BETWEEN 1 AND 50),
    email TEXT NOT NULL COLLATE NOCASE UNIQUE, password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL, account_status TEXT NOT NULL DEFAULT 'Active'
        CHECK(account_status IN ('Active','Suspended','Deactivated'))
);
CREATE TABLE IF NOT EXISTS role (
    role_id INTEGER PRIMARY KEY, role_name TEXT NOT NULL UNIQUE CHECK(role_name IN ('User','Admin'))
);
CREATE TABLE IF NOT EXISTS user_role (
    user_id INTEGER NOT NULL REFERENCES user_account ON DELETE CASCADE ON UPDATE RESTRICT,
    role_id INTEGER NOT NULL REFERENCES role ON DELETE RESTRICT ON UPDATE RESTRICT,
    PRIMARY KEY(user_id,role_id)
);
CREATE TABLE IF NOT EXISTS organization (
    organization_id INTEGER PRIMARY KEY, organization_name TEXT NOT NULL CHECK(length(trim(organization_name)) BETWEEN 1 AND 100),
    description TEXT, created_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('Pending','Approved','Suspended'))
);
CREATE TABLE IF NOT EXISTS organization_member (
    organization_id INTEGER NOT NULL REFERENCES organization ON DELETE CASCADE ON UPDATE RESTRICT,
    user_id INTEGER NOT NULL REFERENCES user_account ON DELETE CASCADE ON UPDATE RESTRICT,
    member_role TEXT NOT NULL CHECK(member_role IN ('Member','Manager')), joined_at TEXT NOT NULL,
    PRIMARY KEY(organization_id,user_id)
);
CREATE TABLE IF NOT EXISTS category (
    category_id INTEGER PRIMARY KEY, category_name TEXT NOT NULL UNIQUE CHECK(length(trim(category_name)) BETWEEN 1 AND 50),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1))
);
CREATE TABLE IF NOT EXISTS venue (
    venue_id INTEGER PRIMARY KEY, venue_name TEXT NOT NULL, address TEXT
);
CREATE TABLE IF NOT EXISTS event (
    event_id INTEGER PRIMARY KEY, created_by INTEGER NOT NULL REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
    organization_id INTEGER REFERENCES organization ON DELETE RESTRICT ON UPDATE RESTRICT, venue_id INTEGER REFERENCES venue ON DELETE RESTRICT ON UPDATE RESTRICT,
    title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 150), description TEXT NOT NULL,
    start_time TEXT NOT NULL, end_time TEXT NOT NULL,
    location_type TEXT NOT NULL CHECK(location_type IN ('Physical','Online')), online_url TEXT,
    registration_type TEXT NOT NULL CHECK(registration_type IN ('Internal','External')),
    registration_start TEXT NOT NULL, registration_end TEXT NOT NULL, registration_url TEXT, capacity INTEGER,
    status TEXT NOT NULL CHECK(status IN ('Draft','Published','Cancelled','Removed')), created_at TEXT NOT NULL,
    CHECK(start_time < end_time AND registration_start < registration_end AND registration_end <= start_time),
    CHECK((location_type='Physical' AND venue_id IS NOT NULL) OR
        (location_type='Online' AND venue_id IS NULL AND online_url IS NOT NULL AND
         (online_url LIKE 'https://_%' OR online_url LIKE 'http://_%'))),
    CHECK((registration_type='Internal' AND typeof(capacity)='integer' AND capacity > 0) OR
        (registration_type='External' AND registration_url IS NOT NULL AND
         (registration_url LIKE 'https://_%' OR registration_url LIKE 'http://_%')))
);
CREATE TABLE IF NOT EXISTS event_category (
    event_id INTEGER NOT NULL REFERENCES event ON DELETE CASCADE ON UPDATE RESTRICT, category_id INTEGER NOT NULL REFERENCES category ON DELETE RESTRICT ON UPDATE RESTRICT,
    PRIMARY KEY(event_id,category_id)
);
CREATE TABLE IF NOT EXISTS registration (
    registration_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
    event_id INTEGER NOT NULL REFERENCES event ON DELETE RESTRICT ON UPDATE RESTRICT, registered_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('Confirmed','Cancelled')), cancelled_at TEXT,
    UNIQUE(user_id,event_id),
    CHECK((status='Confirmed' AND cancelled_at IS NULL) OR
          (status='Cancelled' AND cancelled_at IS NOT NULL AND cancelled_at>=registered_at))
);
CREATE TABLE IF NOT EXISTS favorite (
    user_id INTEGER NOT NULL REFERENCES user_account ON DELETE CASCADE ON UPDATE RESTRICT, event_id INTEGER NOT NULL REFERENCES event ON DELETE CASCADE ON UPDATE RESTRICT,
    created_at TEXT NOT NULL, PRIMARY KEY(user_id,event_id)
);
CREATE INDEX IF NOT EXISTS ix_event_browse ON event(status,start_time,event_id);
CREATE INDEX IF NOT EXISTS ix_event_owner ON event(created_by,event_id);
CREATE INDEX IF NOT EXISTS ix_event_org ON event(organization_id,event_id);
CREATE INDEX IF NOT EXISTS ix_category_events ON event_category(category_id,event_id);
CREATE INDEX IF NOT EXISTS ix_reg_event_status ON registration(event_id,status);
CREATE INDEX IF NOT EXISTS ix_favorite_event_time ON favorite(event_id,created_at);
CREATE INDEX IF NOT EXISTS ix_member_user ON organization_member(user_id,member_role);

CREATE TRIGGER IF NOT EXISTS event_create_as_draft BEFORE INSERT ON event
WHEN NEW.status='Published' BEGIN
    SELECT RAISE(ABORT,'請先選擇活動分類再發布');
END;
CREATE TRIGGER IF NOT EXISTS event_publish BEFORE UPDATE ON event
WHEN NEW.status='Published' BEGIN
    SELECT RAISE(ABORT,'已發布活動至少需要一個啟用中的分類') WHERE NOT EXISTS (
        SELECT 1 FROM event_category ec JOIN category c USING(category_id)
        WHERE ec.event_id=NEW.event_id AND c.is_active=1);
    SELECT RAISE(ABORT,'只有核准單位的管理成員可以代表該單位發布活動')
        WHERE NEW.organization_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM organization o JOIN organization_member m USING(organization_id)
        WHERE o.organization_id=NEW.organization_id AND o.status='Approved'
          AND m.user_id=NEW.created_by AND m.member_role='Manager');
END;
CREATE TRIGGER IF NOT EXISTS preserve_category BEFORE DELETE ON event_category
WHEN (SELECT status FROM event WHERE event_id=OLD.event_id)='Published' BEGIN
    SELECT RAISE(ABORT,'已發布活動至少需要一個啟用中的分類') WHERE NOT EXISTS (
        SELECT 1 FROM event_category ec JOIN category c USING(category_id)
        WHERE ec.event_id=OLD.event_id AND ec.category_id<>OLD.category_id AND c.is_active=1);
END;
CREATE TRIGGER IF NOT EXISTS preserve_active_category BEFORE UPDATE OF is_active ON category
WHEN OLD.is_active=1 AND NEW.is_active=0 BEGIN
    SELECT RAISE(ABORT,'此分類仍是已發布活動唯一啟用的分類') WHERE EXISTS (
        SELECT 1 FROM event_category ec JOIN event e USING(event_id)
        WHERE ec.category_id=OLD.category_id AND e.status='Published' AND NOT EXISTS (
            SELECT 1 FROM event_category other JOIN category c USING(category_id)
            WHERE other.event_id=e.event_id AND other.category_id<>OLD.category_id AND c.is_active=1));
END;
CREATE TRIGGER IF NOT EXISTS event_registration_guard BEFORE UPDATE OF registration_type,capacity ON event BEGIN
    SELECT RAISE(ABORT,'已有報名紀錄的活動須保留站內報名') WHERE NEW.registration_type='External'
        AND EXISTS(SELECT 1 FROM registration WHERE event_id=NEW.event_id);
    SELECT RAISE(ABORT,'活動容量低於有效報名人數') WHERE NEW.capacity < (
        SELECT count(*) FROM registration WHERE event_id=NEW.event_id AND status='Confirmed');
END;
-- SQLite serializes writers. These checks run inside the same write transaction as the insert/reactivation.
CREATE TRIGGER IF NOT EXISTS registration_insert BEFORE INSERT ON registration BEGIN
    SELECT RAISE(ABORT,'未開放站內報名') WHERE NOT EXISTS (
        SELECT 1 FROM event WHERE event_id=NEW.event_id AND registration_type='Internal'
          AND status='Published' AND registration_start<=NEW.registered_at AND NEW.registered_at<registration_end);
    SELECT RAISE(ABORT,'活動名額已滿') WHERE NEW.status='Confirmed' AND (
        SELECT count(*) FROM registration WHERE event_id=NEW.event_id AND status='Confirmed'
            AND user_id<>NEW.user_id) >= (SELECT capacity FROM event WHERE event_id=NEW.event_id);
END;
CREATE TRIGGER IF NOT EXISTS registration_update BEFORE UPDATE ON registration BEGIN
    SELECT RAISE(ABORT,'報名對象不可變更') WHERE OLD.event_id<>NEW.event_id OR OLD.user_id<>NEW.user_id;
    SELECT RAISE(ABORT,'未開放站內報名') WHERE NEW.status='Confirmed' AND NOT EXISTS (
        SELECT 1 FROM event WHERE event_id=NEW.event_id AND registration_type='Internal'
          AND status='Published' AND registration_start<=NEW.registered_at AND NEW.registered_at<registration_end);
    SELECT RAISE(ABORT,'活動名額已滿') WHERE NEW.status='Confirmed' AND (
        SELECT count(*) FROM registration WHERE event_id=NEW.event_id AND status='Confirmed'
            AND user_id<>NEW.user_id) >= (SELECT capacity FROM event WHERE event_id=NEW.event_id);
END;

-- Protect the published-category invariant on direct association updates too.
CREATE TRIGGER IF NOT EXISTS preserve_category_update BEFORE UPDATE ON event_category
WHEN (SELECT status FROM event WHERE event_id=OLD.event_id)='Published'
 AND (NEW.event_id<>OLD.event_id OR NEW.category_id<>OLD.category_id) BEGIN
 SELECT RAISE(ABORT,'已發布活動至少需要一個啟用中的分類') WHERE NOT EXISTS (
 SELECT 1 FROM event_category ec JOIN category c USING(category_id)
 WHERE ec.event_id=OLD.event_id AND ec.category_id<>OLD.category_id AND c.is_active=1)
 AND NOT (NEW.event_id=OLD.event_id AND EXISTS(
 SELECT 1 FROM category WHERE category_id=NEW.category_id AND is_active=1));
END;
CREATE TRIGGER IF NOT EXISTS registration_active_insert BEFORE INSERT ON registration
WHEN NEW.status='Confirmed' BEGIN
 SELECT RAISE(ABORT,'帳號已停用') WHERE NOT EXISTS (
 SELECT 1 FROM user_account WHERE user_id=NEW.user_id AND account_status='Active');
END;
CREATE TRIGGER IF NOT EXISTS registration_active_update BEFORE UPDATE ON registration
WHEN NEW.status='Confirmed' BEGIN
 SELECT RAISE(ABORT,'帳號已停用') WHERE NOT EXISTS (
 SELECT 1 FROM user_account WHERE user_id=NEW.user_id AND account_status='Active');
END;

-- Optional per-event public identity; the private owner remains event.created_by.
CREATE TABLE IF NOT EXISTS event_host (
 event_id INTEGER PRIMARY KEY REFERENCES event ON DELETE CASCADE ON UPDATE RESTRICT,
 host_alias TEXT NOT NULL CHECK(length(trim(host_alias)) BETWEEN 1 AND 50)
);
CREATE TABLE IF NOT EXISTS organization_request (
 request_id INTEGER PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 organization_id INTEGER REFERENCES organization ON DELETE RESTRICT ON UPDATE RESTRICT,
 organization_name TEXT NOT NULL CHECK(length(trim(organization_name)) BETWEEN 1 AND 100),
 reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 2000),
 status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Approved','Rejected')),
 created_at TEXT NOT NULL, reviewed_at TEXT,
 reviewed_by INTEGER REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 review_note TEXT NOT NULL DEFAULT '' CHECK(length(review_note)<=2000),
 CHECK((status='Pending' AND reviewed_at IS NULL AND reviewed_by IS NULL) OR
       (status<>'Pending' AND reviewed_at IS NOT NULL AND reviewed_at>=created_at AND reviewed_by IS NOT NULL)),
 CHECK(status<>'Approved' OR organization_id IS NOT NULL)
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_request_pending_org ON organization_request(user_id,organization_id) WHERE status='Pending' AND organization_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ix_request_pending_name ON organization_request(user_id,lower(organization_name)) WHERE status='Pending' AND organization_id IS NULL;
CREATE INDEX IF NOT EXISTS ix_request_status_time ON organization_request(status,created_at);
CREATE TABLE IF NOT EXISTS event_audience (
 event_id INTEGER PRIMARY KEY REFERENCES event ON DELETE CASCADE ON UPDATE RESTRICT
);
