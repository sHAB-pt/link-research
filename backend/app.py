from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import sqlite3
from typing import Annotated, Literal
from uuid import UUID, uuid4

import anyio
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.requests import ClientDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, HttpUrl, StringConstraints, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .security import COOKIE, RateLimits, audit, auth_routes, case_scope, check_csrf, evidence_scope, require, session
from .story import SEED_STORIES, Story

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=8000)]
Classification = Literal["observation", "verified fact", "unverified claim", "generated material"]
EvidenceRole = Literal["original", "location photograph", "document"]
TABLES = ("cases", "evidence", "hypotheses", "sources")
SEEDS = (
    ("Jonathan Reed / LINK Artifact",
     "Unverified claim of a forest encounter on 1996-10-15 in Washington, USA. "
     "Rachel Lake / Box Canyon Creek is an unverified location hypothesis."),
    ("CARET / Isaac",
     "Materials reportedly circulated in 2007. Authorship and claims about the "
     "diagrams are unverified. No shared writing system has been established."),
)


Visibility = Literal["private", "public"]


class EvidenceRights(BaseModel):
    rights: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    source_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2083)] = ""


class PublicationReview(BaseModel):
    decision: Literal["approved", "rejected"]
    note: Notes = ""


class CaseInput(BaseModel):
    title: Title
    summary: Notes = ""
    status: Literal["open", "closed"] = "open"
    story: Story | None = None
    visibility: Visibility | None = None


class HypothesisInput(BaseModel):
    title: Title
    notes: Notes = ""
    status: Literal["proposed", "under review", "withdrawn"] = "proposed"


class SourceInput(BaseModel):
    title: Title
    url: HttpUrl
    notes: Notes = ""
    captured_on: date | None = None
    event_on: date | None = None
    archive: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    archive_record_id: Title | None = None

    @field_validator("url")
    @classmethod
    def reject_url_credentials(cls, url):
        if url.username is not None or url.password is not None:
            raise ValueError("Source URLs must not contain embedded credentials")
        return url


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def database(root):
    connection = sqlite3.connect(root / "link.sqlite3")
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection
    finally:
        connection.close()


def migrate(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    (root / "originals").mkdir(mode=0o700, exist_ok=True)
    with database(root) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        fresh = version == 0
        if version == 0:
            schema = Path(__file__).with_name("schema.sql").read_text()
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            for title, summary in SEEDS:
                timestamp = now()
                db.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?)",
                           (str(uuid4()), title, summary, "open", timestamp, timestamp))
            version = 1
        if version == 1:
            db.execute("ALTER TABLE cases ADD COLUMN story TEXT NOT NULL DEFAULT '{}'")
            for title, summary in SEEDS:
                db.execute("UPDATE cases SET story = ? WHERE title = ? AND summary = ?",
                           (SEED_STORIES[title].model_dump_json(), title, summary))
            version = 2
        if version == 2:
            db.execute("ALTER TABLE evidence ADD COLUMN role TEXT NOT NULL DEFAULT 'original'")
            db.execute("ALTER TABLE sources ADD COLUMN archive TEXT NOT NULL DEFAULT ''")
            db.execute("ALTER TABLE sources ADD COLUMN archive_record_id TEXT")
            for (title, summary), category in zip(SEEDS, ("Reported encounters", "Artifacts and documents")):
                db.execute(
                    "UPDATE cases SET story = json_set(story, '$.category', ?) "
                    "WHERE title = ? AND summary = ? AND coalesce(json_extract(story, '$.category'), '') = ''",
                    (category, title, summary),
                )
            version = 3
        if version == 3:
            for statement in Path(__file__).with_name("security.sql").read_text().split(";"):
                if statement.strip():
                    db.execute(statement)
            if fresh:
                db.execute("UPDATE cases SET visibility='public'")
            db.execute("PRAGMA user_version = 4")
        elif version != 4:
            raise RuntimeError(f"Unsupported database version {version}")


def serialize(row):
    record = dict(row)
    if "story" in record:
        record["story"] = Story.model_validate(json.loads(record["story"])).model_dump()
    return record


def find(db, table, record_id):
    row = db.execute(f"SELECT * FROM {table} WHERE id = ?", (str(record_id),)).fetchone()
    if row is None:
        raise HTTPException(404, "Record not found")
    return serialize(row)


