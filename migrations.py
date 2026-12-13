"""Atomic SQLite schema installation/upgrades; never rewrite historical values."""
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_VERSION = 7
ROOT = Path(__file__).resolve().parent
SQL_DIR = ROOT / 'sql'
V3_TABLES = {'event_host', 'organization_request', 'event_audience'}
V4_TABLES = {'organization_application', 'membership_application',
             'organization_closure_request', 'membership_history', 'event_cancellation'}
V4_COLUMNS = {'organization': {'organization_type', 'contact_email'},
              'organization_member': {'status'}}


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def execute_script(con, script):
    """Unlike executescript, do not implicitly commit the caller's transaction."""
    statement = ''
    for char in script:
        statement += char
        if char == ';' and sqlite3.complete_statement(statement):
            con.execute(statement)
            statement = ''
    if statement.strip() and not all(line.lstrip().startswith('--') for line in statement.splitlines() if line.strip()):
        raise ValueError('不完整的 schema statement')


def canonical_schema():
    script = '\n'.join((SQL_DIR / name).read_text(encoding='utf-8') for name in ('schema.sql', 'integrity.sql', 'integrity_v5.sql', 'integrity_v7.sql'))
    return script


def supported_version(con):
    version = con.execute('PRAGMA user_version').fetchone()[0]
    if version not in (0, 1, 2, 3, 4, 5, 6, SCHEMA_VERSION):
        raise ValueError(f'不支援資料庫版本 {version}；目前程式版本 {SCHEMA_VERSION}，未修改資料')
    return version


def expected_columns(con, version):
    """Columns required in each supported archive version (without upgrading it)."""
    result = {}
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        if version < 4 and table in V4_TABLES or version < 3 and table in V3_TABLES:
            continue
        columns = {r[1] for r in con.execute(f'PRAGMA table_info({quote(table)})')}
        if version < 4:
            columns -= V4_COLUMNS.get(table, set())
        result[table] = columns
    return result


def _baseline(con):
    at = datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None).isoformat(timespec='seconds')
    con.execute("""INSERT INTO membership_history(organization_id,user_id,to_role,to_status,change_type,changed_at)
        SELECT organization_id,user_id,member_role,status,'Baseline',? FROM organization_member""", (at,))


