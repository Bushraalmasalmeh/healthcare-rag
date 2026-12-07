"""Staff accounts for the web interface: sign-in, invite codes and password resets.

Everything is local and uses only the standard library:
- SQLite file (data/accounts.db by default),
- passwords hashed with scrypt, never stored or logged in plain text,
- sessions as random tokens in an HttpOnly, SameSite=Lax cookie (only a hash is stored),
- no public sign-up: a person needs an invite code made by an admin,
- no e-mail: a password reset is a request the admin approves; the admin passes on a one-time code.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

COOKIE = "marjaa_session"
SESSION_HOURS = 12
REMEMBER_DAYS = 30
INVITE_DAYS = 7
RESET_HOURS = 24
MIN_PASSWORD = 12
MAX_FAILED = 5            # failed sign-ins per e-mail ...
FAILED_WINDOW_S = 300     # ... within this many seconds
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # no look-alikes (0/O, 1/I/L)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL,
  salt BLOB NOT NULL, pw BLOB NOT NULL, language TEXT NOT NULL DEFAULT 'en', active INTEGER NOT NULL DEFAULT 1,
  created REAL NOT NULL, last_seen REAL);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS invites (
  code TEXT PRIMARY KEY, role TEXT NOT NULL, created_by INTEGER, created REAL NOT NULL, expires REAL NOT NULL,
  used_by INTEGER);
CREATE TABLE IF NOT EXISTS resets (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, created REAL NOT NULL, status TEXT NOT NULL DEFAULT 'waiting',
  code TEXT, expires REAL);
"""


def _hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _code(prefix: str = "DL") -> str:
    part = lambda: "".join(secrets.choice(ALPHABET) for _ in range(4))   # noqa: E731
    return f"{prefix}-{part()}-{part()}"


def password_problem(password: str) -> str | None:
    if len(password) < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters."
    if not re.search(r"\d", password):
        return "Add at least one number."
    return None


