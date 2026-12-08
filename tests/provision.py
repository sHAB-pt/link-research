"""Provision a disposable test instance and return its generated password."""
import os
from pathlib import Path
from secrets import token_urlsafe

from backend.app import database
from backend.security import create_user

root = Path(os.environ["LINK_DATA_DIR"])
password = token_urlsafe(24)
with database(root) as db:
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT id FROM users LIMIT 1").fetchone():
        raise SystemExit("Test provisioning requires a fresh disposable workspace")
    create_user(db, "test-administrator", password, "administrator")
print(password)
