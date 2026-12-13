"""Regenerate the machine-made parts of report-kit/ from the current code.

    python3 report-kit/report_kit.py            # 資料字典、ER 圖、索引觸發器、示範資料筆數、SQL 擷取
    python3 report-kit/report_kit.py --tests    # 另外重跑全套測試，寫入 09-測試結果.txt

It only writes inside report-kit/ and only opens temporary databases it creates
itself, so the project's data/ and fresh-demo/ folders are never touched.
"""
import argparse
import inspect
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing, redirect_stdout
from datetime import datetime
from pathlib import Path

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

STAMP = datetime.now().strftime("%Y-%m-%d %H:%M")
HEADER = f"> 由 `report-kit/report_kit.py` 於 {STAMP} 依目前程式自動產生，請勿手改；要更新就重跑腳本。\n\n"


def canonical():
    from migrations import canonical_schema
    con = sqlite3.connect(":memory:")
    con.executescript(canonical_schema())
    return con


def data_dictionary():
    import schema_docs
    return HEADER + schema_docs.render()


def er_diagram(con):
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    lines = ["erDiagram"]
    for t in tables:
        cols = con.execute(f'PRAGMA table_info("{t}")').fetchall()
        fk_cols = {r[3] for r in con.execute(f'PRAGMA foreign_key_list("{t}")')}
        lines.append(f"    {t} {{")
        for _, name, ctype, notnull, _, pk in cols:
            mark = " PK" if pk else (" FK" if name in fk_cols else "")
            lines.append(f"        {(ctype or 'TEXT').split('(')[0].replace(' ', '_')} {name}{mark}")
        lines.append("    }")
    seen = set()
    for t in tables:
        groups = {}
        for r in con.execute(f'PRAGMA foreign_key_list("{t}")'):
            groups.setdefault(r[0], []).append(r)
        for rows in groups.values():
            parent = rows[0][2]
            label = ",".join(r[3] for r in rows)
            key = (parent, t, label)
            if key in seen:
                continue
            seen.add(key)
            lines.append(f'    {parent} ||--o{{ {t} : "{label}"')
    mmd = "\n".join(lines) + "\n"
    md = (HEADER + "# Relational schema diagram（由實際 schema 產生）\n\n"
          f"共 {len(tables)} 張資料表、{len(seen)} 條外鍵關係，標出每張表的主鍵（PK）與外鍵（FK）。"
          "把下方程式碼貼到 https://mermaid.live 即可匯出圖片。\n\n"
          "老師要求 **ER diagram** 與 **Relational schema diagram** 兩張圖。這張是後者；"
          "ER diagram（概念層：實體、關係、基數，不列實作欄位）請沿用計畫書的版本，並用本圖核對"
          "實體與關係是否與目前 schema 一致（計畫書之後新增的表要補上）。\n\n```mermaid\n" + mmd + "```\n")
    return mmd, md


def indexes_and_triggers(con):
    out = [HEADER, "# 索引與觸發器清單（schema v7）\n"]
    idx = con.execute("""SELECT name,tbl_name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL
                         ORDER BY tbl_name,name""").fetchall()
    out.append(f"\n## 索引（{len(idx)} 個，另有主鍵與 UNIQUE 自動索引）\n\n| 資料表 | 索引 | 定義 |\n|---|---|---|\n")
    out += [f"| {t} | {n} | `{' '.join(s.split())}` |\n" for n, t, s in idx]
    trg = con.execute("SELECT name,tbl_name,sql FROM sqlite_master WHERE type='trigger' ORDER BY tbl_name,name").fetchall()
    out.append(f"\n## 觸發器（{len(trg)} 個）\n\n資料庫層的最後防線：即使 API 有漏洞，違反規則的寫入也會被拒絕。\n\n")
    for n, t, s in trg:
        out.append(f"### {n}（{t}）\n\n```sql\n{s.strip()}\n```\n\n")
    return "".join(out)


def demo_counts():
    """Fresh demo data plus demo_personas.py, in a throwaway directory."""
    with tempfile.TemporaryDirectory() as d:
        os.environ["NTU_DATA_DIR"] = d
        import server, db, demo_personas
        with redirect_stdout(io.StringIO()):
            server.initialize()
            before = table_counts(db)
            demo_personas.main()
            after = table_counts(db)
    return before, after


def table_counts(db):
    with closing(db.connect()) as con:
        names = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {n: con.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in names}


