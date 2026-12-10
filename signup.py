"""Short-lived signup challenges for the single-process HTTP server."""
import os
import secrets
import smtplib
import ssl
import threading
import time
from collections import deque
from dataclasses import dataclass
from email.message import EmailMessage

import db


class SignupError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@dataclass
class Challenge:
    email: str
    name: str
    password_hash: str
    code: str
    expires: float
    attempts: int = 5


CODE_LIFETIME = 600
RESEND_DELAY = 60
_lock = threading.Lock()
_challenges = {}
_recent_sends = deque()
_in_flight = {}


def send_code(email, code):
    sender = os.environ.get("NTU_GMAIL_ADDRESS", "").strip()
    password = os.environ.get("NTU_GMAIL_APP_PASSWORD", "").replace(" ", "")
    if not sender or not password:
        raise SignupError(503, "驗證信服務尚未啟用，請聯絡平台管理員。")
    msg = EmailMessage()
    msg["From"], msg["To"] = sender, email
    msg["Subject"] = "NTU Events 註冊驗證碼"
    msg.set_content(f"你的 NTU Events 註冊驗證碼為 {code}，十分鐘內有效。若非本人申請，可忽略此信。")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=12, context=ssl.create_default_context()) as smtp:
            smtp.login(sender, password)
            smtp.send_message(msg, from_addr=sender, to_addrs=[email])
    except (OSError, smtplib.SMTPException, UnicodeError) as exc:
        raise SignupError(503, "驗證信寄送失敗，請稍後再試。") from exc


def issue(conn, email=None, name=None, password=None, challenge_id=None):
    now = time.monotonic()
    with _lock:
        for key in [k for k, c in _challenges.items() if now >= c.expires + CODE_LIFETIME]:
            del _challenges[key]
        if challenge_id is not None:
            old = _challenges.get(challenge_id)
            if old is None:
                raise SignupError(400, "註冊已失效，請重新填寫註冊資料。")
            email, name = old.email, old.name
        else:
            old = None
            challenge_id = secrets.token_urlsafe(32)
        if conn.execute("SELECT 1 FROM user_account WHERE email=? COLLATE NOCASE", (email,)).fetchone():
            raise SignupError(409, "這個電子郵件已註冊")
        while _recent_sends and _recent_sends[0][0] <= now - RESEND_DELAY:
            _recent_sends.popleft()
        if len(_recent_sends) >= 30 or any(e == email for _, e in _recent_sends):
            raise SignupError(429, "寄送太頻繁，請稍候一分鐘再試。")
        _recent_sends.append((now, email))
        delivery = object()
        _in_flight[delivery] = email

    try:
        password_hash = old.password_hash if old else db.hash_password(password)
        code = f"{secrets.randbelow(1_000_000):06d}"
        send_code(email, code)
        with _lock:
            if delivery not in _in_flight or (old is not None and _challenges.get(challenge_id) is not old):
                raise SignupError(409, "註冊狀態已更新，請重新登入。")
            _challenges[challenge_id] = Challenge(email, name, password_hash, code,
                                                   time.monotonic() + CODE_LIFETIME)
    finally:
        with _lock:
            _in_flight.pop(delivery, None)
    return {"challenge_id": challenge_id, "email": email}


def confirm(conn, challenge_id, code, created_at):
    with _lock:
        pending = _challenges.get(challenge_id)
        if not pending or pending.expires <= time.monotonic() or pending.attempts <= 0:
            raise SignupError(400, "驗證碼已失效，請重新寄送驗證碼。")
        if not secrets.compare_digest(pending.code, code):
            pending.attempts -= 1
            raise SignupError(400, "驗證碼不正確。" if pending.attempts else "錯誤次數已達上限，請重新寄送。")
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM user_account WHERE email=? COLLATE NOCASE", (pending.email,)).fetchone():
            raise SignupError(409, "這個電子郵件已註冊")
        uid = conn.execute("""
            INSERT INTO user_account(user_name,email,password_hash,created_at,account_status)
            VALUES(?,?,?,?,'Active')""", (pending.name, pending.email, pending.password_hash, created_at)).lastrowid
        conn.execute("INSERT INTO user_role SELECT ?,role_id FROM role WHERE role_name='User'", (uid,))
        conn.commit()
        # A later registration with this address must start with a fresh code,
        # even when another browser requested one before this account was created.
        for key in [k for k, c in _challenges.items() if c.email == pending.email]:
            del _challenges[key]
        for delivery in [d for d, email in _in_flight.items() if email == pending.email]:
            del _in_flight[delivery]
        # Keep each send in the global quota while releasing the address cooldown.
        for i, (when, email) in enumerate(_recent_sends):
            if email == pending.email:
                _recent_sends[i] = (when, None)
        return uid
