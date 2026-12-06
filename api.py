"""Application API. One SQLite connection per request; all writes commit together."""

import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import analytics
import db
from event_queries import can_manage, reports, select_events

ZONE = db.TAIPEI
SESSION_LIFETIME = 12 * 3600
_sessions = {}
_session_lock = threading.Lock()


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(ZONE).replace(tzinfo=None)


def stamp(t):
    return t.isoformat(timespec="seconds")


def text_field(body, key, max_length, required=True, trim=True):
    val = body.get(key)
    if val is None and not required:
        return None
    if not isinstance(val, str):
        raise ApiError(400, f"請填寫 {key}")
    if trim:
        val = val.strip()
    if (required and not val) or len(val) > max_length or "\x00" in val:
        raise ApiError(400, f"{key} 的內容或長度不正確")
    return val


def number(val, name):
    if type(val) is int or (isinstance(val, str) and re.fullmatch(r"[0-9]{1,18}", val)):
        result = int(val)
        if 1 <= result <= 2**63-1:
            return result
    raise ApiError(400, f"{name} 必須是正整數")


def enum(body, key, allowed):
    value = body.get(key)
    if value not in allowed:
        raise ApiError(400, f"{key} 的選項不正確")
    return value


def boolean(body, key):
    val = body.get(key)
    if type(val) is not bool:
        raise ApiError(400, f"{key} 必須是布林值")
    return val


def url_field(body, name):
    url = text_field(body, name, 500)
    try:
        parts = urlsplit(url)
        if parts.scheme in ("https", "http") and parts.hostname and not any(
                ch.isspace() or ch == "\\" or ord(ch) < 32 for ch in url):
            return url
    except ValueError:
        pass
    raise ApiError(400, "請提供有效的 HTTP 或 HTTPS 網址")


def timestamp(body, name):
    raw = text_field(body, name, 19)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?", raw):
        try:
            return stamp(datetime.fromisoformat(raw))
        except ValueError:
            pass
    raise ApiError(400, f"{name} 的日期時間格式不正確")


def email_field(b):
    email = text_field(b, "email", 255).lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ApiError(400, "電子郵件格式不正確")
    return email


def rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params)]


def user_profile(conn, uid):
    if not uid:
        return None
    r = conn.execute("""
        SELECT u.user_id,u.user_name,u.email,EXISTS(
          SELECT 1 FROM user_role ur JOIN role r USING(role_id)
          WHERE ur.user_id=u.user_id AND r.role_name='Admin') AS is_admin
        FROM user_account u WHERE user_id=? AND account_status='Active'
    """, (uid,)).fetchone()
    if not r:
        return None
    user = dict(r)
    user["is_admin"] = bool(user["is_admin"])
    user["organizations"] = rows(conn, """
        SELECT o.organization_id,o.organization_name,o.status,m.member_role
        FROM organization_member m JOIN organization o USING(organization_id)
        WHERE m.user_id=? ORDER BY o.organization_id""", (uid,))
    return user


def session_user(token):
    with _session_lock:
        item = _sessions.get(token)
        if item and item[1] > time.monotonic():
            return item[0]
        _sessions.pop(token, None)
    return None


def session_response(conn, uid, old_token):
    token = secrets.token_urlsafe(32)
    with _session_lock:
        t = time.monotonic()
        for key in [k for k, (_, end) in _sessions.items() if end <= t]:
            del _sessions[key]
        _sessions.pop(old_token, None)
        _sessions[token] = (uid, t + SESSION_LIFETIME)
    return 200, {"user": user_profile(conn, uid)}, {
        "Set-Cookie": f"ntu_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_LIFETIME}"}


