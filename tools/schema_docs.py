"""Generate schema reference from the real DDL without opening user databases."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # 專案根目錄，供 import db、api 等模組
import hashlib
import sqlite3
from pathlib import Path
from migrations import canonical_schema

ROOT = Path(__file__).resolve().parent.parent


def foreign_keys(con, table):
    groups = {}
    for row in con.execute(f'PRAGMA foreign_key_list("{table}")'):
        groups.setdefault(row[0], []).append(row)
    return [sorted(rows, key=lambda r: r[1]) for rows in groups.values()]


def referenced_columns(con, group):
    # REFERENCES parent without a column list implicitly targets the parent's PK.
    parent_pk = sorted((r[5], r[1]) for r in con.execute(f'PRAGMA table_info("{group[0][2]}")') if r[5])
    return [r[4] if r[4] is not None else parent_pk[i][1] for i, r in enumerate(group)]


def unique_keys(con, table, columns):
    keys = [{c[1] for c in columns if c[5]}]
    for idx in con.execute(f'PRAGMA index_list("{table}")'):
        if idx[2] and not idx[4]:
            names = {r[2] for r in con.execute('PRAGMA index_info("'+idx[1]+'")')}
            if None not in names:
                keys.append(names)
    return [key for key in keys if key]


def render():
    ddl = canonical_schema()
    con = sqlite3.connect(':memory:')
    try:
        con.executescript(ddl)
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        out = ['# 實際 Schema 與資料字典', '',
               '由 `python3 tools/schema_docs.py` 從 sql/ 下的 schema.sql／integrity.sql／integrity_v5.sql／integrity_v7.sql 在記憶體重建後產生，不讀寫使用中的資料庫。',
               '', 'DDL SHA-256: `' + hashlib.sha256(ddl.encode()).hexdigest() + '`', '',
               '## 關聯圖', '', '此圖表示實體資料表、欄位及 FK 基數；選用關聯以零或一表示父端。', '', '```mermaid', 'erDiagram']
        for table in tables:
            cols = con.execute(f'PRAGMA table_info("{table}")').fetchall()
            fks = con.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
            fkcols = {f[3] for f in fks}
            out.append(f'    {table} {{')
            for _, name, kind, required, default, pk in cols:
                keys = ','.join(k for k, has in [('PK',pk),('FK',name in fkcols)] if has)
                out.append(f'        {kind.lower()} {name}' + (' '+keys if keys else ''))
            out.append('    }')
            for group in foreign_keys(con, table):
                names = {f[3] for f in group}
                required = all(c[3] or c[5] for c in cols if c[1] in names)
                child = 'o|' if any(key <= names for key in unique_keys(con, table, cols)) else 'o{'
                out.append(f'    {group[0][2]} '+('||' if required else '|o')+f'--{child} {table} : "'+','.join(f[3] for f in group)+'"')
        out += ['```', '', '## 欄位與約束', '',
                'NOT NULL 包含主鍵的必填語意。跨欄位 CHECK、狀態 domain 與 trigger 的完整定義列於末節；不要僅憑欄位型別判斷有效性。']
        for table in tables:
            out += ['', '### '+table, '', '| 欄位 | 型別 | 必填 | PK 順位 | 預設 |', '|---|---|---|---|---|']
            for _, name, kind, required, default, pk in con.execute(f'PRAGMA table_info("{table}")'):
                out.append(f'| {name} | {kind} | {"是" if required or pk else "否"} | {pk or "—"} | {default if default is not None else "—"} |')
            out += ['', '| FK 欄位 | 參照表 | DELETE | UPDATE |', '|---|---|---|---|']
            for group in foreign_keys(con, table):
                fk = group[0]
                out.append(f'| {", ".join(f[3] for f in group)} | {fk[2]}({", ".join(referenced_columns(con, group))}) | {fk[6]} | {fk[5]} |')
            indexes = con.execute(f'PRAGMA index_list("{table}")').fetchall()
            out += ['', '索引（包含主鍵／唯一鍵自動索引）：']
            for idx in indexes:
                columns = ', '.join(str(r[2]) for r in con.execute('PRAGMA index_info("'+idx[1]+'")'))
                sql = con.execute('SELECT sql FROM sqlite_master WHERE type=\'index\' AND name=?', (idx[1],)).fetchone()[0]
                out.append(f'- `{idx[1]}`：({columns})，unique={bool(idx[2])}，partial={bool(idx[4])}' + (f'；`{sql}`' if sql else ''))
        out += ['', '## 完整 DDL（含 CHECK 與 Trigger）', '', '```sql', ddl.rstrip(), '```', '']
        return '\n'.join(out)
    finally:
        con.close()


if __name__ == '__main__':
    target = ROOT / 'docs' / 'schema-reference.md'
    target.write_text(render(), encoding='utf-8')
    print(target)
