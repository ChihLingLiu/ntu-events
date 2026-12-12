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
from settings import RANKING_DAYS
import db
import ntu_event_sync
import signup
from memberships import set_membership
from event_queries import campus_event_page, can_manage, reports, select_events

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
        SELECT o.organization_id,o.organization_name,o.status,m.member_role,
          (SELECT count(*) FROM organization_member other JOIN user_account account USING(user_id)
           WHERE other.organization_id=o.organization_id AND other.member_role='Manager'
             AND other.status='Active' AND account.account_status='Active') AS manager_count
        FROM organization_member m JOIN organization o USING(organization_id)
        WHERE m.user_id=? AND m.status='Active' ORDER BY o.organization_id""", (uid,))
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
    if path in ("/api/signup/verify", "/api/signup/resend"):
        key = text_field(body, "challenge_id", 100)
        if path.endswith("/resend"):
            return 200, signup.issue(conn, challenge_id=key), {}
        code = text_field(body, "code", 6)
        if not re.fullmatch("[0-9]{6}", code):
            raise ApiError(400, "請輸入六位數字驗證碼。")
        uid = signup.confirm(conn, key, code, stamp(now()))
        return session_response(conn, uid, token)
    email = email_field(body)
    password = text_field(body, "password", 512, trim=False)
    if path == "/api/signup":
        user_name = text_field(body, "user_name", 50)
        if len(password) < 8:
            raise ApiError(400, "密碼至少需要 8 個字元")
        if not email.isascii() or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+", email):
            raise ApiError(400, "請輸入一個有效的電子郵件地址。")
        return 202, signup.issue(conn, email, user_name, password), {}
    u = conn.execute("""
        SELECT user_id,password_hash FROM user_account
        WHERE email=? COLLATE NOCASE AND account_status='Active'""", (email,)).fetchone()
    if not u or not db.verify_password(password, u["password_hash"]):
        raise ApiError(401, "電子郵件或密碼不正確")
    return session_response(conn, u["user_id"], token)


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
        self.window_start, self.window_end = analytics.window(rolling=True)
        self.params = dict(uid=self.uid, week_start=stamp(self.window_start.replace(tzinfo=None)),
                           window_end=stamp(self.window_end.replace(tzinfo=None)))
        self.analytics_available = True
        self._views = None
        self.conn.create_function("recent_views", 1, self.recent_views)

    def recent_views(self, eid):
        if self._views is None:
            try:
                active = {analytics.visitor_key(f"u:{row[0]}"): row[0] for row in self.conn.execute(
                    "SELECT user_id FROM user_account WHERE account_status='Active'")}
                events = {row[0]: (row[1], row[2]) for row in self.conn.execute(
                    "SELECT event_id,created_by,organization_id FROM event")}
                managers = {}
                for oid, uid in self.conn.execute("""SELECT organization_id,user_id FROM organization_member
                    WHERE status='Active' AND member_role='Manager'"""):
                    managers.setdefault(oid, set()).add(uid)

                def eligible(event_id, person):
                    uid = active.get(person)
                    event = events.get(event_id)
                    return bool(uid and event and uid != event[0] and uid not in managers.get(event[1], ()))

                self._views = analytics.view_counts(RANKING_DAYS, at=self.window_end,
                                                    rolling=True, eligible=eligible)
            except (OSError, RuntimeError, ValueError):
                self.analytics_available = False
                self._views = {}
        return self._views.get(eid, 0) if self.analytics_available else None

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
        elif self.user and event["audience_eligible"] and log_view:
            try:
                analytics.record_view(eid, self.visitor)
            except (OSError, RuntimeError, ValueError):
                self.analytics_available = False
            self._views = None
            self.window_start, self.window_end = analytics.window(rolling=True)
            self.params.update(week_start=stamp(self.window_start.replace(tzinfo=None)),
                               window_end=stamp(self.window_end.replace(tzinfo=None)))
            event = self.get(eid)
        return {"event": event, "analytics_available": self.analytics_available}

    def browse(self, query):
        p = dict(self.params)
        filters = ["e.status='Published'"]
        phrase = text_field(query, "q", 150, required=False) or ""
        if phrase:
            filters.append("""(instr(lower(e.title),lower(:q))>0 OR instr(lower(e.description),lower(:q))>0
                OR instr(lower(COALESCE(v.venue_name,'') || ' ' || COALESCE(v.address,'')),lower(:q))>0
                OR EXISTS(SELECT 1 FROM user_account host LEFT JOIN organization org ON org.organization_id=e.organization_id
                    LEFT JOIN event_host alias ON alias.event_id=e.event_id
                    WHERE host.user_id=e.created_by AND instr(lower(COALESCE(org.organization_name,alias.host_alias,host.user_name)),lower(:q))>0))""")
            p["q"] = phrase
        if query.get("location_type"):
            p["location_type"] = enum(query, "location_type", ("Physical", "Online"))
            filters.append("e.location_type=:location_type")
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
            # Rankings list events people can still attend; finished events are history.
            filters.extend(("e.registration_type='Internal'", "e.end_time >= :now"))
            order = "confirmed_count DESC,e.start_time DESC,e.event_id"
        elif sort == "popular":
            self.recent_views(0)
            if not self.analytics_available:
                raise ApiError(503, "瀏覽統計暫時無法使用，請稍後重試排行榜")
            filters.extend((
                "e.start_time > :now",
                "NOT EXISTS (SELECT 1 FROM event_audience a WHERE a.event_id=e.event_id)",
                """((e.organization_id IS NULL AND EXISTS (
                    SELECT 1 FROM user_account u WHERE u.user_id=e.created_by AND u.account_status='Active'
                )) OR EXISTS (
                    SELECT 1 FROM organization o JOIN organization_member m USING(organization_id)
                    JOIN user_account u USING(user_id) WHERE o.organization_id=e.organization_id
                    AND o.status='Approved' AND m.status='Active' AND m.member_role='Manager'
                    AND u.account_status='Active'
                ))""",
            ))
            order = "recent_views(e.event_id) DESC,e.start_time,e.event_id"
        elif sort == "upcoming":
            order = """(e.end_time < :now),CASE WHEN e.end_time >= :now THEN e.start_time END,
                      CASE WHEN e.end_time < :now THEN e.start_time END DESC,e.event_id"""
        else:
            raise ApiError(400, "排序選項不正確")
        page = number(query.get("page", 1), "頁碼")
        size = min(number(query.get("page_size", 12), "每頁筆數"), 100)
        p.update(size=size, offset=min((page-1)*size,2**63-1))
        where = " AND ".join(filters)
        directory = None
        if query.get("include_official") == "1":
            try:
                directory = ntu_event_sync.directory()
            except (OSError, sqlite3.Error):
                pass  # The platform catalog is still available without the feed.
        if directory and directory["events"] and sort == "upcoming":
            events, total = campus_event_page(self.conn, self.user, p, where, directory["events"])
        else:
            total = self.conn.execute(
                f"SELECT COUNT(*) FROM event e LEFT JOIN venue v ON e.venue_id=v.venue_id WHERE {where}", p
            ).fetchone()[0]
            events = select_events(self.conn, self.user, p, where, order, "LIMIT :size OFFSET :offset")
        if phrase and page == 1 and self.visitor:
            try:
                analytics.record_search(phrase, self.visitor)
            except (OSError, RuntimeError, ValueError):
                self.analytics_available = False
        return dict(events=events,total=total,page=page,page_size=size,
                    **({"official_directory": directory} if query.get("include_official") == "1" else {}),
                    analytics_available=self.analytics_available,
                    ranking_policy=dict(days=RANKING_DAYS, window_hours=RANKING_DAYS * 24, includes_ended=False))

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
                WHERE m.organization_id=e.organization_id AND m.user_id=:uid AND m.member_role='Manager' AND m.status='Active'
                AND o.status IN ('Approved','Closing'))""", "e.created_at DESC,e.event_id DESC"))

    def register(self, eid, cancel=False):
        if not cancel and self.user["is_admin"]:
            raise ApiError(403, "平台管理員負責營運管理，不能使用站內報名")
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
            if e["created_by"] == self.uid:
                raise ApiError(403, "無法報名自己建立的活動")
            if not e["audience_eligible"]:
                raise ApiError(403, "你不屬於此組織，無法報名")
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
        if not eid and self.user and self.user["is_admin"]:
            raise ApiError(403, "平台管理員負責審核與維運，不能建立活動")
        old = self.get(eid) if eid else None
        host_alias = text_field(b, "host_alias", 50, required=False)
        if "host_alias" not in b and old:
            host_alias = old.get("host_alias")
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
            raise ApiError(403, "只有已核准組織的負責人可以用組織名義發起活動")
        if data["organization_id"] and self.conn.execute(
            "SELECT 1 FROM organization WHERE organization_id=? AND status='Closing'", (data["organization_id"],)
        ).fetchone():
            if not old or (data["status"] == "Published" and old["status"] != "Published"):
                raise ApiError(409, "關閉中的組織不能建立或發布新活動")
        members_only = boolean(b,"members_only") if "members_only" in b else bool(old and old.get("members_only"))
        if members_only and (not data["organization_id"] or data["registration_type"] != "Internal"):
            raise ApiError(400,"限定成員活動須選擇你管理的主辦組織，並使用站內報名")
        data.update(venue_id=None, online_url=None, registration_url=None, capacity=None)
        if data["location_type"] == "Online":
            data["online_url"] = url_field(b, "online_url")
        elif "venue_name" in b:
            name = text_field(b, "venue_name", 150)
            address = text_field(b, "address", 300, required=False) or None
            # BEGIN IMMEDIATE covers lookup + insert. Never edit a shared venue
            # when changing one event's location; identical places may be reused.
            found = self.conn.execute("""SELECT venue_id FROM venue WHERE venue_name=?
                AND COALESCE(address,'')=COALESCE(?,'') ORDER BY venue_id LIMIT 1""", (name,address)).fetchone()
            data["venue_id"] = found[0] if found else self.conn.execute(
                "INSERT INTO venue(venue_name,address) VALUES(?,?)", (name,address)).lastrowid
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
        if old and not members_only:
            self.conn.execute("DELETE FROM event_audience WHERE event_id=?",(eid,))
        if old:
            # Add replacements first so the published event always retains an active category.
            self.conn.executemany("""INSERT INTO event_category(event_id,category_id) VALUES(?,?)
                ON CONFLICT(event_id,category_id) DO NOTHING""", [(eid, cid) for cid in ids])
            assignments = ",".join(f"{key}=:{key}" for key in data)
            self.conn.execute(f"UPDATE event SET {assignments} WHERE event_id=:eid", dict(data,eid=eid))
            obsolete = [(eid, category["category_id"]) for category in old["categories"]
                        if category["category_id"] not in ids]
            self.conn.executemany("DELETE FROM event_category WHERE event_id=? AND category_id=?", obsolete)
        else:
            data.update(status="Draft", created_by=self.uid, created_at=stamp(now()))
            columns = ",".join(data)
            bindings = ",".join(f":{key}" for key in data)
            eid = self.conn.execute(f"INSERT INTO event({columns}) VALUES({bindings})", data).lastrowid
        if members_only and not self.conn.execute("SELECT 1 FROM event_audience WHERE event_id=?",(eid,)).fetchone():
            self.conn.execute("INSERT INTO event_audience VALUES(?)",(eid,))
        if data["organization_id"] is None and host_alias:
            self.conn.execute("INSERT INTO event_host VALUES(?,?) ON CONFLICT(event_id) DO UPDATE SET host_alias=excluded.host_alias",(eid,host_alias))
        else:
            self.conn.execute("DELETE FROM event_host WHERE event_id=?",(eid,))
        if not old:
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
        elif status == "Published" and e["organization_id"] and self.conn.execute(
            "SELECT 1 FROM organization WHERE organization_id=? AND status='Closing'", (e["organization_id"],)
        ).fetchone():
            raise ApiError(409, "關閉中的組織不能發布活動")
        elif e["status"] in ("Removed","Cancelled") and e["status"] != status:
            raise ApiError(409, "已封存的活動無法重新開放")
        if status == "Published" and not any(c["is_active"] for c in e["categories"]):
            raise ApiError(400, "發布活動需要至少一個啟用中的分類")
        self.conn.execute("UPDATE event SET status=? WHERE event_id=?", (status,eid))
        return {"event": self.get(eid)}

    def favorite(self, eid, b):
        if self.user["is_admin"]:
            raise ApiError(403, "平台管理員不提供收藏功能")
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
    # Large datasets are browsed through the paged /api/admin/* endpoints; the
    # overview only carries a short recent list and the pending-review counts.
    result["events"] = select_events(conn, events.user, events.params, "1",
                                     "e.created_at DESC,e.event_id DESC", "LIMIT 20")
    result["pending"] = dict(conn.execute("""
        SELECT 'creation',count(*) FROM organization_application WHERE status='Pending'
        UNION ALL SELECT 'closure',count(*) FROM organization_closure_request WHERE status='Pending'
        UNION ALL SELECT 'legacy',count(*) FROM organization_request WHERE status='Pending'""").fetchall())
    result["totals"] = dict(conn.execute("""
        SELECT 'accounts',count(*) FROM user_account WHERE email <> 'deleted:' || user_id
        UNION ALL SELECT 'organizations',count(*) FROM organization
        UNION ALL SELECT 'events',count(*) FROM event""").fetchall())
    result["analytics_available"] = True
    try:
        counts = analytics.view_counts(RANKING_DAYS)
        terms = analytics.search_terms(RANKING_DAYS)
        behavior = analytics.analytics_summary(RANKING_DAYS)
    except (OSError, RuntimeError, ValueError):
        result["analytics_available"] = False
        counts, terms, behavior = {}, [], None
    result["analytics"] = reports(conn, counts)
    result["analytics"]["search_terms"] = terms
    result["analytics"]["behavior"] = behavior
    if not result["analytics_available"]:
        for row in result["analytics"]["category_stats"]:
            row["view_count"] = None
    return result


