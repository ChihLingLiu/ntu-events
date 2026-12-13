"""Build an isolated NTU Events dataset using the existing schema and DBM format."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # 專案根目錄，供 import db、api 等模組
import argparse
import itertools
import json
import os
import platform
import random
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from time import perf_counter

import analytics
import db
from memberships import set_membership
from migrations import migrate
from p6_validation import validate

DEFAULT_SEED = 11507
DEFAULT_DATE = date(2026, 12, 6)
DAY = timedelta(days=1)
OPERATOR = 3


@dataclass(frozen=True)
class Size:
    users: int
    organizations: int
    members: int
    events: int
    views: int


# Totals include the existing 804 users, 3 organizations and 136 events.
SIZES = {
    "small": Size(1000, 9, 120, 200, 2500),
    "medium": Size(5000, 48, 3000, 1600, 80000),
    "large": Size(15000, 153, 15000, 6000, 500000),
    # For the index/performance chapter: about 2.5 million registration rows.
    "xlarge": Size(80000, 400, 80000, 75000, 1000000),
}


@dataclass
class Organization:
    oid: int
    founder: int
    members: list
    closure: str = ""


def review_times(anchor, rng, state):
    if state == "Pending":
        return db.stamp(anchor - DAY * rng.randint(16, 22)), None, None
    submitted = anchor - DAY * rng.randint(515, 620)
    decided = submitted + DAY * rng.randint(1, 21)
    return (db.stamp(submitted), db.stamp(decided) if state != "Withdrawn" else None,
            db.stamp(decided) if state == "Withdrawn" else None)


def membership_request(conn, rng, anchor, org, uid, kind, role, state, after=None):
    created, reviewed, withdrawn = review_times(anchor, rng, state)
    if after is not None:
        created = db.stamp(datetime.fromisoformat(after) + DAY * rng.randint(1, 6))
        reviewed = db.stamp(datetime.fromisoformat(created) + DAY * rng.randint(1, 12))
    ident = conn.execute("""INSERT INTO membership_application(
        user_id,organization_id,application_type,target_role,qualification,status,created_at,
        reviewed_at,reviewed_by,review_note,withdrawn_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (uid, org.oid, kind, role, "曾籌辦工作坊" if role == "Manager" else "", state,
         created, reviewed, org.founder if reviewed else None,
         "本期招募已額滿" if state == "Rejected" else "", withdrawn)).lastrowid
    if state == "Approved":
        set_membership(conn, org.oid, uid, role, "Active", org.founder,
                       membership_application_id=ident, at=reviewed)
    return reviewed