class Accounts:
    """The account store. One instance per app; safe to call from several threads."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)
        self._db.commit()
        self._failed: dict[str, list[float]] = {}

    # ---- helpers ---------------------------------------------------------------------------
    def _run(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _one(self, sql: str, args: tuple = ()):
        with self._lock:
            return self._db.execute(sql, args).fetchone()

    def _all(self, sql: str, args: tuple = ()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    @staticmethod
    def public(row) -> dict:
        return {"id": row["id"], "email": row["email"], "name": row["name"], "role": row["role"],
                "language": row["language"], "active": bool(row["active"]), "created": row["created"],
                "last_seen": row["last_seen"]}

    # ---- users -----------------------------------------------------------------------------
    def count_users(self) -> int:
        return self._one("SELECT COUNT(*) AS n FROM users")["n"]

    def users(self) -> list[dict]:
        return [self.public(r) for r in self._all("SELECT * FROM users ORDER BY created")]

    def _create_user(self, email: str, name: str, password: str, role: str, language: str) -> int:
        salt = secrets.token_bytes(16)
        cur = self._run("INSERT INTO users (email, name, role, salt, pw, language, created) VALUES (?,?,?,?,?,?,?)",
                        (email, name, role, salt, _hash_password(password, salt), language, time.time()))
        return cur.lastrowid

    def set_password(self, user_id: int, password: str) -> None:
        salt = secrets.token_bytes(16)
        self._run("UPDATE users SET salt=?, pw=? WHERE id=?", (salt, _hash_password(password, salt), user_id))
        self._run("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def update_user(self, user_id: int, **fields) -> None:
        for key, value in fields.items():
            if key in ("name", "role", "language", "active") and value is not None:
                self._run(f"UPDATE users SET {key}=? WHERE id=?", (int(value) if key == "active" else value, user_id))
        if fields.get("active") is False:
            self._run("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def admins_left(self, without: int) -> int:
        return self._one("SELECT COUNT(*) AS n FROM users WHERE role='admin' AND active=1 AND id<>?", (without,))["n"]

    # ---- sign-in ---------------------------------------------------------------------------
    def too_many_attempts(self, email: str) -> bool:
        now = time.time()
        recent = [t for t in self._failed.get(email, []) if now - t < FAILED_WINDOW_S]
        self._failed[email] = recent
        return len(recent) >= MAX_FAILED

    def check_password(self, email: str, password: str):
        row = self._one("SELECT * FROM users WHERE email=?", (email,))
        # hash even when the e-mail is unknown, so the reply takes the same time either way
        salt = row["salt"] if row else b"0" * 16
        good = hmac.compare_digest(_hash_password(password, salt), row["pw"] if row else b"")
        if not (row and good and row["active"]):
            self._failed.setdefault(email, []).append(time.time())
            return None
        self._failed.pop(email, None)
        return row

    def start_session(self, user_id: int, remember: bool) -> tuple[str, int]:
        token = secrets.token_urlsafe(32)
        seconds = REMEMBER_DAYS * 86400 if remember else SESSION_HOURS * 3600
        self._run("DELETE FROM sessions WHERE expires < ?", (time.time(),))
        self._run("INSERT INTO sessions (token, user_id, expires) VALUES (?,?,?)",
                  (_digest(token), user_id, time.time() + seconds))
        self._run("UPDATE users SET last_seen=? WHERE id=?", (time.time(), user_id))
        return token, seconds

    def end_session(self, token: str | None, everywhere_for: int | None = None) -> None:
        if everywhere_for is not None:
            self._run("DELETE FROM sessions WHERE user_id=? AND token<>?", (everywhere_for, _digest(token or "")))
        elif token:
            self._run("DELETE FROM sessions WHERE token=?", (_digest(token),))

    def user_for(self, token: str | None):
        if not token:
            return None
        return self._one("SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
                         "WHERE s.token=? AND s.expires>? AND u.active=1", (_digest(token), time.time()))

    # ---- invites ---------------------------------------------------------------------------
    def create_invite(self, role: str, created_by: int | None) -> dict:
        code = _code()
        now = time.time()
        self._run("INSERT INTO invites (code, role, created_by, created, expires) VALUES (?,?,?,?,?)",
                  (code, role, created_by, now, now + INVITE_DAYS * 86400))
        return {"code": code, "role": role, "expires": now + INVITE_DAYS * 86400}

    def invite_state(self, code: str) -> tuple[str, str | None]:
        row = self._one("SELECT * FROM invites WHERE code=?", (code.strip().upper(),))
        if not row:
            return "unknown", None
        if row["used_by"] is not None:
            return "used", None
        if row["expires"] < time.time():
            return "expired", None
        return "valid", row["role"]

    def invites(self) -> list[dict]:
        now = time.time()
        return [{"code": r["code"], "role": r["role"], "created": r["created"], "expires": r["expires"],
                 "state": "used" if r["used_by"] is not None else "expired" if r["expires"] < now else "valid"}
                for r in self._all("SELECT * FROM invites ORDER BY created DESC")]

    def delete_invite(self, code: str) -> None:
        self._run("DELETE FROM invites WHERE code=? AND used_by IS NULL", (code,))

    def join(self, code: str, email: str, name: str, password: str, language: str) -> int:
        code = code.strip().upper()
        state, role = self.invite_state(code)
        if state != "valid":
            raise ValueError({"unknown": "This invite code is not recognised.", "used": "This invite code was already used.",
                              "expired": "This invite code has expired. Ask your admin for a new one."}[state])
        if self._one("SELECT 1 FROM users WHERE email=?", (email,)):
            raise ValueError("An account with this e-mail already exists. Sign in instead.")
        user_id = self._create_user(email, name, password, role, language)
        self._run("UPDATE invites SET used_by=? WHERE code=?", (user_id, code))
        return user_id

    def first_admin_invite(self) -> str | None:
        """When nobody has an account yet: a valid admin invite code (made once, reused until used)."""
        if self.count_users():
            return None
        for inv in self.invites():
            if inv["state"] == "valid" and inv["role"] == "admin":
                return inv["code"]
        return self.create_invite("admin", None)["code"]

    # ---- password resets ---------------------------------------------------------------------
    def request_reset(self, email: str) -> None:
        row = self._one("SELECT id FROM users WHERE email=? AND active=1", (email,))
        if row and not self._one("SELECT 1 FROM resets WHERE user_id=? AND status='waiting'", (row["id"],)):
            self._run("INSERT INTO resets (user_id, created) VALUES (?,?)", (row["id"], time.time()))

    def resets(self) -> list[dict]:
        return [{"id": r["id"], "email": r["email"], "name": r["name"], "created": r["created"], "status": r["status"]}
                for r in self._all("SELECT r.*, u.email, u.name FROM resets r JOIN users u ON u.id=r.user_id "
                                   "WHERE r.status IN ('waiting','approved') ORDER BY r.created DESC")]

    def approve_reset(self, reset_id: int) -> str | None:
        if not self._one("SELECT 1 FROM resets WHERE id=? AND status IN ('waiting','approved')", (reset_id,)):
            return None
        code = _code("RS")
        self._run("UPDATE resets SET status='approved', code=?, expires=? WHERE id=?",
                  (_digest(code), time.time() + RESET_HOURS * 3600, reset_id))
        return code

    def dismiss_reset(self, reset_id: int) -> None:
        self._run("UPDATE resets SET status='dismissed' WHERE id=?", (reset_id,))

    def finish_reset(self, email: str, code: str, password: str) -> bool:
        row = self._one("SELECT r.id, r.user_id FROM resets r JOIN users u ON u.id=r.user_id WHERE u.email=? "
                        "AND r.status='approved' AND r.code=? AND r.expires>?",
                        (email, _digest(code.strip().upper()), time.time()))
        if not row:
            self._failed.setdefault(email, []).append(time.time())
            return False
        self.set_password(row["user_id"], password)
        self._run("UPDATE resets SET status='done', code=NULL WHERE id=?", (row["id"],))
        return True


# ---- request models ----------------------------------------------------------------------------
class LoginBody(BaseModel):
    email: str = Field(..., max_length=200)
    password: str = Field(..., max_length=500)
    remember: bool = False


class JoinBody(BaseModel):
    code: str = Field(..., max_length=40)
    email: str = Field(..., max_length=200)
    name: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., max_length=500)
    language: Literal["en", "ar"] = "en"


class EmailBody(BaseModel):
    email: str = Field(..., max_length=200)


class ResetBody(BaseModel):
    email: str = Field(..., max_length=200)
    code: str = Field(..., max_length=40)
    password: str = Field(..., max_length=500)


class ProfileBody(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    language: Literal["en", "ar"] | None = None


class PasswordBody(BaseModel):
    current: str = Field(..., max_length=500)
    new: str = Field(..., max_length=500)


class InviteBody(BaseModel):
    role: Literal["staff", "admin"] = "staff"


class UserPatch(BaseModel):
    role: Literal["staff", "admin"] | None = None
    active: bool | None = None


def _email(value: str) -> str:
    value = value.strip().lower()
    if not EMAIL_RE.match(value):
        raise HTTPException(status_code=422, detail="Enter a valid e-mail address.")
    return value


def build_router(accounts: Accounts) -> tuple[APIRouter, callable, callable]:
    """Returns (router, current_user dependency, admin dependency)."""
    router = APIRouter()

    def current_user(request: Request):
        user = accounts.user_for(request.cookies.get(COOKIE))
        if not user:
            raise HTTPException(status_code=401, detail="Sign in first.")
        return user

    def admin(user=Depends(current_user)):
        if user["role"] != "admin":
            raise HTTPException(status_code=403, detail="Only admins can do this.")
        return user

    def set_cookie(response: Response, request: Request, token: str, seconds: int, remember: bool) -> None:
        response.set_cookie(COOKIE, token, max_age=seconds if remember else None, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https", path="/")

    # ---- anyone ----------------------------------------------------------------------------
    @router.get("/auth/me", tags=["accounts"])
    def me(user=Depends(current_user)) -> dict:
        return accounts.public(user)

    @router.post("/auth/login", tags=["accounts"])
    def login(body: LoginBody, request: Request, response: Response) -> dict:
        email = _email(body.email)
        if accounts.too_many_attempts(email):
            raise HTTPException(status_code=429, detail="Too many tries. Wait five minutes and try again.")
        user = accounts.check_password(email, body.password)
        if not user:
            raise HTTPException(status_code=401, detail="The e-mail or password is not right.")
        token, seconds = accounts.start_session(user["id"], body.remember)
        set_cookie(response, request, token, seconds, body.remember)
        return accounts.public(user)

    @router.post("/auth/logout", tags=["accounts"])
    def logout(request: Request, response: Response) -> dict:
        accounts.end_session(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @router.get("/auth/invite/{code}", tags=["accounts"])
    def check_invite(code: str) -> dict:
        state, role = accounts.invite_state(code)
        return {"state": state, "role": role}

    @router.post("/auth/join", tags=["accounts"])
    def join(body: JoinBody, request: Request, response: Response) -> dict:
        email = _email(body.email)
        problem = password_problem(body.password)
        if problem:
            raise HTTPException(status_code=422, detail=problem)
        try:
            user_id = accounts.join(body.code, email, body.name.strip(), body.password, body.language)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        token, seconds = accounts.start_session(user_id, False)
        set_cookie(response, request, token, seconds, False)
        return accounts.public(accounts.user_for(token))

    @router.post("/auth/reset-request", tags=["accounts"])
    def reset_request(body: EmailBody) -> dict:
        accounts.request_reset(_email(body.email))   # same reply whether or not the e-mail exists
        return {"ok": True}

    @router.post("/auth/reset", tags=["accounts"])
    def reset(body: ResetBody) -> dict:
        email = _email(body.email)
        if accounts.too_many_attempts(email):
            raise HTTPException(status_code=429, detail="Too many tries. Wait five minutes and try again.")
        problem = password_problem(body.password)
        if problem:
            raise HTTPException(status_code=422, detail=problem)
        if not accounts.finish_reset(email, body.code, body.password):
            raise HTTPException(status_code=400, detail="The code is not right, or it has expired.")
        return {"ok": True}

    # ---- signed-in person --------------------------------------------------------------------
    @router.patch("/auth/me", tags=["accounts"])
    def update_me(body: ProfileBody, user=Depends(current_user)) -> dict:
        accounts.update_user(user["id"], name=body.name.strip() if body.name else None, language=body.language)
        return accounts.public(accounts._one("SELECT * FROM users WHERE id=?", (user["id"],)))

    @router.post("/auth/password", tags=["accounts"])
    def change_password(body: PasswordBody, request: Request, response: Response, user=Depends(current_user)) -> dict:
        if not accounts.check_password(user["email"], body.current):
            raise HTTPException(status_code=400, detail="The current password is not right.")
        problem = password_problem(body.new)
        if problem:
            raise HTTPException(status_code=422, detail=problem)
        accounts.set_password(user["id"], body.new)          # signs out every device ...
        token, seconds = accounts.start_session(user["id"], False)   # ... then signs this one back in
        set_cookie(response, request, token, seconds, False)
        return {"ok": True}

    @router.post("/auth/logout-others", tags=["accounts"])
    def logout_others(request: Request, user=Depends(current_user)) -> dict:
        accounts.end_session(request.cookies.get(COOKIE), everywhere_for=user["id"])
        return {"ok": True}

    # ---- admins ------------------------------------------------------------------------------
    @router.get("/admin/users", tags=["admin"])
    def list_users(_=Depends(admin)) -> list[dict]:
        return accounts.users()

    @router.patch("/admin/users/{user_id}", tags=["admin"])
    def patch_user(user_id: int, body: UserPatch, me_=Depends(admin)) -> dict:
        losing_admin = body.active is False or body.role == "staff"
        if losing_admin and accounts.admins_left(without=user_id) == 0:
            raise HTTPException(status_code=400, detail="There must be at least one active admin.")
        accounts.update_user(user_id, role=body.role, active=body.active)
        return {"ok": True}

    @router.get("/admin/invites", tags=["admin"])
    def list_invites(_=Depends(admin)) -> list[dict]:
        return accounts.invites()

    @router.post("/admin/invites", tags=["admin"])
    def new_invite(body: InviteBody, user=Depends(admin)) -> dict:
        return accounts.create_invite(body.role, user["id"])

    @router.delete("/admin/invites/{code}", tags=["admin"])
    def remove_invite(code: str, _=Depends(admin)) -> dict:
        accounts.delete_invite(code)
        return {"ok": True}

    @router.get("/admin/resets", tags=["admin"])
    def list_resets(_=Depends(admin)) -> list[dict]:
        return accounts.resets()

    @router.post("/admin/resets/{reset_id}/approve", tags=["admin"])
    def approve(reset_id: int, _=Depends(admin)) -> dict:
        code = accounts.approve_reset(reset_id)
        if not code:
            raise HTTPException(status_code=404, detail="This request is no longer open.")
        return {"code": code, "hours": RESET_HOURS}

    @router.post("/admin/resets/{reset_id}/dismiss", tags=["admin"])
    def dismiss(reset_id: int, _=Depends(admin)) -> dict:
        accounts.dismiss_reset(reset_id)
        return {"ok": True}

    return router, current_user, admin
