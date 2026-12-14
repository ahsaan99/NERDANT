import os
import re
import sqlite3

from flask import current_app, g

SCHEMA_VERSION = 3  # the number of the newest file in nerdant/migrations
DATA_SOURCES = ("hardware", "phone", "manual", "simulated")


def get_db():
    """One SQLite connection per request, with foreign keys enforced."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _migrations():
    """(version, sql) pairs from nerdant/migrations/NNN_name.sql, oldest first."""
    folder = os.path.join(current_app.root_path, "migrations")
    found = []
    for name in os.listdir(folder):
        match = re.match(r"(\d+)_.*\.sql$", name)
        if match:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                found.append((int(match.group(1)), f.read()))
    return sorted(found)


def init_db():
    """Create a new database, or upgrade an older one. Existing data is kept.

    schema.sql is the frozen version-1 schema. Every later change is a numbered
    file in nerdant/migrations, applied once, in order, inside a transaction.
    """
    db = get_db()
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        with current_app.open_resource("schema.sql") as f:
            db.executescript(f.read().decode("utf-8"))
        version = 1
    for target, sql in _migrations():
        if target > version:
            db.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {target};\nCOMMIT;")
            version = target
    db.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
