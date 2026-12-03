# 實際 Schema 與資料字典

由 `python3 schema_docs.py` 從 schema.sql／integrity.sql 在記憶體重建後產生，不讀寫使用中的資料庫。

DDL SHA-256: `28651f2dfd91bfe61047e7d7b45f1f8676449e5548f88d184131a20d4ba83e89`

## 關聯圖

此圖表示實體資料表、欄位及 FK 基數；選用關聯以零或一表示父端。

```mermaid
erDiagram
    category {
        integer category_id PK
        text category_name
        integer is_active
    }
    event {
        integer event_id PK
        integer created_by FK
        integer organization_id FK
        integer venue_id FK
        text title
        text description
        text start_time
        text end_time
        text location_type
        text online_url
        text registration_type
        text registration_start
        text registration_end
        text registration_url
        integer capacity
        text status
        text created_at
    }
    venue |o--o{ event : "venue_id"
    organization |o--o{ event : "organization_id"
    user_account ||--o{ event : "created_by"
    event_audience {
        integer event_id PK,FK
    }
    event ||--o{ event_audience : "event_id"
    event_category {
        integer event_id PK,FK
        integer category_id PK,FK
    }
    category ||--o{ event_category : "category_id"
    event ||--o{ event_category : "event_id"
    event_host {
        integer event_id PK,FK
        text host_alias
    }
    event ||--o{ event_host : "event_id"
    favorite {
        integer user_id PK,FK
        integer event_id PK,FK
        text created_at
    }
    event ||--o{ favorite : "event_id"
    user_account ||--o{ favorite : "user_id"
    organization {
        integer organization_id PK
        text organization_name
        text description
        text created_at
        text status
    }
    organization_member {
        integer organization_id PK,FK
        integer user_id PK,FK
        text member_role
        text joined_at
    }
    user_account ||--o{ organization_member : "user_id"
    organization ||--o{ organization_member : "organization_id"
    organization_request {
        integer request_id PK
        integer user_id FK
        integer organization_id FK
        text organization_name
        text reason
        text status
        text created_at
        text reviewed_at
        integer reviewed_by FK
        text review_note
    }
    user_account |o--o{ organization_request : "reviewed_by"
    organization |o--o{ organization_request : "organization_id"
    user_account ||--o{ organization_request : "user_id"
    registration {
        integer registration_id PK
        integer user_id FK
        integer event_id FK
        text registered_at
        text status
        text cancelled_at
    }
    event ||--o{ registration : "event_id"
    user_account ||--o{ registration : "user_id"
    role {
        integer role_id PK
        text role_name
    }
    user_account {
        integer user_id PK
        text user_name
        text email
        text password_hash
        text created_at
        text account_status
    }
    user_role {
        integer user_id PK,FK
        integer role_id PK,FK
    }
    role ||--o{ user_role : "role_id"
    user_account ||--o{ user_role : "user_id"
    venue {
        integer venue_id PK
        text venue_name
        text address
    }
```

## 欄位與約束

NOT NULL 包含主鍵的必填語意。跨欄位 CHECK、狀態 domain 與 trigger 的完整定義列於末節；不要僅憑欄位型別判斷有效性。

### category

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| category_id | INTEGER | 是 | 1 | — |
| category_name | TEXT | 是 | — | — |
| is_active | INTEGER | 是 | — | 1 |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|

索引（包含主鍵／唯一鍵自動索引）：
- `sqlite_autoindex_category_1`：(category_name)，unique=True

### event

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| event_id | INTEGER | 是 | 1 | — |
| created_by | INTEGER | 是 | — | — |
| organization_id | INTEGER | 否 | — | — |
| venue_id | INTEGER | 否 | — | — |
| title | TEXT | 是 | — | — |
| description | TEXT | 是 | — | — |
| start_time | TEXT | 是 | — | — |
| end_time | TEXT | 是 | — | — |
| location_type | TEXT | 是 | — | — |
| online_url | TEXT | 否 | — | — |
| registration_type | TEXT | 是 | — | — |
| registration_start | TEXT | 是 | — | — |
| registration_end | TEXT | 是 | — | — |
| registration_url | TEXT | 否 | — | — |
| capacity | INTEGER | 否 | — | — |
| status | TEXT | 是 | — | — |
| created_at | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| venue_id | venue | RESTRICT | RESTRICT |
| organization_id | organization | RESTRICT | RESTRICT |
| created_by | user_account | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_event_org`：(organization_id, event_id)，unique=False
- `ix_event_owner`：(created_by, event_id)，unique=False
- `ix_event_browse`：(status, start_time, event_id)，unique=False

### event_audience

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| event_id | INTEGER | 是 | 1 | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| event_id | event | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：

### event_category

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| event_id | INTEGER | 是 | 1 | — |
| category_id | INTEGER | 是 | 2 | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| category_id | category | RESTRICT | RESTRICT |
| event_id | event | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_category_events`：(category_id, event_id)，unique=False
- `sqlite_autoindex_event_category_1`：(event_id, category_id)，unique=True