def insert(db, table, values):
    record = {"id": str(uuid4()), **values, "created_at": now()}
    columns = ", ".join(record)
    placeholders = ", ".join("?" for _ in record)
    db.execute(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", tuple(record.values()))
    return record


def actor_case(db, actor, case_id, *, write=False):
    if write:
        require(actor)
    scope, values = case_scope(actor, write=write)
    row = db.execute(f"SELECT * FROM cases WHERE id=? AND ({scope})", (str(case_id), *values)).fetchone()
    if row is None:
        raise HTTPException(404, "Case not found")
    return case_response(actor, row)


def case_response(actor, row):
    record = serialize(row)
    owner = record.pop("owner_id")
    admin = actor and actor["role"] == "administrator"
    record["can_upload"] = bool(admin or (actor and actor["id"] == owner))
    record["can_edit"] = bool(admin or (record["can_upload"] and record["visibility"] == "private"))
    return record


def require_evidence_owner(db, actor, case_id):
    record = actor_case(db, actor, case_id)
    if not record["can_upload"]:
        raise HTTPException(404, "Case not found")


def evidence_response(actor, row):
    record = dict(row)
    owner = record.pop("case_owner", None)
    record.pop("submitter_id", None)
    record["can_manage"] = bool(actor and (actor["role"] == "administrator" or owner == actor["id"]))
    if not record["can_manage"]:
        record.pop("review_note", None)
    return record


def actor_evidence(db, actor, record_id, *, review=False):
    scope, values = evidence_scope(actor, review=review)
    row = db.execute(f"SELECT evidence.* FROM evidence JOIN cases ON case_id=cases.id "
                     f"WHERE evidence.id=? AND ({scope})", (str(record_id), *values)).fetchone()
    if row is None:
        raise HTTPException(404, "Evidence not found")
    return dict(row)


def scoped_rows(db, actor, table, case_id=None, *, limit=None):
    if table == "cases":
        scope, values = case_scope(actor)
        source = "cases"
        ordering = "updated_at"
    else:
        scope, values = evidence_scope(actor) if table == "evidence" else case_scope(actor)
        source = f"{table} JOIN cases ON {table}.case_id=cases.id"
        ordering = "created_at"
        if case_id is not None:
            scope = f"({scope}) AND cases.id=?"
            values = (*values, str(case_id))
    columns = f"{table}.*"
    if table == "evidence":
        columns += ", cases.owner_id AS case_owner"
    sql = f"SELECT {columns} FROM {source} WHERE {scope} ORDER BY {table}.{ordering} DESC, {table}.id"
    if limit is not None:
        sql += " LIMIT ?"
        values = (*values, limit)
    rows = db.execute(sql, values)
    if table == "cases":
        return [case_response(actor, row) for row in rows]
    if table == "evidence":
        return [evidence_response(actor, row) for row in rows]
    return [dict(row) for row in rows]


def scoped_count(db, actor, table):
    if table == "cases":
        scope, values = case_scope(actor)
        return db.execute(f"SELECT count(*) FROM cases WHERE {scope}", values).fetchone()[0]
    scope, values = evidence_scope(actor) if table == "evidence" else case_scope(actor)
    return db.execute(f"SELECT count(*) FROM {table} JOIN cases ON case_id=cases.id WHERE {scope}",
                      values).fetchone()[0]


class LimitJSON:
    """Bound JSON before decoding, including requests without Content-Length."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        path = scope["path"]
        if scope["method"] == "POST" and re.fullmatch(r"/api/cases/[0-9a-fA-F-]{36}/evidence", path):
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > 1024 * 1024:
                return await JSONResponse({"detail": "JSON body exceeds 1 MiB"}, status_code=413)(scope, receive, send)
            if not message.get("more_body"):
                break
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


def source_address(value):
    if not value:
        return None
    from pydantic import TypeAdapter, ValidationError
    try:
        url = TypeAdapter(HttpUrl).validate_python(value)
        if url.username is not None or url.password is not None:
            raise ValueError()
        return str(url)
    except (ValidationError, ValueError):
        raise HTTPException(422, "Evidence source URL must be HTTP(S) without embedded credentials") from None


def evidence_file(root, record_id):
    path = root / "originals" / str(record_id)
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Original file is missing")
    return path


def sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def validate_upload(suffix, header):
    signature = bytes(header)
    plain = signature.lstrip(b"\xef\xbb\xbf \t\n\r").lower()
    if signature.startswith((b"MZ", b"\x7fELF", b"#!")) or plain.startswith(
        (b"<!doctype html", b"<html", b"<script", b"<svg", b"<?xml")
    ):
        raise HTTPException(415, "Executable and active web content is not accepted")
    required = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff",
                ".jpeg": b"\xff\xd8\xff", ".pdf": b"%PDF-", ".docx": b"PK\x03\x04",
                ".odt": b"PK\x03\x04", ".wav": b"RIFF", ".flac": b"fLaC"}
    if suffix in required and not signature.startswith(required[suffix]):
        raise HTTPException(415, "File signature does not match the extension")
    if suffix == ".wav" and signature[8:12] != b"WAVE":
        raise HTTPException(415, "File signature does not match the extension")


def create_app(root: Path, static: Path | None = None, limit: int = 100 * 1024 * 1024):
    @asynccontextmanager
    async def lifespan(app):
        await anyio.to_thread.run_sync(migrate, root)
        yield

    app = FastAPI(title="LINK Research", version="0.2.1", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    limits = RateLimits()
    public_origin = os.getenv("LINK_PUBLIC_ORIGIN", "").rstrip("/")
    if public_origin and not public_origin.startswith("https://"):
        raise RuntimeError("LINK_PUBLIC_ORIGIN must use HTTPS")
    trusted_hosts = ["localhost", "127.0.0.1"]
    if public_origin:
        from urllib.parse import urlsplit
        parsed = urlsplit(public_origin)
        if not parsed.hostname or parsed.path or parsed.username or parsed.query or parsed.fragment:
            raise RuntimeError("LINK_PUBLIC_ORIGIN must be a single HTTPS origin")
        trusted_hosts.append(parsed.hostname)

    app.add_middleware(LimitJSON)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)
    app.include_router(auth_routes(root, database, bool(public_origin) or os.getenv("LINK_SECURE_COOKIE") == "1"))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, exc):
        detail = [{"loc": error["loc"], "msg": error["msg"]} for error in exc.errors()]
        return JSONResponse({"detail": detail}, status_code=422)

    def get_session(request):
        with database(root) as db:
            return session(db, request)

    @app.middleware("http")
    async def local_workspace(request: Request, call_next):
        path = request.scope["path"]
        if path.startswith("/api/"):
            write = request.method not in {"GET", "HEAD", "OPTIONS"}
            login = request.method == "POST" and path == "/api/session"
            ip = request.client.host if request.client else "local"
            kind = "login" if login else "upload" if write and path.endswith("/evidence") else "write" if write else "read"
            if not limits.allow(ip, kind):
                return JSONResponse({"detail": "Request limit exceeded"}, status_code=429,
                                    headers={"Retry-After": "60", "Cache-Control": "no-store"})
            actor = await anyio.to_thread.run_sync(get_session, request) if request.cookies.get(COOKIE) else None
            request.state.actor = actor
            if write:
                origin = request.headers.get("origin")
                expected = public_origin or f"{request.url.scheme}://{request.headers.get('host', '')}"
                if request.headers.get("sec-fetch-site") == "cross-site" or (origin is not None and origin != expected):
                    return JSONResponse({"detail": "Cross-origin writes are blocked"}, status_code=403)
                if login and request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
                    return JSONResponse({"detail": "Sign-in requires JSON"}, status_code=415)
                if not login and not actor:
                    return JSONResponse({"detail": "Sign in to continue"}, status_code=401)
                if not login:
                    try:
                        check_csrf(actor, request)
                    except HTTPException as error:
                        return JSONResponse({"detail": error.detail}, status_code=error.status_code)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; worker-src 'self' blob:; img-src 'self' data: blob: https://gibs.earthdata.nasa.gov; connect-src 'self' https://gibs.earthdata.nasa.gov; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        if request.scope["path"].startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        return response

    @app.get("/api/health")
    def health():
        with database(root) as db:
            db.execute("SELECT id FROM cases LIMIT 1").fetchone()
        return {"status": "ok", "version": "0.2.1", "upload_limit": limit}

    @app.get("/api/dashboard")
    def dashboard(request: Request):
        actor = request.state.actor
        with database(root) as db:
            db.execute("BEGIN")
            counts = {table: scoped_count(db, actor, table) for table in TABLES}
            return {"counts": counts, "recent_cases": scoped_rows(db, actor, "cases", limit=5)}

    @app.get("/api/cases")
    def cases(request: Request):
        with database(root) as db:
            return scoped_rows(db, request.state.actor, "cases")

    @app.post("/api/cases", status_code=201)
    def create_case(payload: CaseInput, request: Request):
        actor = require(request.state.actor)
        if payload.visibility == "public":
            require(actor, "administrator")
        with database(root) as db:
            record = insert(db, "cases", {**payload.model_dump(exclude={"story", "visibility"}),
                                         "story": (payload.story or Story()).model_dump_json(),
                                         "updated_at": now(), "owner_id": actor["id"],
                                         "visibility": payload.visibility or "private"})
            audit(db, actor, "case_created", record["id"])
            return case_response(actor, record)

    @app.get("/api/cases/{case_id}")
    def get_case(case_id: UUID, request: Request):
        with database(root) as db:
            return actor_case(db, request.state.actor, case_id)

    @app.put("/api/cases/{case_id}")
    def update_case(case_id: UUID, payload: CaseInput, request: Request):
        actor = require(request.state.actor)
        if payload.visibility == "public":
            require(actor, "administrator")
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            record = actor_case(db, actor, case_id, write=True)
            db.execute("UPDATE cases SET title=?, summary=?, status=?, updated_at=?, story=coalesce(?, story), "
                       "visibility=coalesce(?,visibility) WHERE id=?",
                       (payload.title, payload.summary, payload.status, now(),
                        payload.story.model_dump_json() if payload.story else None,
                        payload.visibility, str(case_id)))
            audit(db, actor, "case_visibility_changed" if payload.visibility and record["visibility"] != payload.visibility
                  else "case_updated", str(case_id))
            return actor_case(db, actor, case_id)

    @app.delete("/api/cases/{case_id}", status_code=204)
    def delete_case(case_id: UUID, request: Request):
        actor = require(request.state.actor)
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            actor_case(db, actor, case_id, write=True)
            try:
                db.execute("DELETE FROM cases WHERE id=?", (str(case_id),))
            except sqlite3.IntegrityError as exc:
                raise HTTPException(409, "Cases containing original evidence cannot be deleted") from exc
            audit(db, actor, "case_deleted", str(case_id))

    @app.get("/api/evidence")
    @app.get("/api/hypotheses")
    @app.get("/api/sources")
    def records(request: Request, case_id: UUID | None = None):
        table = request.scope["path"].rsplit("/", 1)[-1]
        actor = request.state.actor
        with database(root) as db:
            db.execute("BEGIN")
            if case_id is not None:
                actor_case(db, actor, case_id)
            return scoped_rows(db, actor, table, case_id)

    def add_case_record(case_id, actor, table, payload):
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            actor_case(db, actor, case_id, write=True)
            record = insert(db, table, {"case_id": str(case_id), **payload.model_dump(mode="json")})
            audit(db, actor, f"{table}_created", record["id"])
            return record

    @app.post("/api/cases/{case_id}/hypotheses", status_code=201)
    def add_hypothesis(case_id: UUID, payload: HypothesisInput, request: Request):
        return add_case_record(case_id, request.state.actor, "hypotheses", payload)

    @app.post("/api/cases/{case_id}/sources", status_code=201)
    def add_source(case_id: UUID, payload: SourceInput, request: Request):
        return add_case_record(case_id, request.state.actor, "sources", payload)

    def save_evidence(case_id, record_id, actor, metadata):
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            require_evidence_owner(db, actor, case_id)
            existing = db.execute("SELECT id FROM evidence WHERE case_id=? AND sha256=?",
                                  (str(case_id), metadata["sha256"])).fetchone()
            if existing:
                raise HTTPException(409, "This case already contains an original with the same SHA-256")
            fields = {"id": record_id, "case_id": str(case_id), "submitter_id": actor["id"], **metadata}
            names = ", ".join(fields)
            slots = ", ".join("?" for _ in fields)
            db.execute(f"INSERT INTO evidence ({names}) VALUES ({slots})", tuple(fields.values()))
            audit(db, actor, "evidence_uploaded", record_id)
        return evidence_response(actor, {**fields, "case_owner": actor["id"]})

    @app.post("/api/cases/{case_id}/evidence", status_code=201)
    async def upload(case_id: UUID, request: Request,
                     filename: Annotated[str, Query(min_length=1, max_length=255)],
                     provenance: Annotated[str, Query(min_length=1, max_length=4000)],
                     classification: Classification = "unverified claim", role: EvidenceRole = "original",
                     source_url: Annotated[str, Query(max_length=2083)] = "",
                     rights: Annotated[str, Query(max_length=2000)] = ""):
        actor = require(request.state.actor)
        source_url = source_address(source_url)
        rights = rights.strip()
        filename = re.sub(r"[\x00-\x1f\x7f]", "", filename.replace("\\", "/").rsplit("/", 1)[-1]).strip()
        if filename in {"", ".", ".."} or not provenance.strip():
            raise HTTPException(422, "A filename and provenance are required")
        suffix = Path(filename).suffix.lower()
        allowed = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".tif", ".tiff", ".heic", ".avif",
                   ".txt", ".pdf", ".csv", ".docx", ".odt", ".rtf", ".mp4", ".m4v", ".mov",
                   ".webm", ".mkv", ".avi", ".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".bin"}
        if suffix not in allowed:
            raise HTTPException(415, "Unsupported evidence file extension")
        length = request.headers.get("content-length")
        if length is not None and int(length) > limit:
            raise HTTPException(413, "File exceeds upload limit")
        record_id = str(uuid4())
        path = root / "originals" / record_id
        digest = sha256()
        size = 0

        def check_case():
            with database(root) as db:
                require_evidence_owner(db, actor, case_id)

        await anyio.to_thread.run_sync(check_case)
        recorded = False
        try:
            header = bytearray()
            with anyio.fail_after(120):
                async with await anyio.open_file(path, "xb") as file:
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > limit:
                            raise HTTPException(413, "File exceeds upload limit")
                        if len(header) < 512:
                            header.extend(chunk[:512 - len(header)])
                        digest.update(chunk)
                        await file.write(chunk)
                    if size == 0:
                        raise HTTPException(422, "File is empty")
                    validate_upload(suffix, header)
                    await file.flush()
                    await anyio.to_thread.run_sync(os.fsync, file.fileno())
                await anyio.to_thread.run_sync(sync_directory, path.parent)
            with anyio.CancelScope(shield=True):
                record = await anyio.to_thread.run_sync(save_evidence, case_id, record_id, actor, {
                    "filename": filename, "provenance": provenance.strip(), "classification": classification, "role": role,
                    "sha256": digest.hexdigest(), "size": size, "created_at": now(),
                    "source_url": source_url, "rights": rights, "publication": "private", "review_note": "",
                })
                recorded = True
            return record
        except TimeoutError:
            raise HTTPException(408, "Upload timed out") from None
        except ClientDisconnect:
            raise HTTPException(400, "Upload interrupted") from None
        finally:
            if not recorded:
                with anyio.CancelScope(shield=True):
                    await anyio.to_thread.run_sync(lambda: path.unlink(missing_ok=True))

    @app.get("/api/moderation")
    def moderation(request: Request):
        require(request.state.actor, "moderator", "administrator")
        with database(root) as db:
            return [dict(row) for row in db.execute(
                "SELECT evidence.*, cases.title AS case_title FROM evidence JOIN cases ON cases.id=case_id "
                "WHERE publication='pending' ORDER BY evidence.created_at LIMIT 200"
            )]

    @app.put("/api/evidence/{record_id}/rights")
    def update_rights(record_id: UUID, payload: EvidenceRights, request: Request):
        actor = require(request.state.actor)
        url = source_address(payload.source_url)
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            record = actor_evidence(db, actor, record_id)
            require_evidence_owner(db, actor, record["case_id"])
            if record["publication"] not in {"private", "rejected"}:
                raise HTTPException(409, "Withdraw the submission before editing its rights")
            db.execute("UPDATE evidence SET rights=?, source_url=? WHERE id=?",
                       (payload.rights, url, str(record_id)))
            audit(db, actor, "evidence_rights_updated", str(record_id))
        return {"rights": payload.rights, "source_url": url}

    @app.post("/api/evidence/{record_id}/submit")
    def submit_evidence(record_id: UUID, request: Request):
        actor = require(request.state.actor)
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            record = actor_evidence(db, actor, record_id)
            require_evidence_owner(db, actor, record["case_id"])
            if not record["rights"]:
                raise HTTPException(422, "Describe the license or permission to redistribute before submitting")
            if record["publication"] not in {"private", "rejected"}:
                raise HTTPException(409, "Only private or rejected evidence can be submitted")
            db.execute("UPDATE evidence SET publication='pending', review_note='' WHERE id=?", (str(record_id),))
            audit(db, actor, "evidence_submitted", str(record_id))
        return {"publication": "pending"}

    @app.post("/api/evidence/{record_id}/review")
    def review_evidence(record_id: UUID, payload: PublicationReview, request: Request):
        actor = require(request.state.actor, "moderator", "administrator")
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            record = actor_evidence(db, actor, record_id, review=True)
            if record["publication"] != "pending":
                raise HTTPException(409, "Only pending evidence can be reviewed")
            if record["submitter_id"] == actor["id"]:
                raise HTTPException(403, "A different account must review this evidence")
            if payload.decision == "rejected" and not payload.note:
                raise HTTPException(422, "Provide a reason for rejection")
            db.execute("UPDATE evidence SET publication=?, review_note=? WHERE id=?",
                       (payload.decision, payload.note, str(record_id)))
            audit(db, actor, f"evidence_{payload.decision}", str(record_id))
        return {"publication": payload.decision}

    @app.post("/api/evidence/{record_id}/withdraw")
    def withdraw_evidence(record_id: UUID, request: Request):
        actor = require(request.state.actor)
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            record = actor_evidence(db, actor, record_id, review=True)
            case = find(db, "cases", record["case_id"])
            if actor["role"] != "administrator" and case["owner_id"] != actor["id"]:
                raise HTTPException(404, "Evidence not found")
            db.execute("UPDATE evidence SET publication='private', review_note='' WHERE id=?", (str(record_id),))
            audit(db, actor, "evidence_withdrawn", str(record_id))
        return {"publication": "private"}

    @app.get("/api/evidence/{record_id}/download")
    def download(record_id: UUID, request: Request):
        with database(root) as db:
            record = actor_evidence(db, request.state.actor, record_id, review=True)
        path = evidence_file(root, record_id)
        return FileResponse(path, filename=record["filename"], media_type="application/octet-stream")

    @app.get("/api/evidence/{record_id}/image")
    def image_preview(record_id: UUID, request: Request):
        with database(root) as db:
            actor_evidence(db, request.state.actor, record_id, review=True)
        path = evidence_file(root, record_id)
        try:
            with path.open("rb") as original:
                header = original.read(12)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Original file is missing") from exc
        formats = {
            b"\x89PNG\r\n\x1a\n": "image/png",
            b"\xff\xd8\xff": "image/jpeg",
        }
        media_type = next((mime for signature, mime in formats.items() if header.startswith(signature)), None)
        if media_type is None:
            raise HTTPException(415, "This evidence file has no image preview")
        return FileResponse(path, media_type=media_type)

    @app.get("/api/evidence/{record_id}/play")
    def playable_media(record_id: UUID, request: Request):
        with database(root) as db:
            actor_evidence(db, request.state.actor, record_id, review=True)
        path = evidence_file(root, record_id)
        try:
            with path.open("rb") as original:
                header = original.read(64)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Original file is missing") from exc
        if header.startswith(b"RIFF") and header[8:12] == b"WAVE":
            media_type = "audio/wav"
        elif header.startswith(b"fLaC"):
            media_type = "audio/flac"
        elif header.startswith(b"ID3") or (len(header) > 2 and header[0] == 255 and header[1] & 224 == 224):
            media_type = "audio/mpeg"
        elif header[4:8] == b"ftyp":
            media_type = "video/mp4"
        elif header.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in header:
            media_type = "video/webm"
        else:
            raise HTTPException(415, "This evidence file has no playable preview")
        return FileResponse(path, media_type=media_type)

    @app.get("/api/export")
    def export(request: Request, case_id: UUID | None = None):
        actor = require(request.state.actor)
        with database(root) as db:
            db.execute("BEGIN")
            contents = {"cases": [actor_case(db, actor, case_id)] if case_id else scoped_rows(db, actor, "cases")}
            for table in TABLES[1:]:
                contents[table] = scoped_rows(db, actor, table, case_id)
        return JSONResponse({"schema_version": 4, "exported_at": now(), **contents},
                            headers={"Content-Disposition": 'attachment; filename="link-research.json"'})

    if static:
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/")
        def index():
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app(Path(os.environ.get("LINK_DATA_DIR", "/data")),
                 Path(os.environ["LINK_STATIC_DIR"]) if "LINK_STATIC_DIR" in os.environ else None)