def auth(conn, path, body, token):
    if path == "/api/logout":
        with _session_lock:
            _sessions.pop(token, None)
        return 200, {"ok": True}, {"Set-Cookie": "ntu_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"}
    email = email_field(body)
    password = text_field(body, "password", 512, trim=False)
    if path == "/api/login":
        u = conn.execute("""
            SELECT user_id,password_hash FROM user_account
            WHERE email=? COLLATE NOCASE AND account_status='Active'""", (email,)).fetchone()
        if not u or not db.verify_password(password, u["password_hash"]):
            raise ApiError(401, "電子郵件或密碼不正確")
        uid = u["user_id"]
    else:
        user_name = text_field(body, "user_name", 50)
        if len(password) < 8:
            raise ApiError(400, "密碼至少需要 8 個字元")
        password_hash = db.hash_password(password)
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM user_account WHERE email=? COLLATE NOCASE", (email,)).fetchone():
            raise ApiError(409, "這個電子郵件已註冊")
        uid = conn.execute("""
            INSERT INTO user_account(user_name,email,password_hash,created_at,account_status)
            VALUES(?,?,?,?,'Active')""", (user_name,email,password_hash,stamp(now()))).lastrowid
        conn.execute("INSERT INTO user_role SELECT ?,role_id FROM role WHERE role_name='User'", (uid,))
        conn.commit()
    return session_response(conn, uid, token)


def require_user(user):
    if not user:
        raise ApiError(401, "請先登入")


def require_admin(user):
    require_user(user)
    if not user["is_admin"]:
        raise ApiError(403, "此功能需要平台管理員權限")


def change_password(conn, user, body, token):
    require_user(user)
    old = text_field(body, "current_password", 512, trim=False)
    new = text_field(body, "new_password", 512, trim=False)
    if len(new) < 8 or old == new:
        raise ApiError(400, "新密碼需至少 8 個字元，並與目前密碼不同")
    uid = user["user_id"]
    encoded = conn.execute("SELECT password_hash FROM user_account WHERE user_id=?", (uid,)).fetchone()[0]
    if not db.verify_password(old, encoded):
        raise ApiError(403, "目前密碼不正確")
    conn.execute("UPDATE user_account SET password_hash=? WHERE user_id=?", (db.hash_password(new), uid))
    conn.commit()
    with _session_lock:
        for key in [key for key, (owner, _) in _sessions.items() if owner == uid]:
            del _sessions[key]
    return session_response(conn, uid, token)