def protect_last_manager(conn, uid, organization_id=None):
    """Check inside the request's write transaction, before removing authority."""
    if conn.execute("""
        SELECT 1 FROM organization_member m
        JOIN organization o USING(organization_id)
        JOIN user_account u USING(user_id)
        WHERE m.user_id=? AND m.member_role='Manager' AND m.status='Active'
          AND u.account_status='Active' AND o.status IN ('Approved','Closing')
          AND (? IS NULL OR m.organization_id=?)
          AND NOT EXISTS (
            SELECT 1 FROM organization_member other
            JOIN user_account account ON account.user_id=other.user_id
            WHERE other.organization_id=m.organization_id AND other.user_id<>m.user_id
              AND other.member_role='Manager' AND other.status='Active'
              AND account.account_status='Active')
        LIMIT 1
    """, (uid, organization_id, organization_id)).fetchone():
        raise ApiError(409, "此異動會移除組織最後一位有效負責人，請先由另一位成員升任負責人")


def change_own_membership(conn, user, oid, action):
    uid = user["user_id"]
    membership = conn.execute("""
        SELECT member_role FROM organization_member
        WHERE organization_id=? AND user_id=? AND status='Active'
    """, (oid, uid)).fetchone()
    if not membership:
        raise ApiError(409, "你目前不是此組織的有效成員")
    role = membership["member_role"]
    if action == "resign" and role != "Manager":
        raise ApiError(403, "只有負責人可以辭任")
    protect_last_manager(conn, uid, oid)
    new_role, new_status = ("Member", "Active") if action == "resign" else (role, "Left")
    set_membership(conn, oid, uid, new_role, new_status, uid)
    return {"ok": True}


