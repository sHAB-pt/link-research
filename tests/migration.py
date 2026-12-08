"""Validate the v1-to-v2 migration inside the production image."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import backend.app as app


def test_v1_migration(root):
    seed_id, case_id, evidence_id = (str(uuid4()) for _ in range(3))
    original = b"synthetic migration test bytes"
    with app.database(root) as db:
        db.executescript(Path(app.__file__).with_name("schema.sql").read_text())
        db.execute("PRAGMA user_version = 1")
        timestamp = app.now()
        title, summary = app.SEEDS[0]
        db.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?)",
                   (seed_id, title, summary, "open", timestamp, timestamp))
        db.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?)",
                   (case_id, "Synthetic case", "", "closed", timestamp, timestamp))
        db.execute("INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (evidence_id, case_id, "sample.txt", "Synthetic", "generated material",
                    sha256(original).hexdigest(), len(original), timestamp))
    (root / "originals").mkdir()
    (root / "originals" / evidence_id).write_bytes(original)

    for _ in range(2):
        app.migrate(root)
        with app.database(root) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 2
            seed = app.find(db, "cases", seed_id)
            assert seed["story"]["country"] == "United States"
            assert app.find(db, "cases", case_id)["status"] == "closed"
            assert app.find(db, "cases", case_id)["story"]["timeline"] == []
            evidence = app.find(db, "evidence", evidence_id)
            assert evidence["case_id"] == case_id
            stored = (root / "originals" / evidence_id).read_bytes()
            assert stored == original
            assert sha256(stored).hexdigest() == evidence["sha256"]


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        test_v1_migration(Path(directory))
    print("PASS v1-to-v2 migration and idempotent restart")