class Events:
    def __init__(self, conn, user, visitor):
        self.conn = conn
        self.user = user
        self.uid = user["user_id"] if user else 0
        self.visitor = f"u:{self.uid}" if user else visitor
        self.params = dict(uid=self.uid, week_start=stamp((now() - timedelta(days=6)).replace(hour=0,minute=0,second=0)))
        self._views = None
        self.conn.create_function("recent_views", 1, self.recent_views)

    def recent_views(self, eid):
        if self._views is None:
            self._views = analytics.view_counts(7)
        return self._views.get(eid, 0)

    def get(self, eid):
        events = select_events(self.conn, self.user, dict(self.params, eid=eid), "e.event_id=:eid")
        if not events:
            raise ApiError(404, "找不到這項活動")
        return events[0]

    def detail(self, eid, log_view=True):
        event = self.get(eid)
        if event["status"] != "Published":
            if not (event["can_manage"] or (self.user and self.user["is_admin"])
                    or event["registration_status"] or event["is_favorite"]):
                raise ApiError(404, "找不到這項活動")
        elif self.visitor and log_view:
            analytics.record_view(eid, self.visitor)
            self._views = None
            event["view_count"] = self.recent_views(eid)
            event["popularity_score"] = event["view_count"] + event["recent_favorites"]
        return {"event": event}

    def browse(self, query):
        p = dict(self.params)
        filters = ["e.status='Published'"]
        phrase = text_field(query, "q", 150, required=False) or ""
        if phrase:
            filters.append("(instr(lower(e.title),lower(:q))>0 OR instr(lower(e.description),lower(:q))>0)")
            p["q"] = phrase
        location = text_field(query, "location", 150, required=False)
        if location:
            p["location"] = location
            filters.append("""(instr(lower(COALESCE(v.venue_name,'') || COALESCE(v.address,'')),lower(:location))>0
                OR lower(e.location_type)=lower(:location)
                OR (e.location_type='Online' AND :location='線上') OR (e.location_type='Physical' AND :location='實體'))""")
        if query.get("category_id"):
            p["cid"] = number(query["category_id"], "分類")
            filters.append("EXISTS(SELECT 1 FROM event_category ec WHERE ec.event_id=e.event_id AND ec.category_id=:cid)")
        if query.get("date"):
            try:
                d = datetime.strptime(query["date"], "%Y-%m-%d")
                p.update(day_start=stamp(d), day_end=stamp(d + timedelta(days=1)))
            except (ValueError, TypeError, OverflowError):
                raise ApiError(400, "請輸入有效日期") from None
            filters.append("e.start_time < :day_end AND e.end_time >= :day_start")
        sort = query.get("sort", "upcoming")
        p["now"] = stamp(now())
        if sort == "registrations":
            filters.append("e.registration_type='Internal'")
            order = "confirmed_count DESC,e.start_time DESC,e.event_id"
        elif sort == "popular":
            order = """(recent_views(e.event_id)+(SELECT COUNT(*) FROM favorite f WHERE f.event_id=e.event_id
                      AND f.created_at>=:week_start)) DESC,e.start_time DESC,e.event_id"""
        elif sort == "upcoming":
            order = """(e.end_time < :now),CASE WHEN e.end_time >= :now THEN e.start_time END,
                      CASE WHEN e.end_time < :now THEN e.start_time END DESC,e.event_id"""
        else:
            raise ApiError(400, "排序選項不正確")
        page = number(query.get("page", 1), "頁碼")
        size = min(number(query.get("page_size", 12), "每頁筆數"), 100)
        p.update(size=size, offset=min((page-1)*size,2**63-1))
        where = " AND ".join(filters)
        total = self.conn.execute(
            f"SELECT COUNT(*) FROM event e LEFT JOIN venue v ON e.venue_id=v.venue_id WHERE {where}", p
        ).fetchone()[0]
        events = select_events(self.conn, self.user, p, where, order, "LIMIT :size OFFSET :offset")
        if phrase and page == 1 and self.visitor:
            analytics.record_search(phrase, self.visitor)
        return dict(events=events,total=total,page=page,page_size=size)

    def mine(self):
        require_user(self.user)
        def listing(where, order):
            return select_events(self.conn, self.user, self.params, where, order)
        return dict(
            registrations=listing("EXISTS (SELECT 1 FROM registration r WHERE r.event_id=e.event_id AND r.user_id=:uid)",
                                  "registered_at DESC,e.event_id DESC"),
            favorites=listing("EXISTS (SELECT 1 FROM favorite f WHERE f.event_id=e.event_id AND f.user_id=:uid)",
                              "e.start_time DESC,e.event_id DESC"),
            managed=listing("""(e.organization_id IS NULL AND e.created_by=:uid) OR EXISTS(
                SELECT 1 FROM organization_member m JOIN organization o ON m.organization_id=o.organization_id
                WHERE m.organization_id=e.organization_id AND m.user_id=:uid AND m.member_role='Manager'
                AND o.status='Approved')""", "e.created_at DESC,e.event_id DESC"))

    def register(self, eid, cancel=False):
        e = self.get(eid)
        existing = e["registration_status"]
        t = stamp(now())
        if cancel:
            if not existing:
                raise ApiError(404, "找不到這筆報名")
            if existing == "Confirmed":
                self.conn.execute("""UPDATE registration SET status='Cancelled',cancelled_at=?
                    WHERE event_id=? AND user_id=?""", (t,eid,self.uid))
        else:
            if e["status"] != "Published" or e["registration_type"] != "Internal":
                raise ApiError(409, "這項活動未開放平台報名")
            if not (e["registration_start"] <= t < e["registration_end"]):
                raise ApiError(409, "現在不在報名期間")
            if existing == "Confirmed":
                return {"event": e}
            if e["confirmed_count"] >= e["capacity"]:
                raise ApiError(409, "報名名額已滿")
            if existing:
                self.conn.execute("""UPDATE registration SET status='Confirmed',registered_at=?,cancelled_at=NULL
                    WHERE event_id=? AND user_id=?""", (t,eid,self.uid))
            else:
                self.conn.execute("""INSERT INTO registration(user_id,event_id,registered_at,status)
                    VALUES(?,?,?,'Confirmed')""", (self.uid,eid,t))
        return {"event": self.get(eid)}

    def write_event(self, b, eid=None):
        old = self.get(eid) if eid else None
        if old and not old["can_manage"]:
            raise ApiError(403, "沒有這項活動的管理權限")
        if old and old["status"] in ("Cancelled","Removed"):
            raise ApiError(409, "已取消或下架的活動已封存")
        data = {
            "title": text_field(b, "title", 150),
            "description": text_field(b, "description", 12000),
            "location_type": enum(b, "location_type", ("Physical","Online")),
            "registration_type": enum(b, "registration_type", ("Internal","External")),
            "status": enum(b, "status", ("Draft","Published")),
        }
        for key in ("start_time","end_time","registration_start","registration_end"):
            data[key] = timestamp(b, key)
        if not (data["registration_start"] < data["registration_end"] <= data["start_time"] < data["end_time"]):
            raise ApiError(400, "報名開始須早於截止，截止不得晚於活動開始，活動結束須晚於開始")
        org = b.get("organization_id")
        data["organization_id"] = number(org, "主辦單位") if org not in (None,"") else None
        if old and data["organization_id"] != old["organization_id"]:
            raise ApiError(409, "已建立的活動須保留原主辦者")
        if data["organization_id"] and not can_manage(self.user, data):
            raise ApiError(403, "請由已核准主辦單位的 Manager 發布活動")
        data.update(venue_id=None, online_url=None, registration_url=None, capacity=None)
        if data["location_type"] == "Online":
            data["online_url"] = url_field(b, "online_url")
        else:
            data["venue_id"] = number(b.get("venue_id"), "場地")
            if not self.conn.execute("SELECT 1 FROM venue WHERE venue_id=?", (data["venue_id"],)).fetchone():
                raise ApiError(400, "指定的場地不存在")
        if data["registration_type"] == "External":
            data["registration_url"] = url_field(b, "registration_url")
        else:
            data["capacity"] = number(b.get("capacity"), "名額")
        if old:
            registered = self.conn.execute(
                "SELECT 1 FROM registration WHERE event_id=? LIMIT 1", (eid,)).fetchone()
            if registered and old["registration_type"] != data["registration_type"]:
                raise ApiError(409, "已有報名紀錄，無法變更報名類型")
            if data["capacity"] is not None and data["capacity"] < old["confirmed_count"]:
                raise ApiError(409, "名額不可少於目前有效報名人數")
        cats = b.get("category_ids", [])
        if not isinstance(cats, list) or len(cats) > 100:
            raise ApiError(400, "請提供有效的分類清單")
        ids = sorted({number(i, "分類") for i in cats})
        for cid in ids:
            if not self.conn.execute("SELECT 1 FROM category WHERE category_id=? AND is_active=1", (cid,)).fetchone():
                raise ApiError(400, "活動分類不存在或已停用")
        desired_status = data["status"]
        if desired_status == "Published" and not ids:
            raise ApiError(400, "發布活動需要至少一個啟用中的分類")
        data["status"] = "Draft"
        if old:
            assignments = ",".join(f"{key}=:{key}" for key in data)
            self.conn.execute(f"UPDATE event SET {assignments} WHERE event_id=:eid", dict(data,eid=eid))
            self.conn.execute("DELETE FROM event_category WHERE event_id=?", (eid,))
        else:
            data.update(created_by=self.uid, created_at=stamp(now()))
            columns = ",".join(data)
            bindings = ",".join(f":{key}" for key in data)
            eid = self.conn.execute(f"INSERT INTO event({columns}) VALUES({bindings})", data).lastrowid
        self.conn.executemany("INSERT INTO event_category(event_id,category_id) VALUES(?,?)",
                              [(eid,cid) for cid in ids])
        if desired_status == "Published":
            self.conn.execute("UPDATE event SET status='Published' WHERE event_id=?", (eid,))
        return {"event": self.get(eid)}

    def change_status(self, eid, b):
        e = self.get(eid)
        status = enum(b, "status", ("Published","Draft","Cancelled","Removed"))
        if status == "Removed":
            require_admin(self.user)
        elif not e["can_manage"]:
            raise ApiError(403, "沒有這項活動的管理權限")
        elif e["status"] in ("Removed","Cancelled") and e["status"] != status:
            raise ApiError(409, "已封存的活動無法重新開放")
        if status == "Published" and not any(c["is_active"] for c in e["categories"]):
            raise ApiError(400, "發布活動需要至少一個啟用中的分類")
        self.conn.execute("UPDATE event SET status=? WHERE event_id=?", (status,eid))
        return {"event": self.get(eid)}

    def favorite(self, eid, b):
        active = boolean(b, "active")
        e = self.get(eid)
        if active:
            if e["status"] != "Published":
                raise ApiError(409, "僅能收藏已發布活動")
            self.conn.execute("""INSERT INTO favorite(user_id,event_id,created_at) VALUES(?,?,?)
                ON CONFLICT(user_id,event_id) DO NOTHING""", (self.uid,eid,stamp(now())))
        else:
            if not e["is_favorite"] and e["status"] != "Published":
                raise ApiError(404, "找不到這項收藏")
            self.conn.execute("DELETE FROM favorite WHERE user_id=? AND event_id=?", (self.uid,eid))
        return {"event": self.get(eid)}