def admin_member(conn, b, actor_id):
    org = number(b.get("organization_id"), "主辦單位")
    email = email_field(b)
    role = enum(b, "member_role", ("Member","Manager","Remove"))
    user = conn.execute("SELECT user_id FROM user_account WHERE email=? COLLATE NOCASE AND account_status='Active'",
                        (email,)).fetchone()
    if not user or not conn.execute("SELECT 1 FROM organization WHERE organization_id=?", (org,)).fetchone():
        raise ApiError(404, "找不到指定的有效帳號或主辦單位")
    if role != "Remove" and conn.execute(
        "SELECT 1 FROM organization WHERE organization_id=? AND status IN ('Closing','Closed')", (org,)
    ).fetchone():
        raise ApiError(409, "關閉中或已關閉的組織不能授予成員資格")
    if role == "Remove":
        old = conn.execute("SELECT member_role FROM organization_member WHERE organization_id=? AND user_id=?", (org,user[0])).fetchone()
        if old:
            set_membership(conn, org, user[0], old[0], 'Removed', actor_id)
    else:
        set_membership(conn, org, user[0], role, 'Active', actor_id)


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
    if oid is not None and conn.execute(
        "SELECT 1 FROM organization WHERE organization_id=? AND status IN ('Closing','Closed')", (oid,)
    ).fetchone():
        raise ApiError(409, "請透過組織關閉審核處理此組織")
    if oid is not None:
        current = conn.execute("SELECT status FROM organization WHERE organization_id=?", (oid,)).fetchone()
        allowed = {"Pending": ("Pending", "Approved"), "Approved": ("Approved", "Suspended"),
                   "Suspended": ("Suspended", "Approved")}
        if current and status not in allowed.get(current[0], ()):
            raise ApiError(409, "組織狀態只能由待審核核准，或在核准與停權之間切換")
    elif status == "Suspended":
        raise ApiError(400, "新增的組織只能是待審核或已核准")
    if oid is None:
        conn.execute("INSERT INTO organization(organization_name,description,status,created_at) VALUES(?,?,?,?)",
                     (name,desc,status,stamp(now())))
    elif not conn.execute("UPDATE organization SET organization_name=?,description=?,status=? WHERE organization_id=?",
                          (name,desc,status,oid)).rowcount:
        raise ApiError(404, "找不到這個主辦單位")


