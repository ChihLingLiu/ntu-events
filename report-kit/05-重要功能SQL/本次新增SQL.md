> 由 `report-kit/report_kit.py` 於 2026-12-11 13:15 依目前程式自動產生，請勿手改；要更新就重跑腳本。

# 本次改版新增的 SQL（原文擷取）

以下直接取自 `api.py` 目前的程式碼，函式名稱與行號可用來在報告中標註出處。

## 首頁推薦（即將額滿 → 近期熱門 → 最快開始）

`api.py` 第 373 行，`Events.spotlight`

```python
    def spotlight(self):
        """Pick one event to feature on the home page: nearly full, else most viewed, else soonest."""
        p = dict(self.params, now=stamp(now()))
        seats = "(SELECT count(*) FROM registration r WHERE r.event_id=e.event_id AND r.status='Confirmed')"
        open_now = """e.status='Published' AND e.registration_type='Internal' AND e.start_time > :now
            AND e.registration_start <= :now AND e.registration_end > :now
            AND NOT EXISTS (SELECT 1 FROM event_audience a WHERE a.event_id=e.event_id)
            AND e.created_by <> :uid
            AND NOT EXISTS (SELECT 1 FROM registration r WHERE r.event_id=e.event_id AND r.user_id=:uid
                            AND r.status='Confirmed')"""
        found = select_events(self.conn, self.user, p,
                              f"{open_now} AND e.capacity > 1 AND {seats} < e.capacity AND {seats}*10 >= e.capacity*7",
                              f"{seats}*1.0/e.capacity DESC,e.start_time,e.event_id", "LIMIT 1")
        if found:
            return {"event": found[0], "reason": "almost_full"}
        self.recent_views(0)
        if self.analytics_available:
            found = select_events(self.conn, self.user, p, f"{open_now} AND recent_views(e.event_id) > 0",
                                  "recent_views(e.event_id) DESC,e.start_time,e.event_id", "LIMIT 1")
            if found:
                return {"event": found[0], "reason": "popular"}
        found = select_events(self.conn, self.user, p, open_now, "e.start_time,e.event_id", "LIMIT 1")
        return {"event": found[0] if found else None, "reason": "upcoming"}
```

## 主辦者移除報名者（改狀態，不刪除）

`api.py` 第 358 行，`Events.remove_attendee`

```python
    def remove_attendee(self, eid, uid):
        """The organiser cancels someone's place; the row is kept as Cancelled, never deleted."""
        e = self.get(eid)
        if not e["can_manage"]:
            raise ApiError(403, "只有活動主辦者可以移除報名者")
        if e["registration_type"] != "Internal":
            raise ApiError(409, "外部報名活動沒有站內名單")
        at = stamp(now())
        if e["end_time"] <= at:
            raise ApiError(409, "活動已結束，報名紀錄不可再異動")
        if not self.conn.execute("""UPDATE registration SET status='Cancelled',cancelled_at=?
                WHERE event_id=? AND user_id=? AND status='Confirmed'""", (at, eid, uid)).rowcount:
            raise ApiError(404, "找不到這筆有效報名")
        return {"event": self.get(eid)}
```

## 後台分頁共用函式

`api.py` 第 979 行，`paged`

```python
def paged(conn, sql, params, order, query, default_size=20):
    """Count and slice one filtered admin listing; the filter SQL is fixed text."""
    page, size = page_args(query, default_size)
    total = conn.execute(f"SELECT count(*) FROM ({sql})", params).fetchone()[0]
    items = rows(conn, f"SELECT * FROM ({sql}) ORDER BY {order} LIMIT :limit OFFSET :offset",
                 dict(params, limit=size, offset=(page - 1) * size))
    return dict(items=items, total=total, page=page, page_size=size)
```

## 後台：組織列表（含負責人、成員、活動數）

`api.py` 第 996 行，`admin_organizations`

```python
def admin_organizations(conn, query):
    params = dict(q=search_phrase(query), status=optional_enum(
        query, "status", ("Pending", "Approved", "Suspended", "Closing", "Closed")))
    result = paged(conn, """
        SELECT o.organization_id,o.organization_name,o.organization_type,o.description,o.status,o.created_at,
          (SELECT count(*) FROM organization_member m WHERE m.organization_id=o.organization_id
             AND m.status='Active') AS member_count,
          (SELECT count(*) FROM organization_member m WHERE m.organization_id=o.organization_id
             AND m.status='Active' AND m.member_role='Manager') AS manager_count,
          (SELECT group_concat(name,'、') FROM (SELECT u.user_name AS name FROM organization_member m
             JOIN user_account u USING(user_id) WHERE m.organization_id=o.organization_id
             AND m.status='Active' AND m.member_role='Manager' ORDER BY m.user_id LIMIT 3)) AS manager_names,
          (SELECT count(*) FROM event e WHERE e.organization_id=o.organization_id) AS event_count
        FROM organization o
        WHERE (:q='' OR instr(lower(o.organization_name),lower(:q))>0) AND (:status='' OR o.status=:status)
    """, params, "(status='Pending') DESC,organization_name,organization_id", query)
    result["organizations"] = result.pop("items")
    return result
```

