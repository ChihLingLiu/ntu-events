"""Read models for the shared event cards and management reports."""

import json


# Counts use separate indexed subqueries so an event's categories and favorites
# never multiply its registration count.
EVENT_SELECT = """
SELECT e.*, COALESCE(h.host_alias,u.user_name) AS creator_name, h.host_alias, o.organization_name, v.venue_name, v.address,
       EXISTS(SELECT 1 FROM event_audience a WHERE a.event_id=e.event_id) AS members_only,
       (SELECT COUNT(*) FROM registration r WHERE r.event_id=e.event_id
          AND r.status='Confirmed') AS confirmed_count,
       (SELECT COUNT(*) FROM favorite f WHERE f.event_id=e.event_id) AS favorite_count,
       (SELECT COUNT(*) FROM favorite f WHERE f.event_id=e.event_id
          AND f.created_at >= :week_start AND f.created_at <= :window_end) AS recent_favorites,
       recent_views(e.event_id) AS view_count,
       EXISTS(SELECT 1 FROM favorite f WHERE f.event_id=e.event_id
          AND f.user_id=:uid) AS is_favorite,
       (SELECT status FROM registration r WHERE r.event_id=e.event_id
          AND r.user_id=:uid) AS registration_status,
       (SELECT registered_at FROM registration r WHERE r.event_id=e.event_id
          AND r.user_id=:uid) AS registered_at
FROM event e JOIN user_account u ON u.user_id=e.created_by
LEFT JOIN event_host h ON h.event_id=e.event_id
LEFT JOIN organization o ON o.organization_id=e.organization_id
LEFT JOIN venue v ON v.venue_id=e.venue_id
"""


def can_manage(user, event):
    if not user:
        return False
    if event["organization_id"] is None:
        return event["created_by"] == user["user_id"]
    return any(o["organization_id"] == event["organization_id"]
               and o["member_role"] == "Manager" and o["status"] in ("Approved", "Closing")
               for o in user["organizations"])


def select_events(conn, user, params, where, order="e.event_id", limit=""):
    rows = [dict(row) for row in conn.execute(
        f"{EVENT_SELECT} WHERE {where} ORDER BY {order} {limit}", params)]
    if not rows:
        return []
    category_map = {event["event_id"]: [] for event in rows}
    for row in conn.execute("""
        SELECT ec.event_id,c.category_id,c.category_name,c.is_active
        FROM event_category ec JOIN category c USING(category_id)
        WHERE ec.event_id IN (SELECT value FROM json_each(?))
        ORDER BY c.category_id
    """, (json.dumps(list(category_map)),)):
        category = dict(row)
        category_map[category.pop("event_id")].append(category)
    for event in rows:
        event["categories"] = category_map[event["event_id"]]
        event["is_favorite"] = bool(event["is_favorite"])
        event["can_manage"] = can_manage(user, event)
        event["members_only"] = bool(event["members_only"])
        event["audience_eligible"] = not event["members_only"] or bool(user and any(
            o["organization_id"] == event["organization_id"] and o["status"] == "Approved" for o in user["organizations"]))
        event["is_creator"] = bool(user and event["created_by"] == user["user_id"])
        event["popularity_score"] = None if event["view_count"] is None else event["view_count"] + params["favorite_weight"] * event["recent_favorites"]
    return rows


def reports(conn, view_counts):
    def rows(sql):
        return [dict(r) for r in conn.execute(sql)]

    category_stats = rows("""
        WITH registrations AS (
          SELECT event_id,COUNT(*) n FROM registration WHERE status='Confirmed' GROUP BY event_id
        ), favorites AS (SELECT event_id,COUNT(*) n FROM favorite GROUP BY event_id)
        SELECT c.category_id,c.category_name,COUNT(e.event_id) event_count,
               COALESCE(SUM(r.n),0) confirmed_count,COALESCE(SUM(f.n),0) favorite_count
        FROM category c LEFT JOIN event_category ec ON c.category_id=ec.category_id
        LEFT JOIN event e ON e.event_id=ec.event_id AND e.status='Published'
        LEFT JOIN registrations r ON r.event_id=e.event_id LEFT JOIN favorites f ON f.event_id=e.event_id
        GROUP BY c.category_id ORDER BY confirmed_count DESC,c.category_id
    """)
    category_views = {}
    for r in conn.execute("""
        SELECT ec.category_id,ec.event_id FROM event_category ec
        JOIN event e USING(event_id) WHERE e.status='Published'"""):
        cid = r["category_id"]
        category_views[cid] = category_views.get(cid, 0) + view_counts.get(r["event_id"], 0)
    for category in category_stats:
        category["view_count"] = category_views.get(category["category_id"], 0)

    organization_stats = rows("""
        WITH counts AS (SELECT event_id,COUNT(*) n FROM registration
                        WHERE status='Confirmed' GROUP BY event_id)
        SELECT o.organization_id,o.organization_name,COUNT(e.event_id) event_count,
               COALESCE(SUM(c.n),0) confirmed_count
        FROM organization o LEFT JOIN event e ON e.organization_id=o.organization_id AND e.status='Published'
        LEFT JOIN counts c ON e.event_id=c.event_id GROUP BY o.organization_id
        ORDER BY confirmed_count DESC,o.organization_id
    """)
    capacity_stats = rows("""
        SELECT e.event_id,e.title,e.capacity,COUNT(r.registration_id) confirmed_count
        FROM event e LEFT JOIN registration r ON e.event_id=r.event_id AND r.status='Confirmed'
        WHERE e.status='Published' AND e.registration_type='Internal'
        GROUP BY e.event_id ORDER BY CAST(COUNT(r.registration_id) AS REAL)/e.capacity DESC,e.event_id LIMIT 20
    """)
    activity_summary = rows("""
        WITH reg AS (SELECT user_id,COUNT(*) n FROM registration WHERE status='Confirmed' GROUP BY user_id),
             fav AS (SELECT user_id,COUNT(*) n FROM favorite GROUP BY user_id)
        SELECT u.user_id,u.user_name,u.email,COALESCE(reg.n,0) registration_count,
               COALESCE(fav.n,0) favorite_count FROM user_account u
        LEFT JOIN reg ON reg.user_id=u.user_id LEFT JOIN fav ON fav.user_id=u.user_id
        ORDER BY COALESCE(reg.n,0)+COALESCE(fav.n,0) DESC,u.user_id LIMIT 30
    """)
    cancellation_stats = rows("""
        SELECT e.event_id,e.title,COUNT(r.registration_id) total,
          COALESCE(SUM(r.status='Confirmed'),0) confirmed,
          COALESCE(SUM(r.status='Cancelled'),0) cancelled,
          COALESCE(1.0*SUM(r.status='Cancelled')/NULLIF(COUNT(r.registration_id),0),0) cancelled_rate
        FROM event e LEFT JOIN registration r USING(event_id)
        WHERE e.registration_type='Internal'
        GROUP BY e.event_id ORDER BY cancelled_rate DESC,e.event_id
    """)
    monthly_stats = rows("""
        SELECT substr(r.registered_at,1,7) month,COUNT(*) total,
          SUM(r.status='Confirmed') confirmed,SUM(r.status='Cancelled') cancelled
        FROM registration r JOIN event e USING(event_id)
        WHERE e.registration_type='Internal'
        GROUP BY substr(r.registered_at,1,7) ORDER BY month DESC
    """)
    return dict(cancellation_stats=cancellation_stats, monthly_stats=monthly_stats, category_stats=category_stats, organization_stats=organization_stats,
                capacity_stats=capacity_stats, activity_summary=activity_summary)