def organization_requests(conn, uid=None):
    return rows(conn, """SELECT r.*,u.user_name,u.email FROM organization_request r
        JOIN user_account u USING(user_id) WHERE (? IS NULL OR r.user_id=?)
        ORDER BY r.created_at DESC,r.request_id DESC""",(uid,uid))


def submit_organization_request(conn,user,b):
    reason=text_field(b,"reason",2000)
    oid=b.get("organization_id")
    if oid:
        oid=number(oid,"組織")
        org=conn.execute("SELECT * FROM organization WHERE organization_id=? AND status='Approved'",(oid,)).fetchone()
        if not org: raise ApiError(400,"請選擇已核准的組織")
        name=org['organization_name']
        if conn.execute("SELECT 1 FROM organization_member WHERE organization_id=? AND user_id=? AND member_role='Manager' AND status='Active'",(oid,user['user_id'])).fetchone():
            raise ApiError(409,"你已是此組織負責人")
    else:
        oid=None
        name=text_field(b,"organization_name",100)
        if conn.execute("SELECT 1 FROM organization WHERE lower(trim(organization_name))=lower(?)",(name,)).fetchone():
            raise ApiError(409,"組織已存在，請選擇既有組織；若尚未開放請聯絡管理員")
    if conn.execute("""SELECT 1 FROM organization_request WHERE user_id=? AND status='Pending'
        AND ((organization_id=? AND ? IS NOT NULL) OR (organization_id IS NULL AND lower(organization_name)=lower(?)))""",(user['user_id'],oid,oid,name)).fetchone():
        raise ApiError(409,"已有待審核申請")
    rid=conn.execute("INSERT INTO organization_request(user_id,organization_id,organization_name,reason,created_at) VALUES(?,?,?,?,?)",
        (user['user_id'],oid,name,reason,stamp(now()))).lastrowid
    return {'request':dict(conn.execute('SELECT * FROM organization_request WHERE request_id=?',(rid,)).fetchone())}


