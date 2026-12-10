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
        event["popularity_score"] = event["view_count"]
    return rows


def campus_event_page(conn, user, params, where, official):
    """Page the combined directory first, then hydrate only the local cards on that page."""
    p = dict(params, official_json=json.dumps(official), q=params.get("q", ""),
             filter_day=params.get("day_start", "")[:10],
             allow_external=int(not any(k in params for k in ("cid", "location", "location_type"))))
    catalog = f"""
        WITH local AS (
            SELECT e.event_id, e.start_time, e.end_time
            FROM event e LEFT JOIN venue v ON e.venue_id=v.venue_id WHERE {where}
        ), source AS (
            SELECT j.key AS idx, json_extract(j.value,'$.official_url') AS url,
                   json_extract(j.value,'$.title') AS title,
                   json_extract(j.value,'$.other_links') AS other_links,
                   json_extract(j.value,'$.start_date') AS start_day,
                   json_extract(j.value,'$.end_date') AS end_day
            FROM json_each(:official_json) j
        ), paired AS (
            SELECT s.*, (SELECT MIN(e.event_id) FROM event e
                         WHERE e.status='Published' AND e.registration_url IS NOT NULL AND (e.registration_url=s.url OR
                               e.registration_url IN (SELECT json_extract(value,'$.url')
                                                      FROM json_each(s.other_links)))) AS local_id
            FROM source s
        ), catalog AS (
            SELECT event_id, NULL AS idx, start_time, end_time FROM local
            WHERE event_id NOT IN (SELECT local_id FROM paired WHERE local_id IS NOT NULL)
            UNION ALL
            SELECT local_id, idx, start_day || 'T00:00:00', end_day || 'T23:59:59'
            FROM paired WHERE local_id IN (SELECT event_id FROM local) OR (
                :allow_external AND instr(lower(title || ' 臺大官方活動'), lower(:q)) > 0
                AND (:filter_day='' OR :filter_day BETWEEN start_day AND end_day))
        )
    """
    total = conn.execute(catalog + "SELECT COUNT(*) FROM catalog", p).fetchone()[0]
    page = conn.execute(catalog + """
        SELECT event_id, idx FROM catalog
        ORDER BY (end_time < :now), CASE WHEN end_time >= :now THEN start_time END,
                 CASE WHEN end_time < :now THEN start_time END DESC, event_id, idx
        LIMIT :size OFFSET :offset""", p).fetchall()
    ids = [r["event_id"] for r in page if r["event_id"] is not None]
    page_events = select_events(conn, user, dict(p, ids=json.dumps(ids)),
                                "e.event_id IN (SELECT value FROM json_each(:ids))") if ids else []
    local = {e["event_id"]: e for e in page_events}
    cards = []
    for row in page:
        card = local.get(row["event_id"], {})
        if row["idx"] is not None:
            card["official"] = official[row["idx"]]
        cards.append(card)
    return cards, total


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
