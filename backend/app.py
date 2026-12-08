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
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, HttpUrl, StringConstraints, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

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


class CaseInput(BaseModel):
    title: Title
    summary: Notes = ""
    status: Literal["open", "closed"] = "open"
    story: Story | None = None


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
            db.execute("PRAGMA user_version = 3")
        elif version != 3:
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


def list_rows(db, table, case_id=None):
    if case_id is None:
        rows = db.execute(f"SELECT * FROM {table} ORDER BY created_at DESC, id")
    else:
        rows = db.execute(f"SELECT * FROM {table} WHERE case_id = ? ORDER BY created_at DESC, id",
                          (str(case_id),))
    return [serialize(row) for row in rows]


def create_app(root: Path, static: Path | None = None, limit: int = 100 * 1024 * 1024):
    @asynccontextmanager
    async def lifespan(app):
        await anyio.to_thread.run_sync(migrate, root)
        yield

    app = FastAPI(title="LINK Research", version="0.2.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_workspace(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            expected_origin = f"{request.url.scheme}://{request.headers.get('host', '')}"
            if request.headers.get("sec-fetch-site") == "cross-site" or (
                origin is not None and origin != expected_origin
            ):
                return JSONResponse({"detail": "Cross-origin writes are blocked"}, status_code=403)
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
        return {"status": "ok", "version": "0.2.0", "upload_limit": limit}

    @app.get("/api/dashboard")
    def dashboard():
        with database(root) as db:
            counts = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in TABLES}
            recent = db.execute("SELECT * FROM cases ORDER BY updated_at DESC LIMIT 5")
            return {"counts": counts, "recent_cases": [serialize(row) for row in recent]}

    @app.get("/api/cases")
    def cases():
        with database(root) as db:
            return list_rows(db, "cases")

    @app.post("/api/cases", status_code=201)
    def create_case(payload: CaseInput):
        with database(root) as db:
            return serialize(insert(db, "cases", {**payload.model_dump(exclude={"story"}),
                                                  "story": (payload.story or Story()).model_dump_json(),
                                                  "updated_at": now()}))

    @app.get("/api/cases/{case_id}")
    def get_case(case_id: UUID):
        with database(root) as db:
            return find(db, "cases", case_id)

    @app.put("/api/cases/{case_id}")
    def update_case(case_id: UUID, payload: CaseInput):
        with database(root) as db:
            db.execute("UPDATE cases SET title=?, summary=?, status=?, updated_at=?, story=coalesce(?, story) WHERE id=?",
                       (payload.title, payload.summary, payload.status, now(),
                        payload.story.model_dump_json() if payload.story else None, str(case_id)))
            return find(db, "cases", case_id)

    @app.delete("/api/cases/{case_id}", status_code=204)
    def delete_case(case_id: UUID):
        with database(root) as db:
            try:
                deleted = db.execute("DELETE FROM cases WHERE id=?", (str(case_id),))
            except sqlite3.IntegrityError as exc:
                raise HTTPException(409, "Cases containing original evidence cannot be deleted") from exc
            if deleted.rowcount == 0:
                raise HTTPException(404, "Record not found")

    @app.get("/api/evidence")
    @app.get("/api/hypotheses")
    @app.get("/api/sources")
    def records(request: Request, case_id: UUID | None = None):
        table = request.url.path.rsplit("/", 1)[-1]
        with database(root) as db:
            if case_id is not None:
                find(db, "cases", case_id)
            return list_rows(db, table, case_id)

    @app.post("/api/cases/{case_id}/hypotheses", status_code=201)
    def add_hypothesis(case_id: UUID, payload: HypothesisInput):
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            find(db, "cases", case_id)
            return insert(db, "hypotheses", {"case_id": str(case_id), **payload.model_dump()})

    @app.post("/api/cases/{case_id}/sources", status_code=201)
    def add_source(case_id: UUID, payload: SourceInput):
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            find(db, "cases", case_id)
            return insert(db, "sources", {"case_id": str(case_id), **payload.model_dump(mode="json")})

    def save_evidence(case_id, record_id, metadata):
        with database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            find(db, "cases", case_id)
            db.execute("INSERT INTO evidence (id, case_id, filename, provenance, classification, sha256, size, created_at, role) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (record_id, str(case_id), metadata["filename"], metadata["provenance"],
                        metadata["classification"], metadata["sha256"], metadata["size"], metadata["created_at"], metadata["role"]))
        return {"id": record_id, "case_id": str(case_id), **metadata}

    @app.post("/api/cases/{case_id}/evidence", status_code=201)
    async def upload(case_id: UUID, request: Request,
                     filename: Annotated[str, Query(min_length=1, max_length=255)],
                     provenance: Annotated[str, Query(min_length=1, max_length=4000)],
                     classification: Classification = "unverified claim", role: EvidenceRole = "original"):
        filename = re.sub(r"[\x00-\x1f\x7f]", "", filename.replace("\\", "/").rsplit("/", 1)[-1]).strip()
        if filename in {"", ".", ".."} or not provenance.strip():
            raise HTTPException(422, "A filename and provenance are required")
        length = request.headers.get("content-length")
        if length is not None and int(length) > limit:
            raise HTTPException(413, "File exceeds upload limit")
        record_id = str(uuid4())
        path = root / "originals" / record_id
        digest = sha256()
        size = 0

        def check_case():
            with database(root) as db:
                find(db, "cases", case_id)

        await anyio.to_thread.run_sync(check_case)
        recorded = False
        try:
            async with await anyio.open_file(path, "xb") as file:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > limit:
                        raise HTTPException(413, "File exceeds upload limit")
                    digest.update(chunk)
                    await file.write(chunk)
                if size == 0:
                    raise HTTPException(422, "File is empty")
                await file.flush()
                await anyio.to_thread.run_sync(os.fsync, file.fileno())
            with anyio.CancelScope(shield=True):
                record = await anyio.to_thread.run_sync(save_evidence, case_id, record_id, {
                    "filename": filename, "provenance": provenance.strip(), "classification": classification, "role": role,
                    "sha256": digest.hexdigest(), "size": size, "created_at": now(),
                })
                recorded = True
            return record
        finally:
            if not recorded:
                with anyio.CancelScope(shield=True):
                    await anyio.to_thread.run_sync(lambda: path.unlink(missing_ok=True))

    @app.get("/api/evidence/{record_id}/download")
    def download(record_id: UUID):
        with database(root) as db:
            record = find(db, "evidence", record_id)
        path = root / "originals" / str(record_id)
        if not path.is_file():
            raise HTTPException(404, "Original file is missing")
        return FileResponse(path, filename=record["filename"], media_type="application/octet-stream")

    @app.get("/api/evidence/{record_id}/image")
    def image_preview(record_id: UUID):
        with database(root) as db:
            find(db, "evidence", record_id)
        path = root / "originals" / str(record_id)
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
    def playable_media(record_id: UUID):
        with database(root) as db:
            find(db, "evidence", record_id)
        path = root / "originals" / str(record_id)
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
    def export(case_id: UUID | None = None):
        with database(root) as db:
            db.execute("BEGIN")
            contents = {"cases": [find(db, "cases", case_id)] if case_id else list_rows(db, "cases")}
            for table in TABLES[1:]:
                contents[table] = list_rows(db, table, case_id)
        return JSONResponse({"schema_version": 3, "exported_at": now(), **contents},
                            headers={"Content-Disposition": 'attachment; filename="link-research.json"'})

    if static:
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/")
        def index():
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app(Path(os.environ.get("LINK_DATA_DIR", "/data")),
                 Path(os.environ["LINK_STATIC_DIR"]) if "LINK_STATIC_DIR" in os.environ else None)