def review_organization_request(conn,user,rid,b):
    status=enum(b,'status',('Approved','Rejected'))
    note=text_field(b,'review_note',2000,required=False) or ''
    r=conn.execute("SELECT * FROM organization_request WHERE request_id=?",(rid,)).fetchone()
    if not r: raise ApiError(404,'找不到申請')
    if r['status']!='Pending': raise ApiError(409,'此申請已審核')
    oid=r['organization_id']
    if status=='Approved':
        if not user_profile(conn,r['user_id']): raise ApiError(409,'申請帳號已停用')
        if oid:
            if not conn.execute("SELECT 1 FROM organization WHERE organization_id=? AND status='Approved'",(oid,)).fetchone():
                raise ApiError(409,'組織目前未核准或已停用')
        else:
            if conn.execute('SELECT 1 FROM organization WHERE lower(trim(organization_name))=lower(?)',(r['organization_name'],)).fetchone():
                raise ApiError(409,'同名組織已存在，請退回並請學生選擇既有組織重新申請')
            oid=conn.execute("INSERT INTO organization(organization_name,description,created_at,status) VALUES(?,?,?,'Approved')",
                (r['organization_name'],'',stamp(now()))).lastrowid
        set_membership(conn, oid, r['user_id'], 'Manager', 'Active', user['user_id'], legacy_request_id=rid)
    conn.execute("UPDATE organization_request SET status=?,organization_id=?,reviewed_at=?,reviewed_by=?,review_note=? WHERE request_id=?",
        (status,oid,stamp(now()),user['user_id'],note,rid))
    return {'ok':True}


def application_list(conn, user):
    uid = user["user_id"]
    creation = rows(conn, """SELECT a.*,u.user_name AS applicant_name FROM organization_application a
        JOIN user_account u USING(user_id) WHERE a.user_id=? OR ? ORDER BY a.application_id DESC""", (uid, user["is_admin"]))
    membership = rows(conn, """SELECT a.*,o.organization_name,u.user_name AS applicant_name
        FROM membership_application a JOIN organization o USING(organization_id)
        JOIN user_account u USING(user_id)
        WHERE a.user_id=? OR (NOT ? AND EXISTS (
            SELECT 1 FROM organization_member m
            WHERE m.organization_id=a.organization_id AND m.user_id=?
            AND m.status='Active' AND m.member_role='Manager'))
        ORDER BY a.application_id DESC""", (uid, user["is_admin"], uid))
    return {"creation": creation, "membership": membership}


def require_applicant(user):
    require_user(user)
    if user["is_admin"]:
        raise ApiError(403, "平台管理員不能提出組織或成員申請")


def check_organization_name(conn, name):
    names = conn.execute("""SELECT organization_name FROM organization
        UNION ALL SELECT organization_name FROM organization_application WHERE status='Pending'""")
    normalized = name.strip().casefold()
    if any(row[0].strip().casefold() == normalized for row in names):
        raise ApiError(409, "已有同名組織或待審核申請")