def metadata(conn, all_records=False):
    cat_where = "" if all_records else "WHERE is_active=1"
    org_where = "" if all_records else "WHERE status='Approved'"
    return dict(categories=rows(conn, f"SELECT * FROM category {cat_where} ORDER BY category_id"),
                organizations=rows(conn, f"SELECT * FROM organization {org_where} ORDER BY organization_id"),
                venues=rows(conn, "SELECT * FROM venue ORDER BY venue_id"))


def admin_overview(events):
    conn = events.conn
    result = metadata(conn, all_records=True)
    result["events"] = select_events(conn, events.user, events.params, "1", "e.created_at DESC,e.event_id DESC")
    result["members"] = rows(conn, """
        SELECT m.*,u.user_name,u.email,o.organization_name FROM organization_member m
        JOIN user_account u USING(user_id) JOIN organization o USING(organization_id)
        ORDER BY o.organization_id,u.user_name
    """)
    result["analytics"] = reports(conn, analytics.view_counts(7))
    result["analytics"]["search_terms"] = analytics.search_terms(7)
    result["analytics"]["behavior"] = analytics.analytics_summary(7)
    return result


def admin_member(conn, b):
    org = number(b.get("organization_id"), "主辦單位")
    email = email_field(b)
    role = enum(b, "member_role", ("Member","Manager","Remove"))
    user = conn.execute("SELECT user_id FROM user_account WHERE email=? COLLATE NOCASE AND account_status='Active'",
                        (email,)).fetchone()
    if not user or not conn.execute("SELECT 1 FROM organization WHERE organization_id=?", (org,)).fetchone():
        raise ApiError(404, "找不到指定的有效帳號或主辦單位")
    if role == "Remove":
        conn.execute("DELETE FROM organization_member WHERE organization_id=? AND user_id=?", (org,user[0]))
    else:
        conn.execute("""INSERT INTO organization_member(organization_id,user_id,member_role,joined_at)
            VALUES(?,?,?,?) ON CONFLICT(organization_id,user_id) DO UPDATE SET member_role=excluded.member_role""",
                     (org,user[0],role,stamp(now())))


