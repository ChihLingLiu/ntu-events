"""Run the P7 analyses against an initialized NTU Events data directory."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # 專案根目錄，供 import db、api 等模組
import json
from contextlib import closing

import api
import db


CAPACITY_BY_CATEGORY = """
WITH counts AS (
    SELECT event_id, COUNT(*) AS confirmed
    FROM registration WHERE status='Confirmed' GROUP BY event_id
), capacity AS (
    SELECT e.event_id, e.capacity, COALESCE(r.confirmed, 0) AS confirmed
    FROM event e LEFT JOIN counts r USING(event_id)
    WHERE e.status='Published' AND e.registration_type='Internal'
      AND e.end_time >= :start AND e.end_time <= :now AND e.capacity > 0
)
SELECT c.category_id, c.category_name, COUNT(a.event_id) AS event_count,
       ROUND(100 * AVG(1.0 * a.confirmed / a.capacity), 2) AS avg_utilization_pct,
       ROUND(100 * AVG(a.confirmed >= a.capacity), 2) AS full_event_pct
FROM category c LEFT JOIN event_category ec USING(category_id)
LEFT JOIN capacity a USING(event_id)
GROUP BY c.category_id ORDER BY c.category_id
"""

ORGANIZATION_PERFORMANCE = """
WITH events AS (
    SELECT event_id, organization_id FROM event
    WHERE status='Published' AND start_time >= :start AND start_time <= :now
), members AS (
    SELECT m.organization_id, m.user_id
    FROM organization_member m JOIN user_account u USING(user_id)
    WHERE m.status='Active' AND u.account_status='Active'
), member_totals AS (
    SELECT organization_id, COUNT(*) AS active_members FROM members GROUP BY organization_id
), results AS (
    SELECT e.organization_id, COUNT(DISTINCT e.event_id) AS event_count,
           COUNT(r.registration_id) AS confirmed,
           COUNT(DISTINCT m.user_id) AS participating_members
    FROM events e LEFT JOIN registration r ON r.event_id=e.event_id AND r.status='Confirmed'
    LEFT JOIN members m ON m.organization_id=e.organization_id AND m.user_id=r.user_id
    GROUP BY e.organization_id
)
SELECT o.organization_id, o.organization_name,
       COALESCE(r.event_count, 0) AS event_count,
       COALESCE(r.confirmed, 0) AS confirmed,
       COALESCE(m.active_members, 0) AS active_members,
       COALESCE(r.participating_members, 0) AS participating_members,
       ROUND(100.0 * COALESCE(r.participating_members, 0) / NULLIF(m.active_members, 0), 2)
           AS member_participation_pct,
       DENSE_RANK() OVER (ORDER BY COALESCE(r.confirmed, 0) DESC) AS registration_rank
FROM organization o LEFT JOIN results r USING(organization_id)
LEFT JOIN member_totals m USING(organization_id)
ORDER BY registration_rank, o.organization_id
"""

MONTHLY_TRENDS = """
WITH RECURSIVE months(month) AS (
    SELECT date(:start)
    UNION ALL SELECT date(month,'+1 month') FROM months WHERE date(month,'+1 month') < date(:end)
), activity AS (
    SELECT date(start_time,'start of month') AS month, COUNT(*) AS events FROM event
    WHERE status='Published' AND start_time >= :start AND start_time < :end GROUP BY 1
), signups AS (
    SELECT date(r.registered_at,'start of month') AS month, COUNT(*) AS registrations
    FROM registration r JOIN event e USING(event_id)
    WHERE r.status='Confirmed' AND e.status='Published'
      AND r.registered_at >= :start AND r.registered_at < :end GROUP BY 1
), trends AS (
    SELECT month, COALESCE(a.events, 0) AS events, COALESCE(s.registrations, 0) AS registrations,
           LAG(COALESCE(s.registrations, 0)) OVER (ORDER BY month) AS previous_registrations,
           AVG(COALESCE(s.registrations, 0)) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
               AS moving_average
    FROM months LEFT JOIN activity a USING(month) LEFT JOIN signups s USING(month)
)
SELECT month, events, registrations,
       ROUND(100.0 * (registrations - previous_registrations) / NULLIF(previous_registrations, 0), 2)
           AS registration_growth_pct,
       ROUND(moving_average, 2) AS registration_moving_avg_3m
FROM trends ORDER BY month
"""

APPLICATION_REVIEW = """
WITH cohort AS (
    SELECT organization_id, status, created_at, reviewed_at
    FROM membership_application WHERE created_at >= :start AND created_at <= :now
)
SELECT o.organization_id, o.organization_name, COUNT(a.organization_id) AS submitted,
       COUNT(CASE WHEN a.status IN ('Approved','Rejected') THEN 1 END) AS decided,
       COUNT(CASE WHEN a.status='Approved' THEN 1 END) AS approved,
       ROUND(100.0 * COUNT(CASE WHEN a.status='Approved' THEN 1 END)
             / NULLIF(COUNT(CASE WHEN a.status IN ('Approved','Rejected') THEN 1 END), 0), 2)
           AS approval_pct,
       ROUND(AVG(CASE WHEN a.status IN ('Approved','Rejected')
                 THEN (julianday(a.reviewed_at) - julianday(a.created_at)) * 24 END), 2) AS avg_review_hours,
       COUNT(CASE WHEN a.status='Pending' AND julianday(:now)-julianday(a.created_at) >= 7 THEN 1 END)
           AS overdue_pending
FROM organization o LEFT JOIN cohort a USING(organization_id)
GROUP BY o.organization_id ORDER BY overdue_pending DESC, o.organization_id
"""


def run(conn):
    current = api.now()
    month = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    start = month.replace(year=month.year - 1)
    params = {"start": api.stamp(start), "end": api.stamp(month), "now": api.stamp(current)}
    popular = api.Events(conn, None, None).browse({"sort": "popular", "page_size": 10})["events"]

    return {
        "period_taipei": params,
        "A1_popularity": [{"event_id": e["event_id"], "title": e["title"],
                           "unique_views": e["view_count"]} for e in popular],
        "A2_capacity_by_category": api.rows(conn, CAPACITY_BY_CATEGORY, params),
        "A3_organization_performance": api.rows(conn, ORGANIZATION_PERFORMANCE, params),
        "A4_monthly_trends": api.rows(conn, MONTHLY_TRENDS, params),
        "A5_application_review": api.rows(conn, APPLICATION_REVIEW, params),
    }


if __name__ == "__main__":
    with closing(db.connect()) as connection:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        print(json.dumps(run(connection), ensure_ascii=False, indent=2))
