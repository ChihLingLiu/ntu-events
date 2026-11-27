"""Create a portable two-database archive or restore it to a new directory."""
import argparse
import json
import os
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

import analytics
import db


def backup(output):
    data = Path(os.environ.get("NTU_DATA_DIR", Path(__file__).parent / "data"))
    if not (data / "events.sqlite3").is_file():
        raise ValueError("請先啟動系統建立資料庫")
    with tempfile.TemporaryDirectory() as work:
        snapshot = Path(work) / "events.sqlite3"
        with closing(db.connect()) as source, closing(sqlite3.connect(snapshot)) as dest:
            source.backup(dest)
        logs = json.dumps(analytics.export_log(), ensure_ascii=False).encode()
        with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(snapshot, "events.sqlite3")
            bundle.writestr("behavior.json", logs)
    print(f"已備份至 {output}")


def restore(archive, target):
    if target.exists():
        raise ValueError("請指定一個尚未存在的還原資料夾")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle, tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp) / "data"
        stage.mkdir()
        path = stage / "events.sqlite3"
        path.write_bytes(bundle.read("events.sqlite3"))
        with closing(sqlite3.connect(path)) as con:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or con.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("關聯式資料庫完整性檢查失敗")
            con.execute("SELECT event_id FROM event LIMIT 1")
        records = json.loads(bundle.read("behavior.json"))
        original_data_dir = os.environ.get("NTU_DATA_DIR")
        try:
            os.environ["NTU_DATA_DIR"] = str(stage)
            analytics.import_log(records)
        finally:
            if original_data_dir is None:
                os.environ.pop("NTU_DATA_DIR", None)
            else:
                os.environ["NTU_DATA_DIR"] = original_data_dir
        stage.rename(target)
    print(f"已還原至 {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("save").add_argument("archive", type=Path)
    loader = sub.add_parser("restore")
    loader.add_argument("archive", type=Path)
    loader.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "save":
            backup(args.archive)
        else:
            restore(args.archive, args.new_directory)
    except (FileExistsError, ValueError, zipfile.BadZipFile, sqlite3.DatabaseError) as exc:
        parser.exit(1, f"{exc}\n")