def admin_category(conn, b, cid):
    name = text_field(b, "category_name", 50)
    active = boolean(b, "is_active")
    if cid is None:
        conn.execute("INSERT INTO category(category_name,is_active) VALUES(?,?)", (name,active))
        return
    if not active and conn.execute("""
        SELECT 1 FROM event e JOIN event_category ec ON ec.event_id=e.event_id
        WHERE e.status='Published' AND ec.category_id=? AND NOT EXISTS (
          SELECT 1 FROM event_category ec2 JOIN category c2 USING(category_id)
          WHERE ec2.event_id=e.event_id AND ec2.category_id<>? AND c2.is_active=1) LIMIT 1
    """, (cid,cid)).fetchone():
        raise ApiError(409, "有已發布活動僅使用此有效分類，請先調整活動分類")
    if not conn.execute("UPDATE category SET category_name=?,is_active=? WHERE category_id=?",
                        (name,active,cid)).rowcount:
        raise ApiError(404, "找不到這個分類")


def admin_org(conn, b, oid):
    name = text_field(b, "organization_name", 100)
    desc = text_field(b, "description", 12000, required=False) or ""
    status = enum(b, "status", ("Pending","Approved","Suspended"))
    if oid is None:
        conn.execute("INSERT INTO organization(organization_name,description,status,created_at) VALUES(?,?,?,?)",
                     (name,desc,status,stamp(now())))
    elif not conn.execute("UPDATE organization SET organization_name=?,description=?,status=? WHERE organization_id=?",
                          (name,desc,status,oid)).rowcount:
        raise ApiError(404, "找不到這個主辦單位")


