CREATE TABLE users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('researcher','moderator','administrator')),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1))
);
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE INDEX sessions_user ON sessions(user_id);
CREATE INDEX sessions_expiry ON sessions(expires_at);
CREATE TABLE platform (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    public_enabled INTEGER NOT NULL DEFAULT 1 CHECK (public_enabled IN (0,1))
);
INSERT INTO platform (id) VALUES (1);
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY,
    occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    actor_id TEXT REFERENCES users(id),
    action TEXT NOT NULL,
    target TEXT
);
ALTER TABLE cases ADD COLUMN owner_id TEXT REFERENCES users(id);
ALTER TABLE cases ADD COLUMN visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility IN ('private','public'));
ALTER TABLE evidence ADD COLUMN submitter_id TEXT REFERENCES users(id);
ALTER TABLE evidence ADD COLUMN publication TEXT NOT NULL DEFAULT 'private'
    CHECK (publication IN ('private','pending','approved','rejected'));
ALTER TABLE evidence ADD COLUMN source_url TEXT;
ALTER TABLE evidence ADD COLUMN rights TEXT NOT NULL DEFAULT '';
ALTER TABLE evidence ADD COLUMN review_note TEXT NOT NULL DEFAULT '';
CREATE INDEX cases_owner ON cases(owner_id);
CREATE INDEX evidence_case_digest ON evidence(case_id, sha256);
CREATE INDEX evidence_publication ON evidence(publication);