def make_organizations(conn, rng, anchor, size):
    count = size.organizations - 3
    founders = list(range(805, 805 + count))
    participants = range(805 + count, size.users + 1)
    weights = [rng.lognormvariate(0, 0.55) for _ in founders]
    # Allocate exact membership volume with a minimum cohort per organization.
    allocations = Counter(rng.choices(range(count), weights, k=size.members - 4 - 7 * count))
    orgs = []
    for idx, founder in enumerate(founders):
        name = f"模擬{('藝文', '科學', '運動', '服務', '職涯')[idx % 5]}研習團體 {idx + 1:03d}"
        org_type = ("Club", "Team", "StudentAssociation")[idx % 3]
        created = db.stamp(anchor - DAY * rng.randint(665, 710))
        formed = db.stamp(datetime.fromisoformat(created) + DAY * rng.randint(2, 20))
        oid = conn.execute("""INSERT INTO organization(organization_name,organization_type,description,created_at,status)
            VALUES(?,?,?,?,'Approved')""", (name, org_type, "P6 課程合成組織", formed)).lastrowid
        app = conn.execute("""INSERT INTO organization_application(user_id,organization_name,organization_type,
            description,applicant_position,qualification,contact_email,verification_note,organization_id,status,
            created_at,reviewed_at,reviewed_by) VALUES(?,?,?,'P6 課程合成組織','召集人','組織成立會議',?,
            '合成會議紀錄',?,'Approved',?,?,?)""",
            (founder, name, org_type, f"lab{founder}@ntu.example", oid, created, formed, OPERATOR)).lastrowid
        set_membership(conn, oid, founder, "Manager", "Active", OPERATOR,
                       organization_application_id=app, at=formed)
        members = rng.sample(participants, 6 + allocations[idx])
        org = Organization(oid, founder, members)
        orgs.append(org)
        for pos, uid in enumerate(members):
            reviewed = membership_request(conn, rng, anchor, org, uid, "Join", "Member", "Approved")
            if pos == 0:
                membership_request(conn, rng, anchor, org, uid, "Promotion", "Manager", "Approved", after=reviewed)
        # Extra applications exercise all outcomes without overlapping a current membership.
        member_set = set(members)
        extra_users = draw_users(rng, participants, 3, excluded=member_set)
        closure = ("Approved", "Pending", "Rejected", "Withdrawn")[idx % 4] if idx < 4 or idx % 11 == 0 else ""
        org.closure = closure
        for uid, state in zip(extra_users, ("Rejected", "Withdrawn", "Pending")):
            membership_request(conn, rng, anchor, org, uid, "Join", "Member", state)

    for idx, state in enumerate(("Rejected", "Withdrawn", "Pending") * max(1, count // 8)):
        created, reviewed, withdrawn = review_times(anchor, rng, state)
        conn.execute("""INSERT INTO organization_application(user_id,organization_name,organization_type,description,
            applicant_position,qualification,contact_email,verification_note,status,created_at,reviewed_at,
            reviewed_by,review_note,withdrawn_at) VALUES(?,?,'Club','合成申請','召集人','研習計畫',?,
            '合成佐證',?,?,?,?,?,?)""",
            (participants[idx], f"模擬待成立團體 {idx + 1:03d}", f"proposal{idx}@ntu.example",
             state, created, reviewed, OPERATOR if reviewed else None,
             "需補充組織目的" if state == "Rejected" else "", withdrawn))
    return orgs


def close_organizations(conn, anchor, orgs):
    for org in orgs:
        if not org.closure:
            continue
        state = org.closure
        conn.execute("UPDATE organization SET status='Closing' WHERE organization_id=?", (org.oid,))
        conn.execute("""INSERT INTO organization_closure_request(
            user_id,organization_id,reason,status,created_at,reviewed_at,reviewed_by,review_note,withdrawn_at)
            VALUES(?,?,'本期工作結束',?,?,?,?,?,?)""",
            (org.founder, org.oid, state, db.stamp(anchor - DAY * 14),
             db.stamp(anchor - 2 * DAY) if state in ("Approved", "Rejected") else None,
             OPERATOR if state in ("Approved", "Rejected") else None,
             "仍有後續籌備" if state == "Rejected" else "",
             db.stamp(anchor - 3 * DAY) if state == "Withdrawn" else None))
        if state == "Approved":
            conn.execute("""UPDATE membership_application SET status='Rejected',reviewed_at=?,
                            reviewed_by=?,review_note='組織已關閉' WHERE organization_id=? AND status='Pending'""",
                         (db.stamp(anchor - 2 * DAY), OPERATOR, org.oid))
        if state != "Pending":
            conn.execute("UPDATE organization SET status=? WHERE organization_id=?",
                         ("Closed" if state == "Approved" else "Approved", org.oid))


def make_events(conn, rng, anchor, size, orgs):
    # Repeated placement in this pool gives frequent users more chances to participate.
    active = range(805, size.users + 1)
    regulars = rng.sample(active, len(active) // 5)
    public_pool = list(active) + regulars * 5
    seeded_events = conn.execute("SELECT count(*) FROM event").fetchone()[0]
    hosts = rng.choices(orgs, [len(org.members) for org in orgs], k=size.events - seeded_events)
    templates = rng.choices(db.WORKSHOPS, (12, 9, 10, 7, 6, 6, 5, 4, 4, 3, 3, 2), k=len(hosts))
    seasonal_days = [age for age in range(2, 450) for _ in range(
        4 if (anchor - DAY * age).month in (3, 4, 5, 9, 10, 11, 12) else 1)]
    view_sources = []
    for idx, (host, template) in enumerate(zip(hosts, templates)):
        personal = rng.random() < 0.16
        restricted = not personal and rng.random() < 0.18
        organization = None if personal else host.oid
        owner = rng.choice(active) if personal else host.founder
        upcoming = rng.random() < 0.20 and (personal or not host.closure)
        age = rng.choice(seasonal_days)
        if not personal and host.closure:
            age = max(age, 22)  # Completed before the closure workflow.
        start = anchor + (DAY * rng.randint(2, 32) if upcoming else -DAY * age) + timedelta(hours=14)
        opens = min(start - DAY * rng.randint(8, 25), anchor - DAY)
        closes = start - timedelta(hours=2)
        upper = min(closes, anchor)
        low_interest = rng.random()
        capacity = rng.choice((16, 24, 32, 40, 60, 90, 120))
        if restricted:
            capacity = min(capacity, len(host.members))
        popularity = rng.lognormvariate(0, 0.85)
        draft = low_interest < 0.025 and (personal or host.closure != "Approved")
        cancelled = not draft and low_interest > 0.95
        title, description, categories, venue = template
        eid = db._event(conn, f"{title}｜模擬場次 {idx + 1:04d}", description + "（P6 合成活動）",
                       categories, venue, db.stamp(start), db.stamp(start + timedelta(hours=2)),
                       db.stamp(opens), db.stamp(closes), owner=owner, organization=organization,
                       capacity=capacity, status="Draft" if draft else "Published")
        if restricted:
            conn.execute("INSERT INTO event_audience(event_id) VALUES(?)", (eid,))
        if draft:
            continue
        pool = host.members if restricted else public_pool
        utilization = min(1, (0.30 + 0.55 * rng.random()) * popularity ** 0.55)
        confirmed = 0 if low_interest < 0.085 else int(capacity * utilization)
        # If final enrollment is full, cancel the early cohort before admitting replacements.
        cancellations = min(confirmed // 6, 10)
        sample = draw_users(rng, pool, min(confirmed + cancellations, len(host.members))
                            if restricted else confirmed + cancellations, owner)
        span = (upper - opens) // timedelta(seconds=1)
        registration_rows = []
        for pos, uid in enumerate(sample):
            early = pos < cancellations
            when = opens + timedelta(seconds=rng.randrange(1, span // 3) if early
                                     else rng.randrange(span // 3, span))
            registration_rows.append((uid, eid, db.stamp(when)))
            if early:
                conn.execute("INSERT INTO registration(user_id,event_id,registered_at,status) VALUES(?,?,?,'Confirmed')",
                             registration_rows.pop())
                conn.execute("""UPDATE registration SET status='Cancelled',cancelled_at=?
                              WHERE event_id=? AND user_id=?""",
                             (db.stamp(when + timedelta(seconds=1)), eid, uid))
        conn.executemany("INSERT INTO registration(user_id,event_id,registered_at,status) VALUES(?,?,?,'Confirmed')", registration_rows)
        favorites = min(len(host.members), int(4 + 8 * popularity)) if restricted else min(65, int(4 + 8 * popularity))
        conn.executemany("INSERT INTO favorite VALUES(?,?,?)",
                         ((uid, eid, db.stamp(opens + timedelta(seconds=rng.randrange(span))))
                          for uid in draw_users(rng, pool, favorites, owner)))
        if cancelled:
            conn.execute("UPDATE event SET status='Cancelled' WHERE event_id=?", (eid,))
            conn.execute("INSERT INTO event_cancellation VALUES(?,?,?,?)",
                         (eid, db.stamp(upper), owner, "合成情境：場地異動"))
        view_sources.append((eid, opens, upper, host.members if restricted else None, popularity))
    return view_sources


def draw_users(rng, pool, count, owner=None, excluded=()):
    users = set(excluded)
    target = len(users) + count
    while len(users) < target:
        uid = rng.choice(pool)
        if uid != owner and uid not in users:
            users.add(uid)
            yield uid


def write_views(directory, rng, anchor, size, sources):
    weights = [min(12, popularity ** 1.45) for _, _, _, _, popularity in sources]
    allocations = Counter()
    # Bound temporary memory even when the view count is large.
    for first in range(0, size.views, 10000):
        allocations.update(rng.choices(range(len(sources)), weights, k=min(10000, size.views - first)))
    active = range(805, size.users + 1)
    frequent = rng.sample(active, len(active) // 5)
    sequence = itertools.count(1)
    with analytics._database(directory=directory) as store:
        for idx, (eid, opens, upper, members, _) in enumerate(sources):
            cohort = rng.sample(members or frequent, min(len(members or frequent), 25))
            span = (upper - opens) // timedelta(seconds=1)
            for _ in range(allocations[idx]):
                uid = rng.choice(cohort if rng.random() < 0.65 else members or active)
                at = (opens + timedelta(seconds=rng.randrange(span))).replace(tzinfo=db.TAIPEI)
                key, payload = analytics.log_entry("view", eid, f"u:{uid}", at, f"{next(sequence):032x}")
                store[key.encode()] = payload
        store[b"seed/version"] = b"1"


def generate(directory, profile, seed, day):
    directory = Path(directory).absolute()
    resolved = directory.resolve()
    protected = (db.ROOT / "data", Path(os.environ.get("NTU_DATA_DIR", db.ROOT / "data")).resolve())
    if any(resolved == path.resolve() or path.resolve() in resolved.parents for path in protected):
        raise ValueError("請指定正式資料目錄以外的新目錄")
    if not date(2000, 1, 1) <= day <= date(2099, 12, 31):
        raise ValueError("基準日期須介於 2000-01-01 與 2099-12-31")
    size = SIZES[profile]
    directory.mkdir(parents=True, exist_ok=False)
    marker = directory / ".p6-incomplete"
    marker.touch()
    anchor = datetime.combine(day, time())
    rng = random.Random(seed)
    start = perf_counter()
    with closing(db.connect(directory)) as conn:
        # Install through the existing fresh migration, then populate with foreign keys enabled.
        migrate(conn, seed=lambda con: None)
        conn.execute("PRAGMA journal_mode=WAL")
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            public = [session for session in db.PUBLIC_SESSIONS if session[6] <= db.stamp(anchor)]
            db._seed(conn, anchor, public)
            conn.execute("""INSERT INTO membership_history(organization_id,user_id,to_role,to_status,change_type,changed_at)
                            SELECT organization_id,user_id,member_role,status,'Baseline',joined_at FROM organization_member""")
            conn.executemany("""INSERT INTO user_account VALUES(?,?,?,'!',?,'Active')""",
                             ((uid, f"合成參與者 {uid:05d}", f"lab{uid}@ntu.example", db.stamp(anchor - 735 * DAY))
                              for uid in range(805, size.users + 1)))
            conn.execute("INSERT INTO user_role SELECT user_id,1 FROM user_account WHERE user_id>=805")
            orgs = make_organizations(conn, rng, anchor, size)
            sources = make_events(conn, rng, anchor, size, orgs)
            for org in orgs:
                # Registrations precede this departure, so they stay valid as history.
                set_membership(conn, org.oid, org.members[-1], "Member", "Left", org.members[-1],
                               at=db.stamp(anchor - 16 * DAY if org.closure in ("Approved", "Pending") else anchor))
            close_organizations(conn, anchor, orgs)
            conn.execute("ANALYZE")
    write_views(directory, rng, anchor, size, sources)
    generated = perf_counter()
    report = validate(directory, anchor)
    expected = {"user_account": size.users, "organization": size.organizations,
                "organization_member": size.members, "event": size.events}
    if any(report["tables"][table] != count for table, count in expected.items()) or report["views"]["total"] != size.views:
        raise ValueError("生成筆數與設定不符")
    if report["tables"]["registration"] <= 10000:
        raise ValueError("報名紀錄未達課程單表筆數門檻")
    report.update(profile=profile, seed=seed, baseline_date=day.isoformat(), python=platform.python_version(),
                  sqlite=sqlite3.sqlite_version, platform=platform.platform(),
                  generation_seconds=round(generated - start, 3), validation_seconds=round(perf_counter() - generated, 3))
    (directory / "p6-manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                               encoding="utf-8")
    marker.unlink()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=SIZES, required=True)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--date", type=date.fromisoformat, default=DEFAULT_DATE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = generate(args.output, args.size, args.seed, args.date)
    except (OSError, ValueError, sqlite3.DatabaseError) as exc:
        parser.exit(1, f"資料生成失敗：{exc}。請檢查目的地；含 .p6-incomplete 的資料集未完成。\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
