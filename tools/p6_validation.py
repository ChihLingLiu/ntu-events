"""Audit a generated snapshot without altering either logical store."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # 專案根目錄，供 import db、api 等模組
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import analytics
from db import TAIPEI, stamp

# The latest history row at the action time establishes membership eligibility.
ACTIVE_MEMBER = """EXISTS (SELECT 1 FROM membership_history h
    WHERE h.history_id=(SELECT prev.history_id FROM membership_history prev
        WHERE prev.organization_id=e.organization_id AND prev.user_id=r.user_id AND prev.changed_at<=r.registered_at
        ORDER BY prev.changed_at DESC,prev.history_id DESC LIMIT 1)
    AND h.to_status='Active')"""

CHECKS = {
    "schema_and_connection": """SELECT 1 WHERE (SELECT user_version FROM pragma_user_version)<>7
        OR (SELECT foreign_keys FROM pragma_foreign_keys)<>1""",
    "account_uniqueness": """SELECT 1 FROM user_account GROUP BY email COLLATE NOCASE HAVING count(*)>1
        UNION ALL SELECT 1 FROM user_account GROUP BY user_name HAVING count(*)>1""",
    "participation_uniqueness": """SELECT 1 FROM registration GROUP BY user_id,event_id HAVING count(*)>1
        UNION ALL SELECT 1 FROM favorite GROUP BY user_id,event_id HAVING count(*)>1
        UNION ALL SELECT 1 FROM organization_member GROUP BY user_id,organization_id HAVING count(*)>1""",
    "role_separation": """SELECT 1 FROM organization_member m JOIN user_role ur USING(user_id)
        JOIN role ro USING(role_id) WHERE ro.role_name='Admin'""",
    "effective_manager": """SELECT 1 FROM organization o WHERE o.status IN ('Approved','Closing')
        AND NOT EXISTS (SELECT 1 FROM organization_member m JOIN user_account u USING(user_id)
            WHERE m.organization_id=o.organization_id AND m.member_role='Manager' AND m.status='Active'
              AND u.account_status='Active')""",
    "history_matches_current_membership": """SELECT 1 FROM organization_member m WHERE NOT EXISTS (
        SELECT 1 FROM membership_history h WHERE h.history_id=(SELECT prev.history_id FROM membership_history prev
            WHERE prev.organization_id=m.organization_id AND prev.user_id=m.user_id
            ORDER BY prev.changed_at DESC,prev.history_id DESC LIMIT 1)
        AND h.to_role=m.member_role AND h.to_status=m.status)""",
    "history_chain": """WITH chain AS (
        SELECT h.*,lag(to_role) OVER history AS previous_role,lag(to_status) OVER history AS previous_status
        FROM membership_history h WINDOW history AS
            (PARTITION BY organization_id,user_id ORDER BY changed_at,history_id))
        SELECT 1 FROM chain WHERE from_role IS NOT previous_role OR from_status IS NOT previous_status""",
    "member_period": """SELECT 1 FROM membership_history h JOIN organization o USING(organization_id)
        JOIN user_account u ON u.user_id=h.user_id
        WHERE h.changed_at<max(o.created_at,u.created_at) OR h.changed_at>?
          OR (h.change_type='Left' AND h.actor_id<>h.user_id)""",
    "application_dates": """SELECT 1 FROM organization_application WHERE max(created_at,coalesce(reviewed_at,created_at),
            coalesce(withdrawn_at,created_at))>?
        UNION ALL SELECT 1 FROM membership_application WHERE max(created_at,coalesce(reviewed_at,created_at),
            coalesce(withdrawn_at,created_at))>?
        UNION ALL SELECT 1 FROM organization_closure_request WHERE max(created_at,coalesce(reviewed_at,created_at),
            coalesce(withdrawn_at,created_at))>?""",
    "creation_decision": """SELECT 1 FROM organization_application a LEFT JOIN organization o USING(organization_id)
        WHERE (a.reviewed_by IS NOT NULL AND a.reviewed_by NOT IN (
                  SELECT user_id FROM user_role JOIN role USING(role_id) WHERE role_name='Admin'))
           OR (a.status='Approved' AND (
               o.organization_name<>a.organization_name OR o.organization_type<>a.organization_type OR o.created_at<>a.reviewed_at OR
               (SELECT count(*) FROM membership_history h WHERE h.organization_application_id=a.application_id
                AND h.organization_id=a.organization_id AND h.user_id=a.user_id AND h.to_role='Manager'
                AND h.change_type='Joined' AND h.actor_id=a.reviewed_by AND h.changed_at=a.reviewed_at)<>1))
        UNION ALL SELECT 1 FROM membership_history h JOIN organization_application a
            ON a.application_id=h.organization_application_id
            WHERE a.status<>'Approved' OR h.user_id<>a.user_id OR h.organization_id<>a.organization_id
              OR h.actor_id<>a.reviewed_by OR h.changed_at<>a.reviewed_at OR h.change_type<>'Joined' OR h.to_role<>'Manager'""",
    "membership_decision": """SELECT 1 FROM membership_application a
        WHERE (a.reviewed_by IS NOT NULL AND NOT EXISTS (SELECT 1 FROM membership_history h
            WHERE h.history_id=(SELECT prev.history_id FROM membership_history prev
                WHERE prev.organization_id=a.organization_id AND prev.user_id=a.reviewed_by
                  AND prev.changed_at<=a.reviewed_at ORDER BY prev.changed_at DESC,prev.history_id DESC LIMIT 1)
              AND h.to_role='Manager' AND h.to_status='Active')
            AND NOT EXISTS (SELECT 1 FROM organization_closure_request c
                WHERE c.organization_id=a.organization_id AND c.status='Approved' AND a.status='Rejected'
                  AND c.reviewed_at=a.reviewed_at AND c.reviewed_by=a.reviewed_by AND a.review_note='組織已關閉'))
        OR (a.status='Approved' AND (SELECT count(*) FROM membership_history h WHERE h.membership_application_id=a.application_id
            AND h.organization_id=a.organization_id AND h.user_id=a.user_id AND h.to_role=a.target_role
            AND h.actor_id=a.reviewed_by AND h.changed_at=a.reviewed_at
            AND h.change_type=CASE WHEN a.application_type='Promotion' THEN 'Promoted' ELSE 'Joined' END)<>1)
        OR (a.application_type='Promotion' AND NOT EXISTS (SELECT 1 FROM membership_history h
            WHERE h.history_id=(SELECT prev.history_id FROM membership_history prev
                WHERE prev.organization_id=a.organization_id AND prev.user_id=a.user_id
                  AND prev.changed_at<=a.created_at ORDER BY prev.changed_at DESC,prev.history_id DESC LIMIT 1)
              AND h.to_role='Member' AND h.to_status='Active'))
        OR (a.application_type='Join' AND EXISTS (SELECT 1 FROM membership_history h
            WHERE h.organization_id=a.organization_id AND h.user_id=a.user_id AND h.changed_at<a.created_at
              AND h.to_status='Active'))
        UNION ALL SELECT 1 FROM membership_history h JOIN membership_application a
            ON a.application_id=h.membership_application_id
            WHERE a.status<>'Approved' OR h.user_id<>a.user_id OR h.organization_id<>a.organization_id
              OR h.actor_id<>a.reviewed_by OR h.changed_at<>a.reviewed_at OR h.to_role<>a.target_role""",
    "closure_lifecycle": """SELECT 1 FROM organization_closure_request c JOIN organization o USING(organization_id)
        WHERE o.status<>CASE c.status WHEN 'Approved' THEN 'Closed' WHEN 'Pending' THEN 'Closing' ELSE 'Approved' END
        OR (c.status='Approved' AND (
            EXISTS(SELECT 1 FROM event e WHERE e.organization_id=c.organization_id AND e.status='Published'
                   AND e.end_time>c.reviewed_at)
            OR EXISTS(SELECT 1 FROM membership_application a WHERE a.organization_id=c.organization_id AND a.status='Pending')))
        OR (c.status IN ('Pending','Approved') AND EXISTS (
            SELECT 1 FROM membership_application a WHERE a.organization_id=c.organization_id
            AND (a.created_at>=c.created_at OR a.status='Approved' AND a.reviewed_at>=c.created_at)))
        OR (c.reviewed_by IS NOT NULL AND c.reviewed_by NOT IN (
            SELECT user_id FROM user_role JOIN role USING(role_id) WHERE role_name='Admin'))
        OR NOT EXISTS (SELECT 1 FROM membership_history h WHERE h.history_id=(
           SELECT prev.history_id FROM membership_history prev WHERE prev.organization_id=c.organization_id
                AND prev.user_id=c.user_id AND prev.changed_at<=c.created_at
           ORDER BY prev.changed_at DESC,prev.history_id DESC LIMIT 1)
           AND h.to_role='Manager' AND h.to_status='Active')""",
    "event_dates_and_ownership": """SELECT 1 FROM event e JOIN user_account u ON u.user_id=e.created_by
        WHERE e.created_at<u.created_at OR NOT (e.created_at<=e.registration_start AND
            e.registration_start<e.registration_end AND e.registration_end<=e.start_time AND e.start_time<e.end_time)
        OR NOT EXISTS (SELECT 1 FROM event_category ec JOIN category c USING(category_id)
            WHERE ec.event_id=e.event_id AND c.is_active=1)
        OR (e.organization_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM membership_history h
            WHERE h.history_id=(SELECT prev.history_id FROM membership_history prev
                WHERE prev.organization_id=e.organization_id AND prev.user_id=e.created_by AND prev.changed_at<=e.created_at
                ORDER BY prev.changed_at DESC,prev.history_id DESC LIMIT 1)
              AND h.to_role='Manager' AND h.to_status='Active'))""",
    "capacity": """SELECT 1 FROM registration r JOIN event e USING(event_id)
        WHERE r.status='Confirmed' GROUP BY r.event_id HAVING count(*)>e.capacity""",
    "registration_eligibility_and_dates": f"""SELECT 1 FROM registration r JOIN event e USING(event_id)
        JOIN user_account u ON u.user_id=r.user_id
        LEFT JOIN event_cancellation c USING(event_id) LEFT JOIN event_audience audience USING(event_id)
        LEFT JOIN organization_closure_request closure ON closure.organization_id=e.organization_id AND closure.status='Approved'
        WHERE e.created_by=r.user_id OR e.registration_type<>'Internal' OR e.status IN ('Draft','Removed')
          OR u.account_status<>'Active' OR r.registered_at<u.created_at
          OR r.registered_at<e.registration_start OR r.registered_at>=e.registration_end OR r.registered_at>?
          OR (r.cancelled_at IS NOT NULL AND (r.cancelled_at<r.registered_at OR r.cancelled_at>?))
          OR EXISTS(SELECT 1 FROM user_role ur JOIN role USING(role_id) WHERE ur.user_id=r.user_id AND role_name='Admin')
          OR (e.status='Cancelled' AND (c.event_id IS NULL OR r.registered_at>=c.cancelled_at))
          OR (closure.request_id IS NOT NULL AND r.registered_at>=closure.created_at)
          OR (audience.event_id IS NOT NULL AND NOT {ACTIVE_MEMBER})""",
    "event_cancellation": """SELECT 1 FROM event e LEFT JOIN event_cancellation c USING(event_id)
        WHERE (e.status='Cancelled')<>(c.event_id IS NOT NULL)
          OR c.cancelled_at<e.created_at OR c.cancelled_at>? OR c.cancelled_by<>e.created_by""",
    "favorite_dates": """SELECT 1 FROM favorite f JOIN event e USING(event_id) JOIN user_account u USING(user_id)
        WHERE f.created_at<max(e.created_at,u.created_at) OR f.created_at>?""",
}


def rows_as_dict(conn, sql):
    return dict(conn.execute(sql))


def relation_checksum(conn, tables):
    digest = hashlib.sha256()
    for table in tables:
        digest.update(table.encode())
        for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid'):
            values = list(row)
            # Existing demo credentials use independently salted password hashes.
            if table == "user_account" and values[0] <= 4:
                values[3] = "<demo credential>"
            digest.update((json.dumps(values, ensure_ascii=False) + "\n").encode())
    return digest.hexdigest()


def validate_views(directory, anchor, users, events, membership):
    total, recent = 0, 0
    counts = Counter()
    sample_seen = set()
    sample_event = max(events)  # One repeat/diversity check without storing all pairs.
    sample_repeats = 0
    digest = 0
    first = anchor - timedelta(days=7)
    with analytics._database(create=False, directory=directory) as store:
        if store.get(b"seed/version") != b"1":
            raise ValueError("DBM 缺少完成標記")
        for key in store.keys():
            if key == b"seed/version" or key.startswith(b"index/day"):
                continue
            raw = store[key]
            recorded, kind, eid, identifier = analytics.decode_record(key.decode(), raw.decode())
            when = recorded.astimezone(TAIPEI).replace(tzinfo=None)
            uid = users.get(identifier)
            if kind != "view" or eid not in events or uid is None:
                raise ValueError(f"DBM 瀏覽參照不合法：{key!r}")
            created, stop, organization, is_restricted, state = events[eid]
            if state in ("Draft", "Removed") or not created <= stamp(when) <= min(stop, stamp(anchor)):
                raise ValueError(f"DBM 瀏覽時間或活動狀態不合法：{key!r}")
            if is_restricted and not any(lo <= stamp(when) and (hi is None or stamp(when) < hi)
                                         for lo, hi in membership.get((organization, uid), ())):
                raise ValueError(f"DBM 瀏覽者缺少當時的成員資格：{key!r}")
            total += 1
            recent += when >= first
            counts[eid] += 1
            if eid == sample_event:
                sample_repeats += uid in sample_seen
                sample_seen.add(uid)
            digest = (digest + int.from_bytes(hashlib.sha256(key + b"\0" + raw).digest(), "big")) % (1 << 256)
    return dict(total=total, recent_7_days=recent, older=total-recent, event_count=len(counts),
                top_5_events=counts.most_common(5), sample_event=sample_event,
                sample_distinct_viewers=len(sample_seen), sample_repeated_views=sample_repeats,
                logical_sha256_sum=f"{digest:064x}")


def validate(directory, anchor):
    directory = Path(directory)
    uri = (directory / "events.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        integrity = list(conn.execute("PRAGMA integrity_check"))
        foreign = list(conn.execute("PRAGMA foreign_key_check"))
        if integrity != [("ok",)] or foreign:
            raise ValueError(f"SQLite 完整性驗證失敗：{integrity}, {foreign[:5]}")
        violations = {}
        for name, query in CHECKS.items():
            params = (stamp(anchor),) * query.count("?")
            violations[name] = conn.execute(f"SELECT count(*) FROM ({query})", params).fetchone()[0]
        if any(violations.values()):
            raise ValueError(f"SQLite 業務規則驗證失敗：{violations}")
        names = [name for name, in conn.execute("""SELECT name FROM sqlite_master
                 WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name""")]
        tables = {name: conn.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0] for name in names}
        users = {analytics.visitor_key(f"u:{uid}"): uid for uid, in conn.execute(
            "SELECT user_id FROM user_account WHERE account_status='Active'")}
        events = {eid: tuple(rest) for eid, *rest in conn.execute("""
            SELECT e.event_id,e.created_at,coalesce(c.cancelled_at,e.end_time),e.organization_id,
                   a.event_id IS NOT NULL,e.status FROM event e LEFT JOIN event_audience a USING(event_id)
                   LEFT JOIN event_cancellation c USING(event_id)""")}
        intervals = defaultdict(list)
        for oid, uid, state, at, end in conn.execute("""SELECT organization_id,user_id,to_status,changed_at,
            lead(changed_at) OVER (PARTITION BY organization_id,user_id ORDER BY changed_at,history_id)
            FROM membership_history"""):
            if state == "Active":
                intervals[oid, uid].append((at, end))
        distribution = {
            table: rows_as_dict(conn, f"SELECT {column},count(*) FROM {table} GROUP BY {column}")
            for table, column in (("event", "status"), ("organization", "status"), ("organization_member", "status"),
                                 ("registration", "status"), ("membership_history", "change_type"),
                                 ("organization_application", "status"), ("membership_application", "status"),
                                 ("organization_closure_request", "status"))
        }
        distribution["events_by_month"] = rows_as_dict(conn, """SELECT substr(start_time,1,7),count(*) FROM event GROUP BY 1""")
        distribution["registrations_by_month"] = rows_as_dict(conn, """SELECT substr(registered_at,1,7),count(*) FROM registration GROUP BY 1""")
        distribution["events_by_category"] = rows_as_dict(conn, """SELECT category_name,count(*) FROM event_category
                                                           JOIN category USING(category_id) GROUP BY 1""")
        distribution["seat_utilization"] = rows_as_dict(conn, """WITH counts AS (
            SELECT e.event_id,e.capacity,count(r.registration_id) AS confirmed FROM event e LEFT JOIN registration r
                ON r.event_id=e.event_id AND r.status='Confirmed'
            WHERE e.registration_type='Internal' AND e.status IN ('Published','Cancelled') GROUP BY e.event_id)
            SELECT CASE WHEN confirmed=0 THEN 'empty' WHEN confirmed=capacity THEN 'full' ELSE 'partial' END, count(*)
            FROM counts GROUP BY 1""")
        distribution["largest_organizations"] = dict(conn.execute("""SELECT organization_id,count(*) FROM organization_member
            WHERE status='Active' GROUP BY 1 ORDER BY 2 DESC,1 LIMIT 5"""))
        distribution["membership_review_days"] = list(conn.execute("""SELECT min(julianday(reviewed_at)-julianday(created_at)),
            round(avg(julianday(reviewed_at)-julianday(created_at)),2),max(julianday(reviewed_at)-julianday(created_at))
            FROM membership_application WHERE reviewed_at IS NOT NULL""").fetchone())
        relation = relation_checksum(conn, names)
    views = validate_views(directory, anchor, users, events, intervals)
    return dict(tables=tables, views=views, distribution=distribution, integrity_check="ok", foreign_key_violations=0,
                violations=violations, relational_sha256=relation,
                bytes={p.name: p.stat().st_size for p in sorted(directory.iterdir())
                       if p.name == "events.sqlite3" or p.name.startswith("behavior")})
