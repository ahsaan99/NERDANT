import sqlite3

from flask import current_app, g

SCHEMA_VERSION = 1  # keep in step with PRAGMA user_version in schema.sql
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


def init_db():
    """Create any missing tables. Existing data is never touched."""
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))
    db.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