### event_host

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| event_id | INTEGER | 是 | 1 | — |
| host_alias | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| event_id | event | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：

### favorite

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| user_id | INTEGER | 是 | 1 | — |
| event_id | INTEGER | 是 | 2 | — |
| created_at | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| event_id | event | CASCADE | RESTRICT |
| user_id | user_account | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_favorite_event_time`：(event_id, created_at)，unique=False
- `sqlite_autoindex_favorite_1`：(user_id, event_id)，unique=True

### organization

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| organization_id | INTEGER | 是 | 1 | — |
| organization_name | TEXT | 是 | — | — |
| description | TEXT | 否 | — | — |
| created_at | TEXT | 是 | — | — |
| status | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|

索引（包含主鍵／唯一鍵自動索引）：

### organization_member

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| organization_id | INTEGER | 是 | 1 | — |
| user_id | INTEGER | 是 | 2 | — |
| member_role | TEXT | 是 | — | — |
| joined_at | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| user_id | user_account | CASCADE | RESTRICT |
| organization_id | organization | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_member_user`：(user_id, member_role)，unique=False
- `sqlite_autoindex_organization_member_1`：(organization_id, user_id)，unique=True

### organization_request

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| request_id | INTEGER | 是 | 1 | — |
| user_id | INTEGER | 是 | — | — |
| organization_id | INTEGER | 否 | — | — |
| organization_name | TEXT | 是 | — | — |
| reason | TEXT | 是 | — | — |
| status | TEXT | 是 | — | 'Pending' |
| created_at | TEXT | 是 | — | — |
| reviewed_at | TEXT | 否 | — | — |
| reviewed_by | INTEGER | 否 | — | — |
| review_note | TEXT | 是 | — | '' |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| reviewed_by | user_account | RESTRICT | RESTRICT |
| organization_id | organization | RESTRICT | RESTRICT |
| user_id | user_account | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_request_status_time`：(status, created_at)，unique=False
- `ix_request_pending_name`：(user_id, None)，unique=True
- `ix_request_pending_org`：(user_id, organization_id)，unique=True

### registration

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| registration_id | INTEGER | 是 | 1 | — |
| user_id | INTEGER | 是 | — | — |
| event_id | INTEGER | 是 | — | — |
| registered_at | TEXT | 是 | — | — |
| status | TEXT | 是 | — | — |
| cancelled_at | TEXT | 否 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| event_id | event | RESTRICT | RESTRICT |
| user_id | user_account | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_reg_event_status`：(event_id, status)，unique=False
- `sqlite_autoindex_registration_1`：(user_id, event_id)，unique=True

### role

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| role_id | INTEGER | 是 | 1 | — |
| role_name | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|

索引（包含主鍵／唯一鍵自動索引）：
- `sqlite_autoindex_role_1`：(role_name)，unique=True

### user_account

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| user_id | INTEGER | 是 | 1 | — |
| user_name | TEXT | 是 | — | — |
| email | TEXT | 是 | — | — |
| password_hash | TEXT | 是 | — | — |
| created_at | TEXT | 是 | — | — |
| account_status | TEXT | 是 | — | 'Active' |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|

索引（包含主鍵／唯一鍵自動索引）：
- `sqlite_autoindex_user_account_1`：(email)，unique=True

### user_role

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| user_id | INTEGER | 是 | 1 | — |
| role_id | INTEGER | 是 | 2 | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| role_id | role | RESTRICT | RESTRICT |
| user_id | user_account | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `sqlite_autoindex_user_role_1`：(user_id, role_id)，unique=True

### venue

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| venue_id | INTEGER | 是 | 1 | — |
| venue_name | TEXT | 是 | — | — |
| address | TEXT | 否 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|

索引（包含主鍵／唯一鍵自動索引）：

## 完整 DDL（含 CHECK 與 Trigger）

```sql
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
```
