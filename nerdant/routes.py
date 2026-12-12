from flask import jsonify, render_template

from .cleanup import STAGE_LABELS
from .db import get_db


def _count(db, sql):
    return db.execute(sql).fetchone()[0]


def register_routes(app):
    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/")
    def home():
        db = get_db()
        stats = {
            "campsites": _count(db, "SELECT COUNT(*) FROM campsites"),
            "surveys": _count(db, "SELECT COUNT(*) FROM surveys"),
            "pending_requests": _count(
                db, "SELECT COUNT(*) FROM cleaner_requests WHERE status = 'pending'"
            ),
        }
        return render_template("home.html", stats=stats)

    @app.get("/map")
    def env_map():
        return render_template("map.html")

    @app.get("/eco")
    def eco_impact():
        return render_template("eco.html")

    @app.get("/ranger")
    def ranger():
        db = get_db()
        pending = db.execute(
            "SELECT r.id, r.note, r.created_at, r.data_source, c.name AS campsite "
            "FROM cleaner_requests r JOIN campsites c ON c.id = r.campsite_id "
            "WHERE r.status = 'pending' ORDER BY r.created_at DESC, r.id DESC"
        ).fetchall()
        surveys = db.execute(
            "SELECT id, location_name, latitude, longitude, noise_db, noise_source, "
            "temperature_c, env_source, created_at "
            "FROM surveys ORDER BY created_at DESC, id DESC LIMIT 20"
        ).fetchall()
        reports = db.execute(
            "SELECT s.id, s.stage, s.cleanup_pct, s.created_at, c.name AS campsite "
            "FROM clean_sessions s JOIN campsites c ON c.id = s.campsite_id "
            "ORDER BY s.id DESC LIMIT 20"
        ).fetchall()
        return render_template(
            "ranger.html", pending=pending, surveys=surveys, reports=reports, stage_labels=STAGE_LABELS
        )
