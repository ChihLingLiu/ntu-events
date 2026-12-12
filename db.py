"""Relational database and the reproducible NTU Events course dataset."""

import hashlib
import hmac
import os
import random
import secrets
import sqlite3
from migrations import migrate, supported_version
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TAIPEI = timezone(timedelta(hours=8))
DEMO_PASSWORD = "Demo2026!"
ITERATIONS = 600_000


def connect(directory=None):
    directory = Path(directory if directory is not None else os.environ.get("NTU_DATA_DIR", ROOT / "data"))
    directory.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(directory / "events.sqlite3", timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    # SQLite REPLACE executes implicit DELETE triggers only in recursive mode.
    con.execute("PRAGMA recursive_triggers = ON")
    return con


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2-sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password, encoded):
    try:
        method, iterations, salt, digest = encoded.split("$")
        if method != "pbkdf2-sha256" or int(iterations) != ITERATIONS:
            return False
        derived = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
        return hmac.compare_digest(derived, bytes.fromhex(digest))
    except (AttributeError, TypeError, ValueError):
        return False


def stamp(moment):
    return moment.isoformat(timespec="seconds")


def _people(con, anchor):
    joined = stamp(min(anchor - timedelta(days=730), datetime(2025, 1, 1)))
    demo = [("學生一號", "student"), ("校園策展人", "manager"), ("平台管理員", "admin"), ("學生二號", "student2")]
    con.executemany(
        "INSERT INTO user_account(user_name,email,password_hash,created_at,account_status) VALUES(?,?,?,?,'Active')",
        [(name, f"{email}@ntu.example", hash_password(DEMO_PASSWORD), joined) for name, email in demo],
    )
    # Synthetic participant identities have no usable password.
    con.executemany(
        "INSERT INTO user_account(user_id,user_name,email,password_hash,created_at,account_status) VALUES(?,?,?,'!',?,'Active')",
        ((i, f"校園成員 {i:03d}", f"member{i}@ntu.example", joined) for i in range(5, 805)),
    )
    con.executemany("INSERT INTO role VALUES(?,?)", [(1, "User"), (2, "Admin")])
    con.execute("INSERT INTO user_role SELECT user_id,1 FROM user_account")
    con.execute("INSERT INTO user_role VALUES(3,2)")
    con.executemany("INSERT INTO organization(organization_id,organization_name,description,created_at,status) VALUES(?,?,?,?,?)", [
        (1, "台大管院學生會", "課程示範：管院學生活動組織，非官方授權帳號。", joined, "Approved"),
        (2, "台大桌球隊", "課程示範：桌球練習與交流，非官方授權帳號。", joined, "Approved"),
        (3, "吉他社", "課程示範：吉他練習與演出，非官方授權帳號。", joined, "Pending"),
    ])
    con.executemany("INSERT INTO organization_member(organization_id,user_id,member_role,joined_at) VALUES(?,?,?,?)", [
        (1, 2, "Manager", joined), (1, 1, "Member", joined), (2, 5, "Manager", joined),
        (3, 6, "Manager", joined),
    ])
    con.executemany("INSERT INTO category(category_name,is_active) VALUES(?,1)", [
        (name,) for name in ("學術講座", "藝文展演", "社團生活", "運動健康", "職涯探索", "實作工作坊", "其他")
    ])
    con.executemany("INSERT INTO venue(venue_name,address) VALUES(?,?)", [
        ("第一學生活動中心", "校總區・椰林大道"), ("博雅教學館", "校總區・博雅教學館"),
        ("醉月湖畔", "校總區・醉月湖"), ("綜合體育館", "校總區・新生南路側"),
        ("總圖書館", "校總區・椰林大道東側"), ("社會科學院", "校總區・社科院"),
        ("錢思亮紀念講堂", "綜合教學館二樓"), ("卓越研究大樓四樓", "水源校區"),
        ("思亮館國際會議廳", "校總區・思亮館"),
    ])