def counts_md(before, after):
    import json
    p6 = json.loads((ROOT / "docs" / "p6-results.json").read_text(encoding="utf-8"))
    xl_path = KIT / "04-資料" / "xlarge-summary.json"
    xl = json.loads(xl_path.read_text(encoding="utf-8")) if xl_path.exists() else None
    cols = ["初始展示資料", "＋demo_personas", "small", "medium", "large"] + (["xlarge"] if xl else [])
    out = [HEADER, "# 各資料表筆數\n\n",
           "- **初始展示資料**：第一次啟動 `server.py` 建立的資料（網站 demo 用）。\n",
           "- **＋demo_personas**：再執行 `demo_personas.py` 之後（多 16 場示範活動與示範帳號的申請、報名）。\n",
           "- **small／medium／large**：`generate_data.py` 產生的 P6 資料集，數字取自 `docs/p6-results.json`。\n",
           "- **xlarge**：效能實驗用，247 萬筆報名，數字取自 `04-資料/xlarge-summary.json`。\n",
           "- 行為紀錄（瀏覽、搜尋）存在 DBM（NoSQL），不在下表；DBM 筆數見各資料集說明。\n\n",
           "| 資料表 | " + " | ".join(cols) + " |\n|---|" + "---:|" * len(cols) + "\n"]
    for t in before:
        vals = [before[t], after[t]] + [p6[s]["tables"].get(t, "—") for s in ("small", "medium", "large")]
        if xl:
            vals.append(xl["tables"].get(t, "—"))
        out.append(f"| {t} | " + " | ".join(f"{v:,}" if isinstance(v, int) else str(v) for v in vals) + " |\n")
    total = [sum(before.values()), sum(after.values())] + [sum(p6[s]["tables"].values()) for s in ("small", "medium", "large")]
    if xl:
        total.append(sum(xl["tables"].values()))
    out.append("| **合計** | " + " | ".join(f"**{v:,}**" for v in total) + " |\n")
    views = ["\n## DBM 行為紀錄（瀏覽）\n\n| 資料集 | 瀏覽紀錄 |\n|---|---:|\n"]
    for s in ("small", "medium", "large"):
        views.append(f"| {s} | {p6[s]['views']['total']:,} |\n")
    if xl:
        views.append(f"| xlarge | {xl['views']['total']:,} |\n")
    return "".join(out + views)


def extracted_sql():
    import api
    pieces = [
        ("首頁推薦（即將額滿 → 近期熱門 → 最快開始）", api.Events.spotlight),
        ("主辦者移除報名者（改狀態，不刪除）", api.Events.remove_attendee),
        ("後台分頁共用函式", api.paged),
        ("後台：組織列表（含負責人、成員、活動數）", api.admin_organizations),
        ("後台：組織成員", api.admin_organization_members),
        ("後台：帳號列表", api.admin_accounts),
        ("後台：活動列表", api.admin_events),
        ("後台：審核收件匣（三種申請 UNION ALL）", api.admin_applications),
    ]
    out = [HEADER, "# 本次改版新增的 SQL（原文擷取）\n\n",
           "以下直接取自 `api.py` 目前的程式碼，函式名稱與行號可用來在報告中標註出處。\n\n"]
    for title, fn in pieces:
        src, line = inspect.getsourcelines(fn)
        out.append(f"## {title}\n\n`api.py` 第 {line} 行，`{fn.__qualname__}`\n\n```python\n{''.join(src)}```\n\n")
    return "".join(out)


def run_tests():
    started = datetime.now()
    proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-v"], cwd=ROOT,
                          capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    env = f"{sys.platform} | Python {sys.version.split()[0]} | SQLite {sqlite3.sqlite_version}"
    return f"執行時間 {started:%Y-%m-%d %H:%M}；{env}\n指令：python3 -m unittest discover -v\n\n" + proc.stderr + proc.stdout


def write(rel, text):
    path = KIT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("寫入", path.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tests", action="store_true", help="也重跑全套測試（約 2 分鐘）")
    args = parser.parse_args()
    con = canonical()
    write("03-系統設計/資料字典.md", data_dictionary())
    mmd, md = er_diagram(con)
    write("03-系統設計/關聯綱要圖.mmd", mmd)
    write("03-系統設計/關聯綱要圖.md", md)
    write("06-索引與效能/索引與觸發器清單.md", indexes_and_triggers(con))
    before, after = demo_counts()
    write("04-資料/各表筆數.md", counts_md(before, after))
    write("05-重要功能SQL/本次新增SQL.md", extracted_sql())
    if args.tests:
        write("09-測試結果.txt", run_tests())


if __name__ == "__main__":
    main()
