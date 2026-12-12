"""Give an existing data directory a cast of loginable demo accounts for the class presentation.

Run once after the first `python3 server.py` (or after restoring a backup):

    NTU_DATA_DIR=fresh-demo python3 demo_personas.py

Every account below uses the demo password Demo2026!. The script reuses simulated
accounts member5–member11, so no rows are added to user_account; it renames them,
sets a password, and creates memberships, pending applications, registrations and
favourites through the same API functions the website uses, inside one transaction.
It also adds a batch of upcoming demo events (marked 示範加開場次) spread from now
until 2027-02-20, five of which have exactly one seat left, so live demos never run
out of open events. Running it again changes nothing.
"""
import random
from contextlib import closing
from datetime import datetime, timedelta

import api
import db
import server
from memberships import set_membership

ADMIN = 3
PERSONAS = [
    # user_id, display name, what the account demonstrates
    (5, "林柏宇", "台大桌球隊負責人"),
    (6, "陳怡君", "吉他社負責人（組織待平台管理員核准）"),
    (7, "張家豪", "台大管院學生會成員，已申請升任負責人"),
    (8, "黃詩涵", "台大桌球隊成員"),
    (9, "李承恩", "已申請加入台大管院學生會"),
    (10, "吳品妤", "已申請成立攝影社"),
    (11, "周子晴", "一般學生，已報名與收藏多場活動"),
]


def open_events(conn, uid, limit):
    """Upcoming public events this person may register for right now."""
    now = api.stamp(api.now())
    return [r[0] for r in conn.execute("""
        SELECT e.event_id FROM event e
        WHERE e.status='Published' AND e.registration_type='Internal' AND e.created_by<>?
          AND e.registration_start<=? AND e.registration_end>? AND e.start_time>?
          AND e.capacity > 1 + (SELECT count(*) FROM registration r WHERE r.event_id=e.event_id AND r.status='Confirmed')
          AND NOT EXISTS (SELECT 1 FROM event_audience a WHERE a.event_id=e.event_id)
          AND NOT EXISTS (SELECT 1 FROM registration r WHERE r.event_id=e.event_id AND r.user_id=?)
        ORDER BY e.start_time LIMIT ?""", (uid, now, now, now, uid, limit))]


# Accounts created by the original seed; listed so the printout is the complete set.
BASE_ACCOUNTS = [
    ("admin@ntu.example", "平台管理員", "審核組織成立與關閉、管理帳號、分類與活動"),
    ("manager@ntu.example", "校園策展人", "台大管院學生會負責人：審核加入與升任、以組織名義發起活動"),
    ("student@ntu.example", "學生一號", "台大管院學生會成員"),
    ("student2@ntu.example", "學生二號", "不屬於任何組織（可示範成員限定活動被擋、搶最後一席）"),
]


def print_accounts():
    print("可登入的示範帳號（密碼皆為 Demo2026!）：")
    rows = BASE_ACCOUNTS + [(f"member{uid}@ntu.example", name, role) for uid, name, role in PERSONAS]
    width = max(len(email) for email, _, _ in rows)
    for email, name, role in rows:
        print(f"  {email.ljust(width)}  {name}：{role}")


DEMO_MARK = "（示範加開場次）"
LAST_DAY = datetime(2027, 2, 20, 14, 0)
# (host user, host organization) in rotation; none of them is a student demo account.
HOSTS = [(2, 1), (5, 2), (6, None), (2, 1), (5, 2)]
LAST_SEAT_CAPACITIES = [12, 20, 15, 30, 25]