## 後台：組織成員

`api.py` 第 1016 行，`admin_organization_members`

```python
def admin_organization_members(conn, oid, query):
    if not conn.execute("SELECT 1 FROM organization WHERE organization_id=?", (oid,)).fetchone():
        raise ApiError(404, "找不到這個組織")
    params = dict(oid=oid, q=search_phrase(query))
    result = paged(conn, """
        SELECT m.organization_id,m.user_id,m.member_role,m.joined_at,u.user_name,u.email,u.account_status
        FROM organization_member m JOIN user_account u USING(user_id)
        WHERE m.organization_id=:oid AND m.status='Active'
          AND (:q='' OR instr(lower(u.user_name),lower(:q))>0 OR instr(lower(u.email),lower(:q))>0)
    """, params, "(member_role='Manager') DESC,user_name,user_id", query)
    result["members"] = result.pop("items")
    return result
```

## 後台：帳號列表

`api.py` 第 1030 行，`admin_accounts`

```python
def admin_accounts(conn, query):
    params = dict(q=search_phrase(query), status=optional_enum(
        query, "status", ("Active", "Suspended", "Deactivated")))
    result = paged(conn, """
        SELECT u.user_id,u.user_name,u.email,u.account_status,u.created_at,
          EXISTS(SELECT 1 FROM user_role ur JOIN role r USING(role_id)
                 WHERE ur.user_id=u.user_id AND r.role_name='Admin') AS is_admin,
          (SELECT count(*) FROM organization_member m WHERE m.user_id=u.user_id AND m.status='Active') AS organization_count
        FROM user_account u WHERE u.email <> 'deleted:' || u.user_id
          AND (:q='' OR instr(lower(u.email),lower(:q))>0 OR instr(lower(u.user_name),lower(:q))>0)
          AND (:status='' OR u.account_status=:status)
    """, params, "user_id", query, default_size=25)
    result["accounts"] = result.pop("items")
    result["limit"] = result["page_size"]
    return result
```

## 後台：活動列表

`api.py` 第 1047 行，`admin_events`

```python
def admin_events(conn, query):
    params = dict(q=search_phrase(query), status=optional_enum(
        query, "status", ("Draft", "Published", "Cancelled", "Removed")))
    result = paged(conn, """
        SELECT e.event_id,e.title,e.status,e.start_time,e.registration_type,e.capacity,e.created_at,
          COALESCE(o.organization_name,h.host_alias,u.user_name) AS host_name,
          (SELECT count(*) FROM registration r WHERE r.event_id=e.event_id AND r.status='Confirmed') AS confirmed_count
        FROM event e JOIN user_account u ON u.user_id=e.created_by
        LEFT JOIN organization o ON o.organization_id=e.organization_id
        LEFT JOIN event_host h ON h.event_id=e.event_id
        WHERE (:q='' OR instr(lower(e.title),lower(:q))>0
               OR instr(lower(COALESCE(o.organization_name,h.host_alias,u.user_name)),lower(:q))>0)
          AND (:status='' OR e.status=:status)
    """, params, "created_at DESC,event_id DESC", query)
    result["events"] = result.pop("items")
    return result
```

## 後台：審核收件匣（三種申請 UNION ALL）

`api.py` 第 1065 行，`admin_applications`

```python
def admin_applications(conn, query):
    """One review inbox over the three admin-reviewed request tables, told apart by kind."""
    params = dict(kind=optional_enum(query, "kind", ("creation", "closure", "legacy")),
                  status=optional_enum(query, "status", ("Pending", "Approved", "Rejected", "Withdrawn")),
                  q=search_phrase(query))
    result = paged(conn, """
        SELECT * FROM (
          SELECT 'creation' AS kind,a.application_id AS id,a.organization_name,a.user_id,
            u.user_name AS applicant_name,u.email AS applicant_email,a.description AS summary,
            a.organization_type,a.applicant_position,a.qualification,a.contact_email,a.verification_note,
            a.status,a.created_at,a.review_note
          FROM organization_application a JOIN user_account u USING(user_id)
          UNION ALL
          SELECT 'closure',r.request_id,o.organization_name,r.user_id,u.user_name,u.email,r.reason,
            NULL,NULL,NULL,NULL,NULL,r.status,r.created_at,r.review_note
          FROM organization_closure_request r JOIN organization o USING(organization_id)
          JOIN user_account u USING(user_id)
          UNION ALL
          SELECT 'legacy',r.request_id,r.organization_name,r.user_id,u.user_name,u.email,r.reason,
            NULL,NULL,NULL,NULL,NULL,r.status,r.created_at,r.review_note
          FROM organization_request r JOIN user_account u USING(user_id))
        WHERE (:kind='' OR kind=:kind) AND (:status='' OR status=:status)
          AND (:q='' OR instr(lower(organization_name),lower(:q))>0
               OR instr(lower(applicant_name),lower(:q))>0 OR instr(lower(applicant_email),lower(:q))>0)
    """, params, "(status='Pending') DESC,created_at DESC,id DESC", query)
    result["applications"] = result.pop("items")
    return result
```