def route(events, method, path, query, body):
    conn, user = events.conn, events.user
    if method == "GET" and path == "/api/me":
        return {"user": user}
    if method == "GET" and path == "/api/meta":
        return metadata(conn)
    if path == "/api/events":
        if method == "GET":
            return events.browse(query)
        if method == "POST":
            require_user(user)
            return events.write_event(body)
    match = re.fullmatch(r"/api/events/([0-9]{1,18})(?:/(register|cancel-registration|favorite|status|attendees))?", path)
    if match:
        eid, action = int(match[1]), match[2]
        if method == "GET" and not action:
            return events.detail(eid, log_view=query.get("refresh") != "1")
        require_user(user)
        if method == "PUT" and not action:
            return events.write_event(body,eid)
        if method == "POST" and action == "favorite":
            return events.favorite(eid,body)
        if method == "POST" and action in ("register","cancel-registration"):
            return events.register(eid,cancel=action=="cancel-registration")
        if method == "POST" and action == "status":
            return events.change_status(eid,body)
        if method == "GET" and action == "attendees":
            event = events.get(eid)
            if not (event["can_manage"] or user["is_admin"]):
                raise ApiError(403, "僅供該活動管理者查看")
            return {"attendees": rows(conn, """SELECT r.user_id,u.user_name,u.email,r.status,r.registered_at,r.cancelled_at
                FROM registration r JOIN user_account u USING(user_id) WHERE r.event_id=?
                ORDER BY r.registered_at DESC,r.registration_id DESC""", (eid,))}
    if method == "GET" and path == "/api/mine":
        return events.mine()
    if path == "/api/admin" or path.startswith("/api/admin/"):
        require_admin(user)
        if method == "GET" and path == "/api/admin":
            return admin_overview(events)
        if method == "GET" and path == "/api/admin/activity":
            email = email_field(query)
            uid = conn.execute("SELECT user_id FROM user_account WHERE email=? COLLATE NOCASE",(email,)).fetchone()
            if not uid:
                raise ApiError(404, "找不到這個帳號")
            return dict(
                registrations=rows(conn,"""SELECT e.event_id,e.title,r.status,r.registered_at,r.cancelled_at FROM registration r
                    JOIN event e USING(event_id) WHERE r.user_id=? ORDER BY r.registered_at DESC""",(uid[0],)),
                favorites=rows(conn,"""SELECT e.event_id,e.title,f.created_at FROM favorite f JOIN event e USING(event_id)
                    WHERE f.user_id=? ORDER BY f.created_at DESC""",(uid[0],)))
        if method == "POST" and path == "/api/admin/members":
            admin_member(conn,body)
            return {"ok": True}
        match = re.fullmatch(r"/api/admin/(categories|organizations)(?:/([0-9]{1,18}))?", path)
        if match and ((method == "POST" and not match[2]) or (method == "PUT" and match[2])):
            ident = int(match[2]) if match[2] else None
            if match[1] == "categories":
                admin_category(conn,body,ident)
            else:
                admin_org(conn,body,ident)
            return {"ok": True}
    raise ApiError(404, "找不到這個功能")


def dispatch(method, path, query, body, token, visitor=None):
    if not isinstance(body, dict):
        raise ApiError(400, "請提供 JSON 物件")
    try:
        with closing(db.connect()) as conn, conn:
            if method == "POST" and path in ("/api/login","/api/signup","/api/logout"):
                return auth(conn,path,body,token)
            # Acquire the write lock before reading either permissions or the
            # remaining capacity; a competing request then sees the committed result.
            conn.execute("BEGIN" if method == "GET" else "BEGIN IMMEDIATE")
            user = user_profile(conn,session_user(token))
            if method == "POST" and path == "/api/password":
                return change_password(conn,user,body,token)
            result = route(Events(conn,user,visitor),method,path,query,body)
            return 200,result,{}
    except sqlite3.IntegrityError as exc:
        raise ApiError(409, "資料與現有紀錄或活動限制衝突，請檢查後重試") from exc
    except sqlite3.OperationalError as exc:
        if "locked" in str(exc).lower() or "busy" in str(exc).lower():
            raise ApiError(503, "系統忙碌中，請稍後重試") from exc
        raise
