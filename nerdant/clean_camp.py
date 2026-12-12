"""Clean Camp: campsite check-in, before/after photo scans, review, pass or cleaner request.

Every step is a plain form post that redirects back to the session page, so a
reload on a phone never loses your place. Only photo upload and tap-to-mark use
JavaScript (static/js/clean_camp.js); both also work as normal form posts.
"""
import json
import os
import secrets
from collections import Counter

from flask import (
    abort, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for,
)

from .cleanup import (
    CATEGORIES, MAX_PHOTOS_PER_SCAN, STAGE_LABELS, category_label, cleanup_percentage,
)
from .db import get_db

IMAGE_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
MARK_SIZE = 0.08  # a tapped mark is a small square, as a fraction of the photo

# action -> (stages it may start from, stage it leads to)
ACTIONS = {
    "finish_initial": (("initial_scan",), "cleaning"),
    "start_final": (("cleaning",), "final_scan"),
    "finish_final": (("final_scan",), "result"),
    "scan_again": (("result", "cleaner_requested"), "final_scan"),
}
REQUEST_NEXT = {
    "pending": {"accepted", "cancelled"},
    "accepted": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def sniff_image(data):
    """File extension if the bytes look like a JPEG, PNG or WebP, else None."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _wants_json():
    return request.headers.get("Accept", "").startswith("application/json")


def _fail(message, back, status=400):
    if _wants_json():
        return jsonify(ok=False, error=message), status
    flash(message, "error")
    return redirect(back, code=303)


def _session_url(sid):
    return url_for("clean_camp_session", sid=sid)


# ---------- database helpers ----------

def _load_session(db, sid):
    row = db.execute(
        "SELECT s.*, c.name AS campsite, c.latitude, c.longitude "
        "FROM clean_sessions s JOIN campsites c ON c.id = s.campsite_id WHERE s.id = ?",
        (sid,),
    ).fetchone()
    if row is None:
        abort(404)
    return row


def _scans(db, sid):
    return db.execute("SELECT * FROM scans WHERE session_id = ? ORDER BY id", (sid,)).fetchall()


def _current_scan(db, sid):
    return db.execute("SELECT * FROM scans WHERE session_id = ? ORDER BY id DESC LIMIT 1", (sid,)).fetchone()


def _new_scan(db, session, kind):
    cursor = db.execute(
        "INSERT INTO scans (campsite_id, session_id, kind) VALUES (?, ?, ?)",
        (session["campsite_id"], session["id"], kind),
    )
    return cursor.lastrowid


def _start_session(db, campsite_id):
    sid = db.execute("INSERT INTO clean_sessions (campsite_id) VALUES (?)", (campsite_id,)).lastrowid
    _new_scan(db, {"id": sid, "campsite_id": campsite_id}, "initial")
    db.commit()
    return sid


def _total(db, scan_id):
    return db.execute(
        "SELECT COUNT(*) FROM detections WHERE scan_id = ? AND is_rejected = 0", (scan_id,)
    ).fetchone()[0]


def summarise(db, sid):
    """Before/after numbers for a session. Rejected detections never count."""
    scans = _scans(db, sid)
    initial = next((s for s in scans if s["kind"] == "initial"), None)
    finals = [s for s in scans if s["kind"] == "final"]
    final = finals[-1] if finals else None
    result = {"initial": initial, "final": final, "initial_total": None, "remaining_total": None,
              "pct": None, "passed": False, "threshold": current_app.config["CLEAN_THRESHOLD"]}
    if initial is not None:
        result["initial_total"] = _total(db, initial["id"])
    if final is not None:
        result["remaining_total"] = _total(db, final["id"])
        result["pct"] = cleanup_percentage(result["initial_total"] or 0, result["remaining_total"])
        result["passed"] = result["pct"] >= result["threshold"]
    return result


def scan_view(db, scan):
    """A scan with its photos and detections, ready for the templates."""
    detections = []
    for row in db.execute("SELECT * FROM detections WHERE scan_id = ? ORDER BY id", (scan["id"],)):
        d = dict(row)
        d["box"] = json.loads(row["bbox"]) if row["bbox"] else [0, 0, 0, 0]
        d["label"] = category_label(row["category"])
        d["by"] = "Marked by you" if row["is_manual_correction"] else f"AI {round((row['confidence'] or 0) * 100)}%"
        detections.append(d)
    accepted = Counter(d["label"] for d in detections if not d["is_rejected"])
    return {
        "scan": scan,
        "images": [
            {"index": i, "detections": [d for d in detections if d["image_index"] == i]}
            for i in range(scan["image_count"])
        ],
        "total": sum(accepted.values()),
        "rejected": sum(1 for d in detections if d["is_rejected"]),
        "by_category": sorted(accepted.items()),
    }


def _refresh_percentage(db, sid):
    """Keep the stored cleanup % in step with reviewed detections (result stages only)."""
    stage = db.execute("SELECT stage FROM clean_sessions WHERE id = ?", (sid,)).fetchone()[0]
    if stage in ("result", "cleaner_requested"):
        db.execute("UPDATE clean_sessions SET cleanup_pct = ? WHERE id = ?", (summarise(db, sid)["pct"], sid))


def request_for_session(db, sid):
    return db.execute(
        "SELECT * FROM cleaner_requests WHERE final_scan_id IN "
        "(SELECT id FROM scans WHERE session_id = ?) ORDER BY id DESC LIMIT 1",
        (sid,),
    ).fetchone()


def _report_context(db, sid):
    session = _load_session(db, sid)
    summary = summarise(db, sid)
    finals = [s for s in _scans(db, sid) if s["kind"] == "final"]
    return {
        "s": session,
        "summary": summary,
        "stage_label": STAGE_LABELS[session["stage"]],
        "initial_view": scan_view(db, summary["initial"]) if summary["initial"] else None,
        "final_view": scan_view(db, summary["final"]) if summary["final"] else None,
        "earlier_finals": max(0, len(finals) - 1),
        "cleaner_request": request_for_session(db, sid),
        "categories": CATEGORIES,
    }


# ---------- routes ----------

def register_clean_camp(app):
    app.jinja_env.globals["CATEGORIES"] = CATEGORIES  # macros in _report.html need it

    @app.get("/clean-camp")
    def clean_camp():
        db = get_db()
        campsites = db.execute("SELECT * FROM campsites ORDER BY name").fetchall()
        recent = db.execute(
            "SELECT s.id, s.stage, s.cleanup_pct, c.name AS campsite FROM clean_sessions s "
            "JOIN campsites c ON c.id = s.campsite_id ORDER BY s.id DESC LIMIT 5"
        ).fetchall()
        return render_template(
            "clean_camp.html", campsites=campsites, recent=recent, stage_labels=STAGE_LABELS,
            detector=app.extensions["detector"],
        )

    @app.post("/clean-camp/campsites")
    def register_campsite():
        back = url_for("clean_camp")
        name = (request.form.get("name") or "").strip()
        lat_text = (request.form.get("latitude") or "").strip()
        lon_text = (request.form.get("longitude") or "").strip()
        if not name:
            return _fail("Campsite name is required.", back)
        if len(name) > 80:
            return _fail("Campsite name must be 80 characters or fewer.", back)
        lat = lon = None
        if lat_text or lon_text:
            if not (lat_text and lon_text):
                return _fail("Give both latitude and longitude, or neither.", back)
            try:
                lat, lon = float(lat_text), float(lon_text)
            except ValueError:
                return _fail("Latitude and longitude must be numbers.", back)
            if not -90 <= lat <= 90:
                return _fail("Latitude must be between -90 and 90.", back)
            if not -180 <= lon <= 180:
                return _fail("Longitude must be between -180 and 180.", back)
        source = "phone" if lat is not None and request.form.get("from_gps") == "1" else "manual"
        db = get_db()
        campsite_id = db.execute(
            "INSERT INTO campsites (name, latitude, longitude, data_source) VALUES (?, ?, ?, ?)",
            (name, lat, lon, source),
        ).lastrowid
        return redirect(_session_url(_start_session(db, campsite_id)), code=303)

    @app.post("/clean-camp/sessions")
    def start_session():
        db = get_db()
        try:
            campsite_id = int(request.form.get("campsite_id", ""))
        except ValueError:
            abort(400)
        if db.execute("SELECT 1 FROM campsites WHERE id = ?", (campsite_id,)).fetchone() is None:
            abort(404)
        return redirect(_session_url(_start_session(db, campsite_id)), code=303)

    @app.get("/clean-camp/session/<int:sid>")
    def clean_camp_session(sid):
        return render_template(
            "session.html", detector=app.extensions["detector"], **_report_context(get_db(), sid)
        )

    @app.post("/clean-camp/session/<int:sid>/photos")
    def upload_photos(sid):
        db = get_db()
        session = _load_session(db, sid)
        back = _session_url(sid)
        if session["stage"] not in ("initial_scan", "final_scan"):
            return _fail("Photos can only be added during a scan.", back, 409)
        files = [f for f in request.files.getlist("photos") if f and f.filename]
        if not files:
            return _fail("Choose at least one photo.", back)
        staged = []
        for f in files:
            data = f.read()
            ext = sniff_image(data)
            if ext is None:
                return _fail(f"{os.path.basename(f.filename)} is not a JPEG, PNG or WebP image.", back)
            staged.append((data, ext))

        # Reserve the photo numbers under a write lock, so two uploads at once
        # can never be given the same number. Slow work happens after the lock.
        db.execute("BEGIN IMMEDIATE")
        scan = _current_scan(db, sid)
        if scan["image_count"] + len(staged) > MAX_PHOTOS_PER_SCAN:
            db.rollback()
            return _fail(f"A scan can hold at most {MAX_PHOTOS_PER_SCAN} photos.", back)
        db.execute("UPDATE scans SET image_count = image_count + ? WHERE id = ?", (len(staged), scan["id"]))
        db.commit()

        folder = os.path.join(current_app.config["UPLOAD_DIR"], str(scan["id"]))
        os.makedirs(folder, exist_ok=True)
        detector = app.extensions["detector"]
        unanalysed = 0
        for offset, (data, ext) in enumerate(staged):
            index = scan["image_count"] + offset
            path = os.path.join(folder, f"{index}.{ext}")
            with open(path, "wb") as out:
                out.write(data)
            try:
                found = detector.detect(path)
            except Exception:
                current_app.logger.exception("Detection failed for %s", path)
                found, unanalysed = [], unanalysed + 1
            for d in found:
                db.execute(
                    "INSERT INTO detections (scan_id, image_index, category, confidence, bbox, data_source) "
                    "VALUES (?, ?, ?, ?, ?, 'phone')",
                    (scan["id"], index, d.category, d.confidence, json.dumps([round(v, 4) for v in d.box])),
                )
        db.commit()

        if _wants_json():
            body = {"ok": True, "added": len(staged)}
            if unanalysed:
                body["unanalysed"] = unanalysed
            return jsonify(body)
        if unanalysed:
            flash(f"{unanalysed} photo(s) could not be analysed. You can mark litter on them yourself.", "warning")
        return redirect(back, code=303)

    @app.post("/clean-camp/session/<int:sid>/advance")
    def advance(sid):
        db = get_db()
        session = _load_session(db, sid)
        back = _session_url(sid)
        action = request.form.get("action")
        if action not in ACTIONS:
            abort(400)
        allowed, target = ACTIONS[action]
        if session["stage"] not in allowed:
            return _fail("That step is not available right now.", back)
        if action.startswith("finish") and _current_scan(db, sid)["image_count"] < 1:
            return _fail("Add at least one photo first.", back)
        if action in ("start_final", "scan_again"):
            _new_scan(db, session, "final")
            db.execute("UPDATE clean_sessions SET cleanup_pct = NULL WHERE id = ?", (sid,))
        db.execute("UPDATE clean_sessions SET stage = ? WHERE id = ?", (target, sid))
        if action == "finish_final":
            db.execute("UPDATE clean_sessions SET cleanup_pct = ? WHERE id = ?", (summarise(db, sid)["pct"], sid))
        db.commit()
        return redirect(back, code=303)

    @app.post("/clean-camp/session/<int:sid>/certificate")
    def issue_certificate(sid):
        db = get_db()
        session = _load_session(db, sid)
        back = _session_url(sid)
        if session["stage"] == "passed":
            return redirect(url_for("certificate", code=session["certificate_code"]), code=303)
        if session["stage"] != "result":
            return _fail("Finish the final scan first.", back)
        summary = summarise(db, sid)
        if not summary["passed"]:
            return _fail(
                f"Cleanup is {summary['pct']:.0f}%, below the pass mark of {summary['threshold']:.0f}%.", back
            )
        code = "CC-" + secrets.token_hex(4).upper()
        db.execute(
            "UPDATE clean_sessions SET stage = 'passed', certificate_code = ?, cleanup_pct = ?, "
            "completed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
            (code, summary["pct"], sid),
        )
        db.commit()
        return redirect(url_for("certificate", code=code), code=303)

    @app.post("/clean-camp/session/<int:sid>/cleaner-request")
    def cleaner_request(sid):
        db = get_db()
        session = _load_session(db, sid)
        back = _session_url(sid)
        if session["stage"] == "cleaner_requested":
            flash("A cleaner has already been requested for this visit.", "info")
            return redirect(back, code=303)
        if session["stage"] != "result":
            return _fail("You can request a cleaner after finishing the final scan, if litter remains.", back)
        summary = summarise(db, sid)
        note = (request.form.get("note") or "").strip()[:500]
        db.execute(
            "INSERT INTO cleaner_requests (campsite_id, initial_scan_id, final_scan_id, note) VALUES (?, ?, ?, ?)",
            (session["campsite_id"], summary["initial"]["id"], summary["final"]["id"], note or None),
        )
        db.execute("UPDATE clean_sessions SET stage = 'cleaner_requested' WHERE id = ?", (sid,))
        db.commit()
        return redirect(back, code=303)

    def _editable_scan(db, scan_id):
        scan = db.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        if scan is None or scan["session_id"] is None:
            abort(404)
        return scan, _load_session(db, scan["session_id"])

    @app.post("/clean-camp/detections/<int:did>/reject")
    def reject_detection(did):
        db = get_db()
        detection = db.execute("SELECT * FROM detections WHERE id = ?", (did,)).fetchone()
        if detection is None:
            abort(404)
        _scan, session = _editable_scan(db, detection["scan_id"])
        flag = request.form.get("rejected")
        if flag not in ("0", "1"):
            abort(400)
        back = _session_url(session["id"])
        if session["stage"] == "passed":
            return _fail("This report is locked because the certificate was issued.", back, 409)
        db.execute("UPDATE detections SET is_rejected = ? WHERE id = ?", (int(flag), did))
        _refresh_percentage(db, session["id"])
        db.commit()
        return jsonify(ok=True) if _wants_json() else redirect(back, code=303)

    @app.post("/clean-camp/scans/<int:scan_id>/detections")
    def add_detection(scan_id):
        db = get_db()
        scan, session = _editable_scan(db, scan_id)
        try:
            index = int(request.form["image_index"])
            x, y = float(request.form["x"]), float(request.form["y"])
        except (KeyError, ValueError):
            abort(400)
        category = request.form.get("category")
        if category not in CATEGORIES or not (0 <= x <= 1 and 0 <= y <= 1) or not 0 <= index < scan["image_count"]:
            abort(400)
        back = _session_url(session["id"])
        if session["stage"] == "passed":
            return _fail("This report is locked because the certificate was issued.", back, 409)
        half = MARK_SIZE / 2
        box = [round(min(max(x - half, 0), 1 - MARK_SIZE), 4), round(min(max(y - half, 0), 1 - MARK_SIZE), 4),
               MARK_SIZE, MARK_SIZE]
        db.execute(
            "INSERT INTO detections (scan_id, image_index, category, bbox, is_manual_correction, data_source) "
            "VALUES (?, ?, ?, ?, 1, 'manual')",
            (scan_id, index, category, json.dumps(box)),
        )
        _refresh_percentage(db, session["id"])
        db.commit()
        return jsonify(ok=True) if _wants_json() else redirect(back, code=303)

    @app.get("/clean-camp/photos/<int:scan_id>/<int:index>")
    def photo(scan_id, index):
        folder = os.path.abspath(os.path.join(current_app.config["UPLOAD_DIR"], str(scan_id)))
        for ext, mime in IMAGE_TYPES.items():
            path = os.path.join(folder, f"{index}.{ext}")
            if os.path.exists(path):
                return send_file(path, mimetype=mime, max_age=86400)
        abort(404)

    @app.get("/certificate/<code>")
    def certificate(code):
        db = get_db()
        row = db.execute("SELECT id FROM clean_sessions WHERE certificate_code = ?", (code,)).fetchone()
        if row is None:
            abort(404)
        return render_template("certificate.html", code=code, **_report_context(db, row["id"]))

    # ----- Ranger Mode (read-only reports and cleaner-request handling) -----

    @app.get("/ranger/sessions/<int:sid>")
    def ranger_session(sid):
        return render_template("ranger_report.html", **_report_context(get_db(), sid))

    @app.get("/ranger/requests/<int:rid>")
    def ranger_request(rid):
        db = get_db()
        req = db.execute(
            "SELECT r.*, c.name AS campsite, c.latitude, c.longitude "
            "FROM cleaner_requests r JOIN campsites c ON c.id = r.campsite_id WHERE r.id = ?",
            (rid,),
        ).fetchone()
        if req is None:
            abort(404)
        views = {}
        for key in ("initial_scan_id", "final_scan_id"):
            if req[key]:
                scan = db.execute("SELECT * FROM scans WHERE id = ?", (req[key],)).fetchone()
                views[key] = scan_view(db, scan)
        anchor = views.get("final_scan_id") or views.get("initial_scan_id")
        session_id = anchor["scan"]["session_id"] if anchor else None
        return render_template(
            "ranger_request.html", r=req, initial_view=views.get("initial_scan_id"),
            final_view=views.get("final_scan_id"), session_id=session_id,
            next_statuses=sorted(REQUEST_NEXT[req["status"]]),
        )

    @app.post("/ranger/requests/<int:rid>/status")
    def ranger_request_status(rid):
        db = get_db()
        req = db.execute("SELECT * FROM cleaner_requests WHERE id = ?", (rid,)).fetchone()
        if req is None:
            abort(404)
        new = request.form.get("status")
        if new not in REQUEST_NEXT:
            abort(400)
        back = url_for("ranger_request", rid=rid)
        if new not in REQUEST_NEXT[req["status"]]:
            flash(f"A request cannot change from {req['status']} to {new}.", "error")
            return redirect(back, code=303)
        db.execute(
            "UPDATE cleaner_requests SET status = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
            (new, rid),
        )
        db.commit()
        return redirect(back, code=303)
