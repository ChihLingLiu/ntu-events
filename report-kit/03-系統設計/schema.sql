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
    status TEXT NOT NULL CHECK(status IN ('Pending','Approved','Suspended','Closing','Closed')),
    organization_type TEXT NOT NULL DEFAULT 'Other' CHECK(organization_type IN ('StudentAssociation','Club','Team','Other')),
    contact_email TEXT CHECK(contact_email IS NULL OR length(trim(contact_email)) BETWEEN 3 AND 255)
);
CREATE TABLE IF NOT EXISTS organization_member (
    organization_id INTEGER NOT NULL REFERENCES organization ON DELETE RESTRICT ON UPDATE RESTRICT,
    user_id INTEGER NOT NULL REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
    member_role TEXT NOT NULL CHECK(member_role IN ('Member','Manager')), joined_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Active' CHECK(status IN ('Active','Left','Removed')),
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
          AND m.user_id=NEW.created_by AND m.member_role='Manager' AND m.status='Active');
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

-- Phase 1: normalized organization identity; no Unicode/台臺 folding.
CREATE UNIQUE INDEX IF NOT EXISTS ux_organization_name ON organization(lower(trim(organization_name)));

-- New workflows are separate from the legacy mixed organization_request.
CREATE TABLE IF NOT EXISTS organization_application (
 application_id INTEGER PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 organization_name TEXT NOT NULL CHECK(length(trim(organization_name)) BETWEEN 1 AND 100),
 organization_type TEXT NOT NULL CHECK(organization_type IN ('StudentAssociation','Club','Team','Other')),
 description TEXT NOT NULL CHECK(length(trim(description)) BETWEEN 1 AND 12000),
 applicant_position TEXT NOT NULL CHECK(length(trim(applicant_position)) BETWEEN 1 AND 100),
 qualification TEXT NOT NULL CHECK(length(trim(qualification)) BETWEEN 1 AND 2000),
 contact_email TEXT NOT NULL CHECK(length(trim(contact_email)) BETWEEN 3 AND 255 AND instr(contact_email,'@')>1),
 verification_note TEXT NOT NULL DEFAULT '' CHECK(length(verification_note)<=2000),
 organization_id INTEGER REFERENCES organization ON DELETE RESTRICT ON UPDATE RESTRICT,
 status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Approved','Rejected','Withdrawn')),
 created_at TEXT NOT NULL CHECK((length(created_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',created_at,'+0 seconds') IS created_at)),
 reviewed_at TEXT CHECK(reviewed_at IS NULL OR (length(reviewed_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',reviewed_at,'+0 seconds') IS reviewed_at)),
 reviewed_by INTEGER REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 review_note TEXT NOT NULL DEFAULT '' CHECK(length(review_note)<=2000),
 withdrawn_at TEXT CHECK(withdrawn_at IS NULL OR (length(withdrawn_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',withdrawn_at,'+0 seconds') IS withdrawn_at)),
 CHECK(reviewed_by IS NULL OR reviewed_by<>user_id),
 CHECK((status='Pending' AND reviewed_at IS NULL AND reviewed_by IS NULL AND withdrawn_at IS NULL AND review_note='') OR
       (status IN ('Approved','Rejected') AND reviewed_at IS NOT NULL AND reviewed_by IS NOT NULL
        AND reviewed_at>=created_at AND withdrawn_at IS NULL AND (status='Approved' OR length(trim(review_note))>0)) OR
       (status='Withdrawn' AND withdrawn_at IS NOT NULL AND withdrawn_at>=created_at
        AND reviewed_at IS NULL AND reviewed_by IS NULL AND review_note='')),
 CHECK((status='Approved' AND organization_id IS NOT NULL) OR (status<>'Approved' AND organization_id IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_org_application_pending_name
 ON organization_application(lower(trim(organization_name))) WHERE status='Pending';
CREATE UNIQUE INDEX IF NOT EXISTS ux_org_application_result ON organization_application(organization_id)
 WHERE organization_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_org_application_user_time ON organization_application(user_id,created_at);
CREATE INDEX IF NOT EXISTS ix_org_application_status_time ON organization_application(status,created_at);

CREATE TABLE IF NOT EXISTS membership_application (
 application_id INTEGER PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 organization_id INTEGER NOT NULL REFERENCES organization ON DELETE RESTRICT ON UPDATE RESTRICT,
 application_type TEXT NOT NULL CHECK(application_type IN ('Join','Promotion')),
 target_role TEXT NOT NULL CHECK(target_role IN ('Member','Manager')),
 qualification TEXT NOT NULL DEFAULT '' CHECK(length(qualification)<=2000),
 status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Approved','Rejected','Withdrawn')),
 created_at TEXT NOT NULL CHECK((length(created_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',created_at,'+0 seconds') IS created_at)),
 reviewed_at TEXT CHECK(reviewed_at IS NULL OR (length(reviewed_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',reviewed_at,'+0 seconds') IS reviewed_at)),
 reviewed_by INTEGER REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 review_note TEXT NOT NULL DEFAULT '' CHECK(length(review_note)<=2000),
 withdrawn_at TEXT CHECK(withdrawn_at IS NULL OR (length(withdrawn_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',withdrawn_at,'+0 seconds') IS withdrawn_at)),
 CHECK(reviewed_by IS NULL OR reviewed_by<>user_id),
 CHECK((status='Pending' AND reviewed_at IS NULL AND reviewed_by IS NULL AND withdrawn_at IS NULL AND review_note='') OR
       (status IN ('Approved','Rejected') AND reviewed_at IS NOT NULL AND reviewed_by IS NOT NULL
        AND reviewed_at>=created_at AND withdrawn_at IS NULL AND (status='Approved' OR length(trim(review_note))>0)) OR
       (status='Withdrawn' AND withdrawn_at IS NOT NULL AND withdrawn_at>=created_at
        AND reviewed_at IS NULL AND reviewed_by IS NULL AND review_note='')),
 CHECK(application_type<>'Promotion' OR target_role='Manager'),
 CHECK(target_role<>'Manager' OR length(trim(qualification))>0)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_membership_application_pending ON membership_application(user_id,organization_id)
 WHERE status='Pending';
CREATE INDEX IF NOT EXISTS ix_membership_application_review ON membership_application(organization_id,status,created_at);

CREATE TABLE IF NOT EXISTS organization_closure_request (
 request_id INTEGER PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 organization_id INTEGER NOT NULL REFERENCES organization ON DELETE RESTRICT ON UPDATE RESTRICT,
 reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 2000),
 status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Approved','Rejected','Withdrawn')),
 created_at TEXT NOT NULL CHECK((length(created_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',created_at,'+0 seconds') IS created_at)),
 reviewed_at TEXT CHECK(reviewed_at IS NULL OR (length(reviewed_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',reviewed_at,'+0 seconds') IS reviewed_at)),
 reviewed_by INTEGER REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 review_note TEXT NOT NULL DEFAULT '' CHECK(length(review_note)<=2000),
 withdrawn_at TEXT CHECK(withdrawn_at IS NULL OR (length(withdrawn_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',withdrawn_at,'+0 seconds') IS withdrawn_at)),
 CHECK(reviewed_by IS NULL OR reviewed_by<>user_id),
 CHECK((status='Pending' AND reviewed_at IS NULL AND reviewed_by IS NULL AND withdrawn_at IS NULL AND review_note='') OR
       (status IN ('Approved','Rejected') AND reviewed_at IS NOT NULL AND reviewed_by IS NOT NULL
        AND reviewed_at>=created_at AND withdrawn_at IS NULL AND (status='Approved' OR length(trim(review_note))>0)) OR
       (status='Withdrawn' AND withdrawn_at IS NOT NULL AND withdrawn_at>=created_at
        AND reviewed_at IS NULL AND reviewed_by IS NULL AND review_note=''))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_closure_pending ON organization_closure_request(organization_id) WHERE status='Pending';
CREATE INDEX IF NOT EXISTS ix_closure_status_time ON organization_closure_request(status,created_at);

CREATE TABLE IF NOT EXISTS membership_history (
 history_id INTEGER PRIMARY KEY,
 organization_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 from_role TEXT CHECK(from_role IN ('Member','Manager')),
 to_role TEXT NOT NULL CHECK(to_role IN ('Member','Manager')),
 from_status TEXT CHECK(from_status IN ('Active','Left','Removed')),
 to_status TEXT NOT NULL CHECK(to_status IN ('Active','Left','Removed')),
 change_type TEXT NOT NULL CHECK(change_type IN ('Baseline','Joined','Promoted','Demoted','Left','Removed','Rejoined')),
 changed_at TEXT NOT NULL CHECK((length(changed_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',changed_at,'+0 seconds') IS changed_at)),
 actor_id INTEGER REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 membership_application_id INTEGER REFERENCES membership_application(application_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
 organization_application_id INTEGER REFERENCES organization_application(application_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
 legacy_request_id INTEGER REFERENCES organization_request(request_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
 FOREIGN KEY(organization_id,user_id) REFERENCES organization_member(organization_id,user_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
 CHECK((membership_application_id IS NOT NULL)+(organization_application_id IS NOT NULL)+(legacy_request_id IS NOT NULL)<=1),
 CHECK((change_type='Baseline' AND from_role IS NULL AND from_status IS NULL AND actor_id IS NULL
        AND membership_application_id IS NULL AND organization_application_id IS NULL AND legacy_request_id IS NULL) OR
       (change_type='Joined' AND from_role IS NULL AND from_status IS NULL AND to_status='Active' AND actor_id IS NOT NULL) OR
       (change_type IN ('Promoted','Demoted','Left','Removed','Rejoined') AND from_role IS NOT NULL
        AND from_status IS NOT NULL AND actor_id IS NOT NULL AND
        ((change_type='Promoted' AND from_role='Member' AND to_role='Manager' AND from_status='Active' AND to_status='Active') OR
         (change_type='Demoted' AND from_role='Manager' AND to_role='Member' AND from_status='Active' AND to_status='Active') OR
         (change_type='Left' AND from_status='Active' AND to_status='Left' AND from_role=to_role) OR
         (change_type='Removed' AND from_status IN ('Active','Left') AND to_status='Removed' AND from_role=to_role) OR
         (change_type='Rejoined' AND from_status IN ('Left','Removed') AND to_status='Active'))))
);
CREATE INDEX IF NOT EXISTS ix_membership_history_member_time ON membership_history(organization_id,user_id,changed_at,history_id);

-- Absence on legacy cancelled events means the historical reason/time is unknown.
CREATE TABLE IF NOT EXISTS event_cancellation (
 event_id INTEGER PRIMARY KEY REFERENCES event ON DELETE RESTRICT ON UPDATE RESTRICT,
 cancelled_at TEXT NOT NULL CHECK((length(cancelled_at)=19 AND strftime('%Y-%m-%dT%H:%M:%S',cancelled_at,'+0 seconds') IS cancelled_at)),
 cancelled_by INTEGER NOT NULL REFERENCES user_account ON DELETE RESTRICT ON UPDATE RESTRICT,
 reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 2000)
);
