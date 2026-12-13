# 實際 Schema 與資料字典

由 `python3 tools/schema_docs.py` 從 sql/ 下的 schema.sql／integrity.sql／integrity_v5.sql／integrity_v7.sql 在記憶體重建後產生，不讀寫使用中的資料庫。

DDL SHA-256: `0bb1c8c9b259020e30dabf5eaea7dfd054bba09eed68e1408ad290f287647159`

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
    event ||--o| event_audience : "event_id"
    event_cancellation {
        integer event_id PK,FK
        text cancelled_at
        integer cancelled_by FK
        text reason
    }
    user_account ||--o{ event_cancellation : "cancelled_by"
    event ||--o| event_cancellation : "event_id"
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
    event ||--o| event_host : "event_id"
    favorite {
        integer user_id PK,FK
        integer event_id PK,FK
        text created_at
    }
    event ||--o{ favorite : "event_id"
    user_account ||--o{ favorite : "user_id"
    membership_application {
        integer application_id PK
        integer user_id FK
        integer organization_id FK
        text application_type
        text target_role
        text qualification
        text status
        text created_at
        text reviewed_at
        integer reviewed_by FK
        text review_note
        text withdrawn_at
    }
    user_account |o--o{ membership_application : "reviewed_by"
    organization ||--o{ membership_application : "organization_id"
    user_account ||--o{ membership_application : "user_id"
    membership_history {
        integer history_id PK
        integer organization_id FK
        integer user_id FK
        text from_role
        text to_role
        text from_status
        text to_status
        text change_type
        text changed_at
        integer actor_id FK
        integer membership_application_id FK
        integer organization_application_id FK
        integer legacy_request_id FK
    }
    organization_member ||--o{ membership_history : "organization_id,user_id"
    organization_request |o--o{ membership_history : "legacy_request_id"
    organization_application |o--o{ membership_history : "organization_application_id"
    membership_application |o--o{ membership_history : "membership_application_id"
    user_account |o--o{ membership_history : "actor_id"
    organization {
        integer organization_id PK
        text organization_name
        text description
        text created_at
        text status
        text organization_type
        text contact_email
    }
    organization_application {
        integer application_id PK
        integer user_id FK
        text organization_name
        text organization_type
        text description
        text applicant_position
        text qualification
        text contact_email
        text verification_note
        integer organization_id FK
        text status
        text created_at
        text reviewed_at
        integer reviewed_by FK
        text review_note
        text withdrawn_at
    }
    user_account |o--o{ organization_application : "reviewed_by"
    organization |o--o{ organization_application : "organization_id"
    user_account ||--o{ organization_application : "user_id"
    organization_closure_request {
        integer request_id PK
        integer user_id FK
        integer organization_id FK
        text reason
        text status
        text created_at
        text reviewed_at
        integer reviewed_by FK
        text review_note
        text withdrawn_at
    }
    user_account |o--o{ organization_closure_request : "reviewed_by"
    organization ||--o{ organization_closure_request : "organization_id"
    user_account ||--o{ organization_closure_request : "user_id"
    organization_member {
        integer organization_id PK,FK
        integer user_id PK,FK
        text member_role
        text joined_at
        text status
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
- `sqlite_autoindex_category_1`：(category_name)，unique=True，partial=False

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
| venue_id | venue(venue_id) | RESTRICT | RESTRICT |
| organization_id | organization(organization_id) | RESTRICT | RESTRICT |
| created_by | user_account(user_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_event_org`：(organization_id, event_id)，unique=False，partial=False；`CREATE INDEX ix_event_org ON event(organization_id,event_id)`
- `ix_event_owner`：(created_by, event_id)，unique=False，partial=False；`CREATE INDEX ix_event_owner ON event(created_by,event_id)`
- `ix_event_browse`：(status, start_time, event_id)，unique=False，partial=False；`CREATE INDEX ix_event_browse ON event(status,start_time,event_id)`

### event_audience

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| event_id | INTEGER | 是 | 1 | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| event_id | event(event_id) | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：

### event_cancellation

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| event_id | INTEGER | 是 | 1 | — |
| cancelled_at | TEXT | 是 | — | — |
| cancelled_by | INTEGER | 是 | — | — |
| reason | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| cancelled_by | user_account(user_id) | RESTRICT | RESTRICT |
| event_id | event(event_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：

### event_category

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| event_id | INTEGER | 是 | 1 | — |
| category_id | INTEGER | 是 | 2 | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| category_id | category(category_id) | RESTRICT | RESTRICT |
| event_id | event(event_id) | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_category_events`：(category_id, event_id)，unique=False，partial=False；`CREATE INDEX ix_category_events ON event_category(category_id,event_id)`
- `sqlite_autoindex_event_category_1`：(event_id, category_id)，unique=True，partial=False

### event_host

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| event_id | INTEGER | 是 | 1 | — |
| host_alias | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| event_id | event(event_id) | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：

### favorite

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| user_id | INTEGER | 是 | 1 | — |
| event_id | INTEGER | 是 | 2 | — |
| created_at | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| event_id | event(event_id) | CASCADE | RESTRICT |
| user_id | user_account(user_id) | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_favorite_event_time`：(event_id, created_at)，unique=False，partial=False；`CREATE INDEX ix_favorite_event_time ON favorite(event_id,created_at)`
- `sqlite_autoindex_favorite_1`：(user_id, event_id)，unique=True，partial=False

### membership_application

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| application_id | INTEGER | 是 | 1 | — |
| user_id | INTEGER | 是 | — | — |
| organization_id | INTEGER | 是 | — | — |
| application_type | TEXT | 是 | — | — |
| target_role | TEXT | 是 | — | — |
| qualification | TEXT | 是 | — | '' |
| status | TEXT | 是 | — | 'Pending' |
| created_at | TEXT | 是 | — | — |
| reviewed_at | TEXT | 否 | — | — |
| reviewed_by | INTEGER | 否 | — | — |
| review_note | TEXT | 是 | — | '' |
| withdrawn_at | TEXT | 否 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| reviewed_by | user_account(user_id) | RESTRICT | RESTRICT |
| organization_id | organization(organization_id) | RESTRICT | RESTRICT |
| user_id | user_account(user_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_membership_application_review`：(organization_id, status, created_at)，unique=False，partial=False；`CREATE INDEX ix_membership_application_review ON membership_application(organization_id,status,created_at)`
- `ux_membership_application_pending`：(user_id, organization_id)，unique=True，partial=True；`CREATE UNIQUE INDEX ux_membership_application_pending ON membership_application(user_id,organization_id)
 WHERE status='Pending'`

### membership_history

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| history_id | INTEGER | 是 | 1 | — |
| organization_id | INTEGER | 是 | — | — |
| user_id | INTEGER | 是 | — | — |
| from_role | TEXT | 否 | — | — |
| to_role | TEXT | 是 | — | — |
| from_status | TEXT | 否 | — | — |
| to_status | TEXT | 是 | — | — |
| change_type | TEXT | 是 | — | — |
| changed_at | TEXT | 是 | — | — |
| actor_id | INTEGER | 否 | — | — |
| membership_application_id | INTEGER | 否 | — | — |
| organization_application_id | INTEGER | 否 | — | — |
| legacy_request_id | INTEGER | 否 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| organization_id, user_id | organization_member(organization_id, user_id) | RESTRICT | RESTRICT |
| legacy_request_id | organization_request(request_id) | RESTRICT | RESTRICT |
| organization_application_id | organization_application(application_id) | RESTRICT | RESTRICT |
| membership_application_id | membership_application(application_id) | RESTRICT | RESTRICT |
| actor_id | user_account(user_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_membership_history_member_time`：(organization_id, user_id, changed_at, history_id)，unique=False，partial=False；`CREATE INDEX ix_membership_history_member_time ON membership_history(organization_id,user_id,changed_at,history_id)`

### organization

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| organization_id | INTEGER | 是 | 1 | — |
| organization_name | TEXT | 是 | — | — |
| description | TEXT | 否 | — | — |
| created_at | TEXT | 是 | — | — |
| status | TEXT | 是 | — | — |
| organization_type | TEXT | 是 | — | 'Other' |
| contact_email | TEXT | 否 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|

索引（包含主鍵／唯一鍵自動索引）：
- `ux_organization_name`：(None)，unique=True，partial=False；`CREATE UNIQUE INDEX ux_organization_name ON organization(lower(trim(organization_name)))`

### organization_application

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| application_id | INTEGER | 是 | 1 | — |
| user_id | INTEGER | 是 | — | — |
| organization_name | TEXT | 是 | — | — |
| organization_type | TEXT | 是 | — | — |
| description | TEXT | 是 | — | — |
| applicant_position | TEXT | 是 | — | — |
| qualification | TEXT | 是 | — | — |
| contact_email | TEXT | 是 | — | — |
| verification_note | TEXT | 是 | — | '' |
| organization_id | INTEGER | 否 | — | — |
| status | TEXT | 是 | — | 'Pending' |
| created_at | TEXT | 是 | — | — |
| reviewed_at | TEXT | 否 | — | — |
| reviewed_by | INTEGER | 否 | — | — |
| review_note | TEXT | 是 | — | '' |
| withdrawn_at | TEXT | 否 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| reviewed_by | user_account(user_id) | RESTRICT | RESTRICT |
| organization_id | organization(organization_id) | RESTRICT | RESTRICT |
| user_id | user_account(user_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_org_application_status_time`：(status, created_at)，unique=False，partial=False；`CREATE INDEX ix_org_application_status_time ON organization_application(status,created_at)`
- `ix_org_application_user_time`：(user_id, created_at)，unique=False，partial=False；`CREATE INDEX ix_org_application_user_time ON organization_application(user_id,created_at)`
- `ux_org_application_result`：(organization_id)，unique=True，partial=True；`CREATE UNIQUE INDEX ux_org_application_result ON organization_application(organization_id)
 WHERE organization_id IS NOT NULL`
- `ux_org_application_pending_name`：(None)，unique=True，partial=True；`CREATE UNIQUE INDEX ux_org_application_pending_name
 ON organization_application(lower(trim(organization_name))) WHERE status='Pending'`

### organization_closure_request

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| request_id | INTEGER | 是 | 1 | — |
| user_id | INTEGER | 是 | — | — |
| organization_id | INTEGER | 是 | — | — |
| reason | TEXT | 是 | — | — |
| status | TEXT | 是 | — | 'Pending' |
| created_at | TEXT | 是 | — | — |
| reviewed_at | TEXT | 否 | — | — |
| reviewed_by | INTEGER | 否 | — | — |
| review_note | TEXT | 是 | — | '' |
| withdrawn_at | TEXT | 否 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| reviewed_by | user_account(user_id) | RESTRICT | RESTRICT |
| organization_id | organization(organization_id) | RESTRICT | RESTRICT |
| user_id | user_account(user_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_closure_status_time`：(status, created_at)，unique=False，partial=False；`CREATE INDEX ix_closure_status_time ON organization_closure_request(status,created_at)`
- `ux_closure_pending`：(organization_id)，unique=True，partial=True；`CREATE UNIQUE INDEX ux_closure_pending ON organization_closure_request(organization_id) WHERE status='Pending'`

### organization_member

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| organization_id | INTEGER | 是 | 1 | — |
| user_id | INTEGER | 是 | 2 | — |
| member_role | TEXT | 是 | — | — |
| joined_at | TEXT | 是 | — | — |
| status | TEXT | 是 | — | 'Active' |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| user_id | user_account(user_id) | RESTRICT | RESTRICT |
| organization_id | organization(organization_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_member_user`：(user_id, member_role)，unique=False，partial=False；`CREATE INDEX ix_member_user ON organization_member(user_id,member_role)`
- `sqlite_autoindex_organization_member_1`：(organization_id, user_id)，unique=True，partial=False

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
| reviewed_by | user_account(user_id) | RESTRICT | RESTRICT |
| organization_id | organization(organization_id) | RESTRICT | RESTRICT |
| user_id | user_account(user_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_request_status_time`：(status, created_at)，unique=False，partial=False；`CREATE INDEX ix_request_status_time ON organization_request(status,created_at)`
- `ix_request_pending_name`：(user_id, None)，unique=True，partial=True；`CREATE UNIQUE INDEX ix_request_pending_name ON organization_request(user_id,lower(organization_name)) WHERE status='Pending' AND organization_id IS NULL`
- `ix_request_pending_org`：(user_id, organization_id)，unique=True，partial=True；`CREATE UNIQUE INDEX ix_request_pending_org ON organization_request(user_id,organization_id) WHERE status='Pending' AND organization_id IS NOT NULL`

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
| event_id | event(event_id) | RESTRICT | RESTRICT |
| user_id | user_account(user_id) | RESTRICT | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `ix_reg_event_status`：(event_id, status)，unique=False，partial=False；`CREATE INDEX ix_reg_event_status ON registration(event_id,status)`
- `sqlite_autoindex_registration_1`：(user_id, event_id)，unique=True，partial=False

### role

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| role_id | INTEGER | 是 | 1 | — |
| role_name | TEXT | 是 | — | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|

索引（包含主鍵／唯一鍵自動索引）：
- `sqlite_autoindex_role_1`：(role_name)，unique=True，partial=False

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
- `sqlite_autoindex_user_account_1`：(email)，unique=True，partial=False

### user_role

| 欄位 | 型別 | 必填 | PK 順位 | 預設 |
|---|---|---|---|---|
| user_id | INTEGER | 是 | 1 | — |
| role_id | INTEGER | 是 | 2 | — |

| FK 欄位 | 參照表 | DELETE | UPDATE |
|---|---|---|---|
| role_id | role(role_id) | RESTRICT | RESTRICT |
| user_id | user_account(user_id) | CASCADE | RESTRICT |

索引（包含主鍵／唯一鍵自動索引）：
- `sqlite_autoindex_user_role_1`：(user_id, role_id)，unique=True，partial=False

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

-- The API authorizes the current actor. The database checks organization eligibility.
DROP TRIGGER IF EXISTS event_publish;
CREATE TRIGGER event_publish BEFORE UPDATE ON event
WHEN NEW.status='Published' BEGIN
    SELECT RAISE(ABORT,'已發布活動至少需要一個啟用中的分類') WHERE NOT EXISTS (
        SELECT 1 FROM event_category ec JOIN category c USING(category_id)
        WHERE ec.event_id=NEW.event_id AND c.is_active=1);
    SELECT RAISE(ABORT,'組織目前無法發布或維持已發布活動')
        WHERE NEW.organization_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM organization o
        JOIN organization_member m USING(organization_id)
        JOIN user_account u USING(user_id)
        WHERE o.organization_id=NEW.organization_id
          AND (o.status='Approved' OR (o.status='Closing' AND OLD.status='Published'
               AND OLD.organization_id=NEW.organization_id))
          AND m.member_role='Manager' AND m.status='Active' AND u.account_status='Active');
END;
```
