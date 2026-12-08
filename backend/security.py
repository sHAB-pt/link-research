"""Account, session and authorization policy for the single-process workspace."""
import argparse
from collections import OrderedDict
from contextlib import contextmanager
from getpass import getpass
from hashlib import sha256
from pathlib import Path
import os
from secrets import compare_digest, token_urlsafe
from threading import BoundedSemaphore
import time
from typing import Annotated, Literal
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

Role = Literal["researcher", "moderator", "administrator"]
Username = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,63}$")]
Password = Annotated[str, Field(min_length=12, max_length=128)]
COOKIE = "link_session"
SESSION_SECONDS = 12 * 3600
HASHER = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=1)
DUMMY_HASH = HASHER.hash(token_urlsafe(32))
HASH_SLOTS = BoundedSemaphore(2)


@contextmanager
def hashing_slot():
    if not HASH_SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Password verification is busy. Retry shortly.")
    try:
        yield
    finally:
        HASH_SLOTS.release()


def hash_password(password):
    with hashing_slot():
        return HASHER.hash(password)


class Login(BaseModel):
    username: Username
    password: Annotated[str, Field(min_length=1, max_length=128)]


class Account(BaseModel):
    username: Username
    password: Password
    role: Role


class AccountUpdate(BaseModel):
    active: bool
    role: Role
    password: Password | None = None


class Platform(BaseModel):
    public_enabled: bool


def audit(db, actor, action, target=None):
    db.execute("INSERT INTO audit_log (actor_id, action, target) VALUES (?, ?, ?)",
               (actor["id"] if actor else None, action, target))


def session(db, request):
    token = request.cookies.get(COOKIE, "")
    if len(token) != 43 or not token.isascii():
        return None
    return db.execute(
        "SELECT users.id, username, role, csrf FROM sessions JOIN users ON user_id = users.id "
        "WHERE token_hash = ? AND expires_at > ? AND active = 1",
        (sha256(token.encode()).hexdigest(), int(time.time())),
    ).fetchone()


def require(actor, *roles):
    if not actor:
        raise HTTPException(401, "Sign in to continue")
    if roles and actor["role"] not in roles:
        raise HTTPException(403, "Permission denied")
    return actor


def check_csrf(actor, request):
    supplied = request.headers.get("x-link-csrf", "")
    if not supplied.isascii() or not compare_digest(supplied, actor["csrf"]):
        raise HTTPException(403, "Invalid CSRF token")


def case_scope(actor, *, write=False, alias="cases"):
    if actor and actor["role"] == "administrator":
        return "1 = 1", ()
    public = f"{alias}.visibility = 'public' AND (SELECT public_enabled FROM platform WHERE id=1) = 1"
    if not actor:
        return ("0 = 1" if write else public), ()
    own = f"{alias}.owner_id = ?"
    return (f"{own} AND {alias}.visibility = 'private'" if write else f"({own} OR ({public}))"), (actor["id"],)


def evidence_scope(actor, *, review=False):
    if actor and actor["role"] == "administrator":
        return "1 = 1", ()
    public = ("evidence.publication = 'approved' AND cases.visibility = 'public' "
              "AND (SELECT public_enabled FROM platform WHERE id=1) = 1")
    if not actor:
        return public, ()
    pending = " OR evidence.publication = 'pending'" if review and actor["role"] == "moderator" else ""
    return f"(cases.owner_id = ? OR ({public}){pending})", (actor["id"],)


