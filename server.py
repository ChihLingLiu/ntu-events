"""Run the NTU Events HTTP server and both local databases."""
import argparse
import getpass
import os
import json
import mimetypes
import re
import secrets
import sqlite3
import sys
import threading
import traceback
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer as BaseThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import analytics
import api
import db
import ntu_event_sync

STATIC = Path(__file__).resolve().parent / "static"


class ThreadingHTTPServer(BaseThreadingHTTPServer):
    # Accommodate short simultaneous registration bursts before accept runs.
    request_queue_size = 64


class Handler(BaseHTTPRequestHandler):
    server_version = "NTUEvents/1"

    def _send(self, status, payload, mime, headers=(), head=False):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Cache-Control", "no-store" if mime.startswith("application/json") else "no-cache")
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        if not head:
            self.wfile.write(payload)

    def _json(self, status, body, headers=(), head=False):
        self._send(status, json.dumps(body, ensure_ascii=False, allow_nan=False).encode(),
                   "application/json; charset=utf-8", headers, head)

    def _body(self):
        origin = self.headers.get("Origin")
        if origin and (urlsplit(origin).scheme not in ("http", "https") or
                       urlsplit(origin).netloc != self.headers.get("Host")):
            raise api.ApiError(403, "請從本站發送請求")
        if self.headers.get("Transfer-Encoding"):
            raise api.ApiError(400, "不支援此傳輸編碼")
        if self.headers.get_content_type() != "application/json":
            raise api.ApiError(415, "請使用 application/json")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= 128_000:
                raise api.ApiError(413, "請求資料過大")
            body = json.loads(self.rfile.read(size)) if size else {}
            if not isinstance(body, dict):
                raise ValueError
            return body
        except (UnicodeError, ValueError, RecursionError):
            raise api.ApiError(400, "請求必須是有效的 JSON 物件") from None

    def _api(self, url):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            cookies.clear()
        token = cookies["ntu_session"].value if "ntu_session" in cookies else None
        visitor = cookies["ntu_guest"].value if "ntu_guest" in cookies else ""
        new_guest = not re.fullmatch(r"[A-Za-z0-9_-]{32}", visitor)
        if new_guest:
            visitor = secrets.token_urlsafe(24)
        query = {k: v[-1] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        method = self.command
        body = {} if method in ("GET", "HEAD") else self._body()
        status, result, headers = api.dispatch(method, url.path, query, body, token, visitor="guest:" + visitor)
        pairs = list(headers.items())
        if new_guest:
            pairs.append(("Set-Cookie", f"ntu_guest={visitor}; Max-Age=2592000; Path=/; HttpOnly; SameSite=Lax"))
        self._json(status, result, pairs, head=method == "HEAD")

    def _run(self):
        try:
            url = urlsplit(self.path)
            if url.path.startswith("/api/"):
                self._api(url)
                return
            if self.command not in ("GET", "HEAD"):
                raise api.ApiError(405, "不支援此操作")
            path = (STATIC / (unquote(url.path).lstrip("/") or "index.html")).resolve()
            if not path.is_relative_to(STATIC) or not path.is_file():
                raise api.ApiError(404, "找不到頁面")
            mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
            if mime.startswith("text/"):
                mime += "; charset=utf-8"
            self._send(200, path.read_bytes(), mime, head=self.command == "HEAD")
        except api.ApiError as exc:
            self._json(exc.status, {"error": str(exc)}, head=self.command == "HEAD")
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc):
                self._json(503, {"error": "資料庫忙碌中，請稍後再試"})
            else:
                traceback.print_exc()
                self._json(500, {"error": "資料庫操作失敗"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            self._json(500, {"error": "伺服器暫時無法處理請求"})

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _run


def initialize(init_demo_behavior=False):
    seeded = db.init_db()
    conn = db.connect()
    try:
        # Rename only the original demonstration records explicitly identified by
        # the project owner; preserve IDs, memberships, statuses and event history.
        with conn:
            for oid,old_name,new_name in [(1,"校園策展小組","台大管院學生會"),(2,"日常觀察社","台大桌球隊"),(3,"永續生活讀書會","吉他社")]:
                conn.execute("UPDATE organization SET organization_name=?,description=? WHERE organization_id=? AND organization_name=?",
                             (new_name,"課程示範組織，非官方授權帳號。",oid,old_name))
        db.ensure_other_category(conn)
        ids = [r[0] for r in conn.execute("SELECT event_id FROM event WHERE status='Published' ORDER BY event_id LIMIT 100")]
        users = [r[0] for r in conn.execute("SELECT user_id FROM user_account WHERE account_status='Active' ORDER BY user_id")]
    finally:
        conn.close()
    try:
        analytics.init_analytics(ids, allow_create=seeded or init_demo_behavior, user_ids=users)
    except (OSError, ValueError, RuntimeError) as exc:
        # Losing analytics must not erase history or disable core SQL operations.
        print(f"行為統計不可用：{exc}；既有資料保留，SQL 功能繼續服務。", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="NTU Events 校園活動平台")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--init-demo-behavior", action="store_true",
                        help="明確建立缺少的示範行為資料；不會還原遺失歷史，也不覆寫非空資料庫")
    parser.add_argument("--gmail", action="store_true", help="啟動時輸入寄件 Gmail 與應用程式密碼")
    args = parser.parse_args()
    if args.gmail:
        os.environ["NTU_GMAIL_ADDRESS"] = input("寄件 Gmail：").strip()
        os.environ["NTU_GMAIL_APP_PASSWORD"] = getpass.getpass("Gmail 應用程式密碼（輸入時隱藏）：").strip()
        if not all(os.environ[k] for k in ("NTU_GMAIL_ADDRESS", "NTU_GMAIL_APP_PASSWORD")):
            parser.error("請提供寄件 Gmail 與應用程式密碼")
    initialize(init_demo_behavior=args.init_demo_behavior)
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        stop_sync = threading.Event()
        worker = threading.Thread(target=ntu_event_sync.watch, args=(stop_sync,), daemon=True)
        worker.start()
        print(f"NTU Events  http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("伺服器已停止", file=sys.stderr)
        finally:
            stop_sync.set()


if __name__ == "__main__":
    main()