def migrate(con, seed=None):
    """Install an empty DB or upgrade versions 1–6 in one all-or-nothing transaction.

    No guessing about custom columns/unknown tables. A refusal preserves the
    original database for an explicit migration, rather than discarding data.
    """
    if con.in_transaction:
        raise ValueError('Migration 必須在獨立連線且無進行中交易時執行')
    supported_version(con)  # Refuse future versions before any mutation.
    original_fk = con.execute('PRAGMA foreign_keys').fetchone()[0]
    con.execute('PRAGMA foreign_keys=OFF')
    expected = sqlite3.connect(':memory:')
    try:
        script = canonical_schema()
        expected.executescript(script)
        con.execute('BEGIN IMMEDIATE')
        version = supported_version(con)  # Another startup may have upgraded while waiting.
        tables = dict(con.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        if version in (4, 5, 6, SCHEMA_VERSION):
            requirements = expected_columns(expected, version)
            for table, columns in requirements.items():
                actual = {r[1] for r in con.execute(f'PRAGMA table_info({quote(table)})')}
                if not columns <= actual:
                    raise ValueError(f'版本 {version} 缺少必要 schema：{table}')
                expected_info = {r[1]: tuple(r[2:]) for r in expected.execute(f'PRAGMA table_info({quote(table)})')}
                actual_info = {r[1]: tuple(r[2:]) for r in con.execute(f'PRAGMA table_info({quote(table)})')}
                if any(actual_info[name] != definition for name, definition in expected_info.items()):
                    raise ValueError(f'必要欄位型別／主鍵／預設不符：{table}')
                expected_fks = [tuple(r) for r in expected.execute(f'PRAGMA foreign_key_list({quote(table)})')]
                actual_fks = [tuple(r) for r in con.execute(f'PRAGMA foreign_key_list({quote(table)})')]
                if expected_fks != actual_fks:
                    raise ValueError(f'必要外鍵定義不符：{table}')
            # v4/v5/v6 -> v7 replaces a trigger without rewriting historical rows.
            if version < SCHEMA_VERSION:
                if con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or con.execute('PRAGMA foreign_key_check').fetchone():
                    raise ValueError('既有資料完整性或外鍵驗證失敗，已停止 migration')
                if version == 4:
                    execute_script(con, (SQL_DIR / 'integrity_v5.sql').read_text(encoding='utf-8'))
                execute_script(con, (SQL_DIR / 'integrity_v7.sql').read_text(encoding='utf-8'))
            required_objects = {(r[0], r[1]): r[2] for r in expected.execute(
                "SELECT type,name,sql FROM sqlite_master WHERE type IN ('index','trigger') AND sql IS NOT NULL")}
            actual_objects = {(r[0], r[1]): r[2] for r in con.execute(
                "SELECT type,name,sql FROM sqlite_master WHERE type IN ('index','trigger') AND sql IS NOT NULL")}
            for key, ddl in required_objects.items():
                if actual_objects.get(key) != ddl:
                    raise ValueError(f'必要 schema object 缺漏或定義不符：{key[1]}')
            if version < SCHEMA_VERSION:
                con.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
            con.commit()
            return False
        if version == 0:
            if tables:
                raise ValueError('非空資料庫缺少版本標記，拒絕自動 seed 或覆寫')
            if seed is None:
                raise ValueError('全新資料庫需要明確初始化流程')
            execute_script(con, script)
            seed(con)
        else:
            if con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or con.execute('PRAGMA foreign_key_check').fetchone():
                raise ValueError('既有資料完整性或外鍵驗證失敗，已停止 migration')
            requirements = expected_columns(expected, version)
            if set(tables) != set(requirements):
                raise ValueError('非預期資料表或版本不符，請人工審查 migration；未修改資料')
            for table, columns in requirements.items():
                actual = {r[1] for r in con.execute(f'PRAGMA table_info({quote(table)})')}
                if actual != columns:
                    raise ValueError(f'非預期欄位：{table}；拒絕丟棄或猜測資料')
            if con.execute('SELECT 1 FROM organization GROUP BY lower(trim(organization_name)) HAVING count(*)>1').fetchone():
                raise ValueError('組織名稱正規化後重複，請先確認；未自動合併或修改資料')
            known_objects = {r[0] for r in expected.execute("SELECT name FROM sqlite_master WHERE type IN ('index','trigger')")}
            custom = [(name, sql) for name, sql in con.execute(
                "SELECT name,sql FROM sqlite_master WHERE type IN ('index','trigger') AND sql IS NOT NULL") if name not in known_objects]
            # Views/extra application triggers may reference rebuilt tables.
            views = list(con.execute("SELECT name,sql FROM sqlite_master WHERE type='view'"))
            for name, _ in views:
                con.execute(f'DROP VIEW {quote(name)}')
            for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
                con.execute(f'DROP TRIGGER {quote(name)}')
            for table in tables:
                ddl = expected.execute('SELECT sql FROM sqlite_master WHERE type=\'table\' AND name=?', (table,)).fetchone()[0]
                temporary = '_migration_' + table
                ddl = re.sub(r'^CREATE TABLE\s+(?:IF NOT EXISTS\s+)?["`\[]?' + re.escape(table) + r'["`\]]?',
                             'CREATE TABLE ' + quote(temporary), ddl, count=1, flags=re.I)
                con.execute(ddl)
                columns = ','.join(quote(r[1]) for r in con.execute(f'PRAGMA table_info({quote(table)})'))
                con.execute(f'INSERT INTO {quote(temporary)} ({columns}) SELECT {columns} FROM {quote(table)}')
            for table in tables:
                con.execute(f'DROP TABLE {quote(table)}')
            for table in tables:
                con.execute(f'ALTER TABLE {quote("_migration_" + table)} RENAME TO {quote(table)}')
            execute_script(con, script)
            for _, sql in custom + views:
                con.execute(sql)
        _baseline(con)  # Snapshot only; never invent past joins/leaves or actors.
        if con.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('Migration 外鍵驗證失敗，已回復原狀')
        con.execute('ANALYZE')
        con.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
        con.commit()
        return version == 0
    except Exception:
        con.rollback()
        raise
    finally:
        expected.close()
        con.execute(f'PRAGMA foreign_keys={original_fk}')