# Relative dates keep the internal registration examples usable in a fresh installation.
WORKSHOPS = [
    ("暗房裡的臺大：底片沖洗體驗", "帶一卷拍完的黑白底片，一起認識顯影、定影與掃描。材料由現場提供。", [6, 2], 1),
    ("沿著醉月湖，讀一首詩", "在湖邊讀詩、交換一本最近喜歡的書。歡迎帶來自己寫的三行短詩。", [2, 3], 3),
    ("資料視覺化的第一堂課", "以校園開放資料練習清理、整理與圖表設計，請攜帶筆記型電腦。", [6, 1], 2),
    ("校園野鳥觀察散步", "從鳥鳴辨識到棲地觀察，沿醉月湖記下季節裡的第一份野外筆記。", [3], 3),
    ("排球入門：從第一個低手傳球開始", "分組練習接球與舉球，最後來一場友善交流賽。", [4], 4),
    ("田野筆記的寫作練習", "透過訪談與聲音地圖，把日常觀察寫成能分享的小故事。", [1, 6], 6),
    ("午休職人講堂：設計研究的一天", "用實際案例認識訪談、原型與跨部門溝通，開放現場提問。", [5], 0),
    ("週五室內樂分享夜", "聽學生演奏者拆解排練筆記，一起認識弦樂四重奏。", [2], 1),
    ("用開放資料找出城市交通熱點", "從資料欄位讀起，分組完成一張說得出故事的交通分析圖。", [1, 6], 2),
    ("履歷診療室：說好你的專案故事", "帶一份草稿，以兩兩互評和引導提問整理作品與經歷。", [5, 6], 6),
    ("晚風慢跑團", "從操場進行跑姿練習，完成適合初跑者的校園路線。", [4, 3], 4),
    ("書頁之間：獨立刊物交換會", "翻閱同學自製的小誌，一起討論編輯、印刷與發行。", [2, 3], 5),
]


# Published public facts transcribed from the linked official NTU session listings.
# Attendance, favorites and internal demo registrations are never imported from these sites.
PUBLIC_SESSIONS = [
    ("臺大創新高峰論壇 NTU Innovation Summit", "產業界與學界討論 AI 與校園創新。", 7, [1, 5],
     "2026-12-05T09:00:00", "2026-12-05T12:00:00", "2026-10-26T09:00:00", "2026-12-04T17:00:00", "20267400_01"),
    ("探索之夜｜探索學習分享會", "聽同學分享保留學籍、自主安排探索學習的經驗。", 8, [3, 5],
     "2026-12-03T19:00:00", "2026-12-03T20:30:00", "2026-11-13T00:00:00", "2026-12-02T12:00:00", "2026K600_03"),
    ("甲骨文裡的上古兵器｜新書分享會", "從考古資料與漢字看古代中國的兵器。", 9, [1, 2],
     "2026-12-12T14:00:00", "2026-12-12T16:00:00", "2026-11-17T10:00:00", "2026-12-11T00:00:00", "2026H200_01"),
]


def _event(con, title, description, categories, venue, start, end, opens, closes, *,
           owner, organization, capacity=None, external_url=None, status="Published"):
    cursor = con.execute("""
        INSERT INTO event(created_by,organization_id,venue_id,title,description,start_time,end_time,
             location_type,online_url,registration_type,registration_start,registration_end,
             registration_url,capacity,status,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'Draft',?)
    """, (owner, organization, venue or None, title, description, start, end,
          "Physical" if venue else "Online", None if venue else "https://example.org/ntu-events/demo-room",
          "External" if external_url else "Internal", opens, closes, external_url, capacity, opens))
    event_id = cursor.lastrowid
    con.executemany("INSERT INTO event_category VALUES(?,?)", [(event_id, cat) for cat in categories])
    con.execute("UPDATE event SET status=? WHERE event_id=?", (status, event_id))
    return event_id


