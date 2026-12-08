"""Validate the legacy migrations inside the production image."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import backend.app as app


def test_migration(root, version):
    seed_id, case_id, evidence_id = (str(uuid4()) for _ in range(3))
    original = b"synthetic migration test bytes"
    with app.database(root) as db:
        db.executescript(Path(app.__file__).with_name("schema.sql").read_text())
        db.execute(f"PRAGMA user_version = {version}")
        timestamp = app.now()
        title, summary = app.SEEDS[0]
        db.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?)",
                   (seed_id, title, summary, "open", timestamp, timestamp))
        db.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?)",
                   (case_id, "Synthetic case", "", "closed", timestamp, timestamp))
        db.execute("INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (evidence_id, case_id, "sample.txt", "Synthetic", "generated material",
                    sha256(original).hexdigest(), len(original), timestamp))
        if version >= 2:
            db.execute("ALTER TABLE cases ADD COLUMN story TEXT NOT NULL DEFAULT '{}'")
            db.execute("UPDATE cases SET story = ? WHERE id = ?",
                       (json.dumps({"historical_context": "Preserve me"}), case_id))
            db.execute("UPDATE cases SET story = ? WHERE id = ?",
                       (json.dumps({**app.SEED_STORIES[title].model_dump(), "category": "Reported encounters"}), seed_id))
        if version == 3:
            db.execute("ALTER TABLE evidence ADD COLUMN role TEXT NOT NULL DEFAULT 'original'")
            db.execute("ALTER TABLE sources ADD COLUMN archive TEXT NOT NULL DEFAULT ''")
            db.execute("ALTER TABLE sources ADD COLUMN archive_record_id TEXT")
    (root / "originals").mkdir()
    (root / "originals" / evidence_id).write_bytes(original)

    for _ in range(2):
        app.migrate(root)
        with app.database(root) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 4
            seed = app.find(db, "cases", seed_id)
            assert seed["story"]["country"] == "United States"
            assert app.find(db, "cases", case_id)["status"] == "closed"
            assert app.find(db, "cases", case_id)["story"]["timeline"] == []
            evidence = app.find(db, "evidence", evidence_id)
            assert evidence["case_id"] == case_id
            assert evidence["role"] == "original"
            assert evidence["publication"] == "private"
            assert seed["visibility"] == "private"
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            assert seed["story"]["category"] == "Reported encounters"
            if version >= 2:
                assert app.find(db, "cases", case_id)["story"]["historical_context"] == "Preserve me"
            stored = (root / "originals" / evidence_id).read_bytes()
            assert stored == original
            assert sha256(stored).hexdigest() == evidence["sha256"]


if __name__ == "__main__":
    for version in (1, 2, 3):
        with TemporaryDirectory() as directory:
            test_migration(Path(directory), version)
        print(f"PASS v{version}-to-v4 migration and idempotent restart")