class RateLimits:
    """Bounded fixed windows. Requests from one proxy share its peer-IP limit."""
    def __init__(self):
        self.limits = {name: max(1, int(os.getenv(f"LINK_RATE_{name.upper()}", default)))
                       for name, default in {"read": "600", "write": "90", "login": "6", "upload": "6"}.items()}
        self.counts = OrderedDict()

    def allow(self, ip, kind):
        minute = int(time.monotonic() // 60)
        key = (ip, kind)
        previous, count = self.counts.get(key, (0, 0))
        count = count + 1 if previous == minute else 1
        self.counts[key] = (minute, count)
        self.counts.move_to_end(key)
        if len(self.counts) > 4096:
            self.counts.popitem(last=False)
        return count <= self.limits[kind]


def create_user(db, username, password, role):
    user_id = str(uuid4())
    db.execute("INSERT INTO users (id, username, password_hash, role) VALUES (?, ?, ?, ?)",
               (user_id, username.lower(), hash_password(password), role))
    return user_id


def auth_routes(root, database, secure_cookie):
    router = APIRouter(prefix="/api")

    @router.get("/session")
    def current(request: Request):
        actor = request.state.actor
        return dict(actor) if actor else {"role": "visitor"}

    @router.post("/session")
    def login(payload: Login, request: Request, response: Response):
        with database(root) as db:
            user = db.execute("SELECT * FROM users WHERE username = ?", (payload.username.lower(),)).fetchone()
            password_hash = user["password_hash"] if user and user["active"] else DUMMY_HASH
            try:
                with hashing_slot():
                    valid = HASHER.verify(password_hash, payload.password)
            except VerificationError:
                valid = False
            if not valid or not user or not user["active"]:
                audit(db, None, "login_failed")
            else:
                token, csrf = token_urlsafe(32), token_urlsafe(32)
                db.execute("BEGIN IMMEDIATE")
                active = db.execute("SELECT active, password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
                if not active["active"] or active["password_hash"] != password_hash:
                    raise HTTPException(401, "Invalid username or password")
                if HASHER.check_needs_rehash(password_hash):
                    db.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(payload.password), user["id"]))
                old = request.cookies.get(COOKIE, "")
                if old:
                    db.execute("DELETE FROM sessions WHERE token_hash=?", (sha256(old.encode()).hexdigest(),))
                now = int(time.time())
                db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
                db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)",
                           (sha256(token.encode()).hexdigest(), user["id"], csrf, now + SESSION_SECONDS))
                audit(db, user, "login")
                response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                                    samesite="strict", secure=secure_cookie)
                return {"id": user["id"], "username": user["username"], "role": user["role"], "csrf": csrf}
        raise HTTPException(401, "Invalid username or password")

    @router.delete("/session", status_code=204)
    def logout(request: Request, response: Response):
        actor = require(request.state.actor)
        with database(root) as db:
            db.execute("DELETE FROM sessions WHERE token_hash=?",
                       (sha256(request.cookies[COOKIE].encode()).hexdigest(),))
            audit(db, actor, "logout")
        response.delete_cookie(COOKIE, httponly=True, samesite="strict", secure=secure_cookie)

    @router.get("/admin/users")
    def users(request: Request):
        require(request.state.actor, "administrator")
        with database(root) as db:
            return [dict(row) for row in db.execute("SELECT id, username, role, active FROM users ORDER BY username")]

    @router.post("/admin/users", status_code=201)
    def add_user(payload: Account, request: Request):
        actor = require(request.state.actor, "administrator")
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM users WHERE username=?", (payload.username.lower(),)).fetchone():
                raise HTTPException(409, "Username already exists")
            user_id = create_user(db, payload.username, payload.password, payload.role)
            audit(db, actor, "user_created", user_id)
        return {"id": user_id}

    @router.put("/admin/users/{user_id}")
    def change_user(user_id: str, payload: AccountUpdate, request: Request):
        actor = require(request.state.actor, "administrator")
        if actor["id"] == user_id and (not payload.active or payload.role != "administrator"):
            raise HTTPException(409, "You cannot disable or demote your own administrator account")
        password_hash = hash_password(payload.password) if payload.password else None
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT id, role FROM users WHERE id=? AND active=1", (actor["id"],)).fetchone()
            require(current, "administrator")
            changed = db.execute("UPDATE users SET role=?, active=?, password_hash=coalesce(?,password_hash) WHERE id=?",
                                 (payload.role, payload.active, password_hash, user_id))
            if not changed.rowcount:
                raise HTTPException(404, "Account not found")
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            audit(db, actor, "user_updated", user_id)
        return {"id": user_id}

    @router.get("/admin/platform")
    def platform(request: Request):
        require(request.state.actor, "administrator")
        with database(root) as db:
            return dict(db.execute("SELECT public_enabled FROM platform WHERE id=1").fetchone())

    @router.put("/admin/platform")
    def configure(payload: Platform, request: Request):
        actor = require(request.state.actor, "administrator")
        with database(root) as db:
            db.execute("UPDATE platform SET public_enabled=? WHERE id=1", (payload.public_enabled,))
            audit(db, actor, "public_enabled" if payload.public_enabled else "public_disabled")
        return payload

    @router.get("/admin/audit")
    def audit_events(request: Request):
        require(request.state.actor, "administrator")
        with database(root) as db:
            return [dict(row) for row in db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200")]

    return router


def bootstrap():
    from .app import database, migrate

    parser = argparse.ArgumentParser(description="Create the first administrator from the local console")
    parser.add_argument("username")
    args = parser.parse_args()
    password = getpass("Password (at least 12 characters): ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match")
    account = Account(username=args.username, password=password, role="administrator")
    root = Path(os.getenv("LINK_DATA_DIR", "/data"))
    migrate(root)
    with database(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            parser.error("Administrator bootstrap is only available before the first account")
        user_id = create_user(db, account.username, account.password, account.role)
        db.execute("UPDATE cases SET owner_id=? WHERE owner_id IS NULL", (user_id,))
        audit(db, {"id": user_id}, "administrator_bootstrapped", user_id)
    print("Administrator created.")


if __name__ == "__main__":
    bootstrap()