def submit_creation(conn, user, body):
    if "organization_id" in body:
        raise ApiError(400, "成立申請不能選擇既有組織")
    name = text_field(body, "organization_name", 100)
    check_organization_name(conn, name)
    verification = text_field(body, "verification_note", 2000, required=False)
    if body.get("verification_url"):
        verification = url_field(body, "verification_url")
    if not verification:
        raise ApiError(400, "請提供驗證網址或佐證說明")
    ident = conn.execute("""INSERT INTO organization_application(
        user_id,organization_name,organization_type,description,applicant_position,
        qualification,contact_email,verification_note,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
        (user["user_id"], name, enum(body, "organization_type", ("StudentAssociation","Club","Team","Other")),
         text_field(body, "description", 12000), text_field(body, "applicant_position", 100),
         text_field(body, "qualification", 2000), email_field({"email": body.get("contact_email")}),
         verification, stamp(now()))).lastrowid
    return {"application_id": ident}


def check_membership_target(conn, oid, uid, kind):
    membership = conn.execute("""SELECT member_role FROM organization_member
        WHERE organization_id=? AND user_id=? AND status='Active'""", (oid, uid)).fetchone()
    if kind == "Promotion" and (not membership or membership[0] != "Member"):
        raise ApiError(409, "只有在任的一般成員可申請升任")
    if kind == "Join" and membership:
        raise ApiError(409, "你已是此組織成員")


def submit_membership(conn, user, body):
    oid = number(body.get("organization_id"), "組織")
    kind = enum(body, "application_type", ("Join", "Promotion"))
    role = enum(body, "target_role", ("Member", "Manager"))
    if kind == "Promotion" and role != "Manager":
        raise ApiError(400, "升任申請的目標角色必須是負責人")
    qualification = text_field(body, "qualification", 2000, required=role == "Manager") or ""
    if not conn.execute("SELECT 1 FROM organization WHERE organization_id=? AND status='Approved'", (oid,)).fetchone():
        raise ApiError(409, "此組織目前不接受申請")
    check_membership_target(conn, oid, user["user_id"], kind)
    ident = conn.execute("""INSERT INTO membership_application(
        user_id,organization_id,application_type,target_role,qualification,created_at) VALUES(?,?,?,?,?,?)""",
        (user["user_id"], oid, kind, role, qualification, stamp(now()))).lastrowid
    return {"application_id": ident}


def decide_application(conn, user, kind, ident, action, body):
    # dispatch acquires BEGIN IMMEDIATE before reading permissions or application state.
    creation = kind == "creation"
    table = "organization_application" if creation else "membership_application"
    application = conn.execute(f"SELECT * FROM {table} WHERE application_id=?", (ident,)).fetchone()
    if application is None:
        raise ApiError(404, "找不到申請")
    actor, applicant = user["user_id"], application["user_id"]
    if action == "withdraw":
        if actor != applicant:
            raise ApiError(403, "僅申請人可以撤回申請")
    elif actor == applicant:
        raise ApiError(403, "不能審核自己的申請")
    elif creation:
        require_admin(user)
    elif user["is_admin"] or not conn.execute("""SELECT 1 FROM organization_member
            WHERE organization_id=? AND user_id=? AND member_role='Manager' AND status='Active'""",
            (application["organization_id"], actor)).fetchone():
        raise ApiError(403, "僅該組織的在任負責人可審核")

    if application["status"] != "Pending":
        raise ApiError(409, "此申請已處理")
    at = stamp(now())
    if action == "withdraw":
        conn.execute(f"UPDATE {table} SET status='Withdrawn',withdrawn_at=? WHERE application_id=?", (at, ident))
        return {"ok": True}

    status = enum(body, "status", ("Approved", "Rejected"))
    note = text_field(body, "review_note", 2000, required=status == "Rejected") or ""
    oid = application["organization_id"]
    if status == "Approved":
        require_applicant(user_profile(conn, applicant))
        if creation:
            existing = conn.execute("SELECT organization_name FROM organization")
            name = application["organization_name"]
            if any(row[0].strip().casefold() == name.strip().casefold() for row in existing):
                raise ApiError(409, "同名組織已存在")
            oid = conn.execute("""INSERT INTO organization(
                organization_name,organization_type,description,created_at,status) VALUES(?,?,?,?,'Approved')""",
                (name, application["organization_type"], application["description"], at)).lastrowid
        else:
            if not conn.execute("SELECT 1 FROM organization WHERE organization_id=? AND status='Approved'", (oid,)).fetchone():
                raise ApiError(409, "此組織目前不接受核准")
            check_membership_target(conn, oid, applicant, application["application_type"])
    changes = "status=?,reviewed_at=?,reviewed_by=?,review_note=?"
    params = (status, at, actor, note)
    if creation:
        changes += ",organization_id=?"
        params += (oid,)
    conn.execute(f"UPDATE {table} SET {changes} WHERE application_id=?", (*params, ident))
    if status == "Approved":
        if creation:
            set_membership(conn, oid, applicant, "Manager", "Active", actor, organization_application_id=ident)
        else:
            set_membership(conn, oid, applicant, application["target_role"], "Active", actor, membership_application_id=ident)
    return {"ok": True}


def closure_requests(conn, user):
    return rows(conn, """SELECT r.*,o.organization_name,u.user_name AS applicant_name
        FROM organization_closure_request r JOIN organization o USING(organization_id)
        JOIN user_account u USING(user_id)
        WHERE ? OR r.user_id=? ORDER BY r.request_id DESC""",
        (user["is_admin"], user["user_id"]))


def submit_closure(conn, user, body):
    require_applicant(user)
    oid = number(body.get("organization_id"), "組織")
    manager = next((o for o in user["organizations"]
                    if o["organization_id"] == oid and o["member_role"] == "Manager"), None)
    if not manager:
        raise ApiError(403, "僅該組織的在任負責人可申請關閉")
    if manager["status"] != "Approved":
        raise ApiError(409, "組織目前無法提出關閉申請")
    reason = text_field(body, "reason", 2000)
    ident = conn.execute("""INSERT INTO organization_closure_request
        (user_id,organization_id,reason,created_at) VALUES(?,?,?,?)""",
        (user["user_id"], oid, reason, stamp(now()))).lastrowid
    conn.execute("UPDATE organization SET status='Closing' WHERE organization_id=?", (oid,))
    return {"request_id": ident}


def decide_closure(conn, user, ident, action, body):
    request = conn.execute("""SELECT r.*,o.status AS organization_status
        FROM organization_closure_request r JOIN organization o USING(organization_id)
        WHERE r.request_id=?""", (ident,)).fetchone()
    if not request:
        raise ApiError(404, "找不到關閉申請")
    actor = user["user_id"]
    if action == "withdraw":
        if actor != request["user_id"]:
            raise ApiError(403, "只有申請人可以撤回")
    else:
        require_admin(user)
        if actor == request["user_id"]:
            raise ApiError(403, "不能審核自己的申請")
    if request["status"] != "Pending" or request["organization_status"] != "Closing":
        raise ApiError(409, "此關閉申請已處理或組織狀態已變更")
    oid, at = request["organization_id"], stamp(now())
    if action == "withdraw":
        conn.execute("""UPDATE organization_closure_request SET status='Withdrawn',withdrawn_at=?
            WHERE request_id=?""", (at, ident))
        conn.execute("UPDATE organization SET status='Approved' WHERE organization_id=?", (oid,))
        return {"ok": True}

    status = enum(body, "status", ("Approved", "Rejected"))
    note = text_field(body, "review_note", 2000, required=status == "Rejected") or ""
    if status == "Approved":
        if conn.execute("""SELECT 1 FROM event WHERE organization_id=?
            AND status='Published' AND end_time>? LIMIT 1""", (oid, at)).fetchone():
            raise ApiError(409, "仍有已發布且尚未結束的活動，請先取消或等待活動結束")
        reason = "組織已關閉"
        conn.execute("""UPDATE membership_application
            SET status='Rejected',reviewed_at=?,reviewed_by=?,review_note=?
            WHERE organization_id=? AND status='Pending'""", (at, actor, reason, oid))
        conn.execute("""UPDATE organization_request
            SET status='Rejected',reviewed_at=?,reviewed_by=?,review_note=?
            WHERE organization_id=? AND status='Pending'""", (at, actor, reason, oid))
    conn.execute("""UPDATE organization_closure_request
        SET status=?,reviewed_at=?,reviewed_by=?,review_note=? WHERE request_id=?""",
        (status, at, actor, note, ident))
    conn.execute("UPDATE organization SET status=? WHERE organization_id=?",
                 ("Closed" if status == "Approved" else "Approved", oid))
    return {"ok": True}


def page_args(query, default_size=20, max_size=100):
    page = number(query.get("page") or 1, "頁碼")
    size = min(number(query.get("page_size") or default_size, "每頁筆數"), max_size)
    return page, size


def paged(conn, sql, params, order, query, default_size=20):
    """Count and slice one filtered admin listing; the filter SQL is fixed text."""
    page, size = page_args(query, default_size)
    total = conn.execute(f"SELECT count(*) FROM ({sql})", params).fetchone()[0]
    items = rows(conn, f"SELECT * FROM ({sql}) ORDER BY {order} LIMIT :limit OFFSET :offset",
                 dict(params, limit=size, offset=(page - 1) * size))
    return dict(items=items, total=total, page=page, page_size=size)


def search_phrase(query):
    return text_field(query, "q", 150, required=False) or ""


def optional_enum(query, key, allowed):
    return enum(query, key, allowed) if query.get(key) else ""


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


def route(events, method, path, query, body):
    conn, user = events.conn, events.user
    if path == "/api/organization-closures":
        require_user(user)
        if method == "GET":
            return {"requests": closure_requests(conn, user)}
        if method == "POST":
            return submit_closure(conn, user, body)
    closure = re.fullmatch(r"/api/organization-closures/([0-9]{1,18})/(review|withdraw)", path)
    if closure and method == "POST":
        require_user(user)
        return decide_closure(conn, user, int(closure[1]), closure[2], body)
    match = re.fullmatch(r"/api/organizations/([0-9]{1,18})/membership/(resign|leave)", path)
    if method == "POST" and match:
        require_user(user)
        return change_own_membership(conn, user, int(match[1]), match[2])
    if path == "/api/organization-applications" and method == "GET":
        require_user(user)
        return application_list(conn, user)
    match = re.fullmatch(r"/api/organization-applications/(creation|membership)(?:/([0-9]{1,18})/(review|withdraw))?", path)
    if method == "POST" and match:
        kind, ident, action = match.groups()
        if ident:
            require_user(user)
            return decide_application(conn, user, kind, int(ident), action, body)
        require_applicant(user)
        submit = submit_creation if kind == "creation" else submit_membership
        return submit(conn, user, body)
    if path == "/api/organization-requests":
        require_user(user)
        if method == "GET": return {"requests": organization_requests(conn,user["user_id"])}
        if method == "POST": return submit_organization_request(conn,user,body)
    if method == "GET" and path == "/api/me":
        return {"user": user}
    if method == "GET" and path == "/api/meta":
        return metadata(conn)
    if method == "POST" and path == "/api/profile":
        require_user(user)
        name = text_field(body, "user_name", 50)
        conn.execute("UPDATE user_account SET user_name=? WHERE user_id=?", (name, user["user_id"]))
        return {"user": user_profile(conn, user["user_id"])}
    removal = re.fullmatch(r"/api/events/([0-9]{1,18})/attendees/([0-9]{1,18})/remove", path)
    if method == "POST" and removal:
        require_user(user)
        return events.remove_attendee(int(removal[1]), int(removal[2]))
    if method == "GET" and path == "/api/spotlight":
        return events.spotlight()
    if method == "GET" and path == "/api/official-events":
        return ntu_event_sync.directory()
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
                raise ApiError(403, "僅供該活動主辦者查看")
            return {"attendees": rows(conn, """SELECT r.user_id,u.user_name,u.email,r.status,r.registered_at,r.cancelled_at
                FROM registration r JOIN user_account u USING(user_id) WHERE r.event_id=?
                ORDER BY r.registered_at DESC,r.registration_id DESC""", (eid,))}
    if method == "GET" and path == "/api/mine":
        return events.mine()
    if path == "/api/admin" or path.startswith("/api/admin/"):
        require_admin(user)
        request_match=re.fullmatch(r"/api/admin/organization-requests/([0-9]{1,18})",path)
        if method == "POST" and request_match:
            return review_organization_request(conn,user,int(request_match[1]),body)
        if method == "GET" and path == "/api/admin":
            try:
                return admin_overview(events)
            except (OSError, RuntimeError, ValueError) as exc:
                raise ApiError(503, "行為統計暫時無法使用") from exc
        if method == "GET" and path == "/api/admin/accounts":
            return admin_accounts(conn, query)
        if method == "GET" and path == "/api/admin/organizations":
            return admin_organizations(conn, query)
        org_members = re.fullmatch(r"/api/admin/organizations/([0-9]{1,18})/members", path)
        if method == "GET" and org_members:
            return admin_organization_members(conn, int(org_members[1]), query)
        if method == "GET" and path == "/api/admin/events":
            return admin_events(conn, query)
        if method == "GET" and path == "/api/admin/applications":
            return admin_applications(conn, query)
        account = re.fullmatch(r"/api/admin/accounts/([0-9]{1,18})", path)
        if method == "DELETE" and account:
            uid = int(account[1])
            if uid == user["user_id"]:
                raise ApiError(409, "無法刪除目前登入的管理員帳號")
            protect_last_manager(conn, uid)
            # Keep the historical foreign key. The placeholder cannot be a signup email.
            if not conn.execute("""UPDATE user_account SET account_status='Deactivated',
                    user_name='已刪除帳號', email='deleted:' || user_id, password_hash='!'
                    WHERE user_id=? AND email <> 'deleted:' || user_id""", (uid,)).rowcount:
                raise ApiError(404, "找不到帳號")
            conn.execute("DELETE FROM favorite WHERE user_id=?", (uid,))
            return {"ok": True}
        if method == "POST" and path == "/api/admin/accounts/status":
            uid = number(body.get("user_id"), "使用者")
            status = enum(body, "account_status", ("Active", "Suspended", "Deactivated"))
            if uid == user["user_id"]:
                raise ApiError(409, "不可停用目前管理員帳號")
            if status != "Active":
                # A suspended manager no longer counts, so the same last-manager rule applies.
                protect_last_manager(conn, uid)
            if not conn.execute("""UPDATE user_account SET account_status=?
                    WHERE user_id=? AND email <> 'deleted:' || user_id""", (status, uid)).rowcount:
                raise ApiError(404, "找不到帳號")
            return {"ok": True}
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
            admin_member(conn,body,user["user_id"])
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
            if method == "POST" and path in ("/api/login","/api/signup","/api/signup/verify","/api/signup/resend","/api/logout"):
                return auth(conn,path,body,token)
            # Acquire the write lock before reading either permissions or the
            # remaining capacity; a competing request then sees the committed result.
            conn.execute("BEGIN" if method == "GET" else "BEGIN IMMEDIATE")
            user = user_profile(conn,session_user(token))
            if method == "POST" and path == "/api/password":
                return change_password(conn,user,body,token)
            result = route(Events(conn,user,visitor),method,path,query,body)
            return 200,result,{}
    except signup.SignupError as exc:
        raise ApiError(exc.status, str(exc)) from exc
    except sqlite3.IntegrityError as exc:
        raise ApiError(409, "資料與現有紀錄或活動限制衝突，請檢查後重試") from exc
    except sqlite3.OperationalError as exc:
        if "locked" in str(exc).lower() or "busy" in str(exc).lower():
            raise ApiError(503, "系統忙碌中，請稍後重試") from exc
        raise