def add_demo_events(conn):
    """Upcoming events spread to 2027-02-20; the first five leave exactly one seat."""
    if conn.execute("SELECT 1 FROM event WHERE description LIKE ?", (f"%{DEMO_MARK}",)).fetchone():
        return 0
    rng = random.Random(20261211)
    now = api.now().replace(second=0, microsecond=0)
    first = (now + timedelta(days=7)).replace(hour=14, minute=0)  # still open a week later
    count = 16
    step = (LAST_DAY - first) / (count - 1)
    created = 0
    for i in range(count):
        title, description, categories, venue = db.WORKSHOPS[(i + 3) % len(db.WORKSHOPS)]
        start = (first + step * i).replace(hour=[14, 19, 10, 15][i % 4], minute=0)
        owner, organization = HOSTS[i % len(HOSTS)]
        later = i >= count - 3  # registration opens in January: shows the 尚未開放 state
        opens = datetime(2027, 1, 5, 9, 0) if later else now - timedelta(days=rng.randint(1, 5))
        closes = start - timedelta(hours=12)
        last_seat = i < len(LAST_SEAT_CAPACITIES)
        capacity = LAST_SEAT_CAPACITIES[i] if last_seat else rng.choice((30, 40, 50, 60, 80))
        eid = db._event(conn, f"{title}｜{start.month}月場", description + DEMO_MARK, categories, venue,
                        db.stamp(start), db.stamp(start + timedelta(hours=2)), db.stamp(opens), db.stamp(closes),
                        owner=owner, organization=organization, capacity=capacity)
        created += 1
        if later:
            continue
        filled = capacity - 1 if last_seat else int(capacity * rng.uniform(0.2, 0.6))
        span = max(60, int((now - opens).total_seconds()) - 60)
        conn.executemany("INSERT INTO registration(user_id,event_id,registered_at,status) VALUES(?,?,?,'Confirmed')",
                         [(uid, eid, db.stamp(opens + timedelta(seconds=rng.randrange(span))))
                          for uid in rng.sample(range(12, 805), filled)])
        conn.executemany("INSERT INTO favorite(user_id,event_id,created_at) VALUES(?,?,?)",
                         [(uid, eid, db.stamp(opens + timedelta(seconds=rng.randrange(span))))
                          for uid in rng.sample(range(12, 805), rng.randint(3, 15))])
    return created


def main():
    server.initialize()
    with closing(db.connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        added = add_demo_events(conn)
        if conn.execute("SELECT 1 FROM user_account WHERE user_id=7 AND user_name='張家豪'").fetchone():
            conn.commit()
            print(f"示範帳號已建立過；新增示範活動 {added} 場。")
            print_accounts()
            return
        password = db.hash_password(db.DEMO_PASSWORD)
        for uid, name, _ in PERSONAS:
            if not conn.execute("""UPDATE user_account SET user_name=?,password_hash=?,account_status='Active'
                    WHERE user_id=? AND email=?""", (name, password, uid, f"member{uid}@ntu.example")).rowcount:
                raise SystemExit(f"找不到 member{uid}@ntu.example，請使用專案初始資料建立的資料目錄")
        set_membership(conn, 1, 7, "Member", "Active", ADMIN)
        set_membership(conn, 2, 8, "Member", "Active", ADMIN)
        profile = lambda uid: api.user_profile(conn, uid)
        api.submit_membership(conn, profile(7), dict(organization_id=1, application_type="Promotion",
                              target_role="Manager", qualification="現任活動長，負責期末交流夜的場地與報名。"))
        api.submit_membership(conn, profile(9), dict(organization_id=1, application_type="Join",
                              target_role="Member", qualification="管院大二，想參加學生會的活動。"))
        api.submit_creation(conn, profile(10), dict(
            organization_name="攝影社", organization_type="Club", description="每月一次校園外拍與作品分享。",
            applicant_position="創社社長", qualification="已召集 15 位創始社員並完成社團章程草案。",
            contact_email="member10@ntu.example", verification_note="社團章程草案與創始社員名單可於審核時提供。"))
        for uid, count in ((11, 3), (7, 2), (8, 2), (9, 1)):
            events = api.Events(conn, profile(uid), None)
            for eid in open_events(conn, uid, count):
                events.register(eid)
        events = api.Events(conn, profile(11), None)
        for eid in open_events(conn, 11, 2):
            events.favorite(eid, {"active": True})
        conn.commit()
    print(f"已新增示範活動 {added} 場（其中 5 場只剩 1 個名額）。" if added else "示範活動已存在，未重複新增。")
    print_accounts()

if __name__ == "__main__":
    main()