def _internal(con, template, start, opens, capacity, *, owner, organization, suffix="", status="Published"):
    title, description, categories, venue = template
    return _event(con, title + suffix, description + "（課程展示活動）", categories, venue,
                  stamp(start), stamp(start + timedelta(hours=2)), stamp(opens), stamp(start - timedelta(hours=1)),
                  owner=owner, organization=organization, capacity=capacity, status=status)


def _interactions(con, rng, event_id, opens, until, nreg, nfav):
    # Use unique participants per event. Seed at/before the snapshot time.
    minutes = max(1, int((until-opens).total_seconds() // 60))
    registrations = []
    for i, uid in enumerate(rng.sample(range(10, 805), nreg)):
        when = opens + timedelta(minutes=rng.randrange(minutes))
        cancelled = i % 13 == 0
        registrations.append((uid, event_id, stamp(when), "Cancelled" if cancelled else "Confirmed",
                              stamp(min(when + timedelta(minutes=32), until)) if cancelled else None))
    con.executemany("INSERT INTO registration(user_id,event_id,registered_at,status,cancelled_at) VALUES(?,?,?,?,?)",
                    registrations)
    con.executemany("INSERT INTO favorite(user_id,event_id,created_at) VALUES(?,?,?)",
                    [(uid, event_id, stamp(opens + timedelta(minutes=rng.randrange(minutes))))
                     for uid in rng.sample(range(10, 805), nfav)])


def _seed(con, anchor=None, public_sessions=PUBLIC_SESSIONS):
    if anchor is None:
        seed_date = os.environ.get("NTU_SEED_DATE")
        anchor = (datetime.fromisoformat(seed_date) if seed_date else datetime.now(TAIPEI)).replace(
            hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    rng = random.Random(11507)
    _people(con, anchor)
    for i, template in enumerate(WORKSHOPS):
        # Keep the one-seat concurrency fixture open for the entire presentation period.
        days_ahead = 30 if i == 0 else 2 + i*2
        start = anchor + timedelta(days=days_ahead, hours=13 + i%5)
        opens = anchor - timedelta(days=6 + i%4)
        event_id = _internal(con, template, start, opens, 1 if i == 0 else 40 + i*3,
                             owner=2 if i % 3 != 1 else 1, organization=1 if i % 3 != 1 else None)
        _interactions(con, rng, event_id, opens, anchor, 0 if i == 0 else 4 + i*2, rng.randint(2, 24))
    for title, description, venue, cats, start, end, opens, closes, source in public_sessions:
        url = "https://my.ntu.edu.tw/actregister/sessionList.aspx?actID=" + source
        _event(con, title, description + "（臺大公開活動，場次與報名異動依官方公告。）",
               cats, venue, start, end, opens, closes, owner=3, organization=None, external_url=url)
    # Private draft, and past editions with realistic enrollment volumes for SQL analysis.
    _internal(con, WORKSHOPS[2], anchor + timedelta(days=21), anchor-timedelta(days=1), 30,
              owner=2, organization=1, suffix="｜籌備中", status="Draft")
    for i in range(120):
        template = WORKSHOPS[i % len(WORKSHOPS)]
        start = anchor - timedelta(days=3 + i*2) + timedelta(hours=14 + i%4)
        opens = start - timedelta(days=14)
        attendance = rng.randint(85, 155)
        event_id = _internal(con, template, start, opens, attendance+rng.randint(1, 25),
                             owner=5, organization=2, suffix=f"｜{start:%Y.%m.%d}")
        _interactions(con, rng, event_id, opens, start-timedelta(hours=2), attendance, rng.randint(35, 120))


def ensure_other_category(con):
    """Older databases predate the catch-all category; add it once, never rename user data."""
    with con:
        con.execute("""INSERT INTO category(category_name,is_active)
            SELECT '其他',1 WHERE NOT EXISTS (SELECT 1 FROM category WHERE category_name='其他')""")


def init_db():
    with closing(connect()) as con:
        supported_version(con)
        seeded = migrate(con, seed=_seed)
        con.execute("PRAGMA journal_mode=WAL")
        return seeded


if __name__ == "__main__":
    init_db()
