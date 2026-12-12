import io
import json
import os
import re

import pytest

from nerdant import create_app
from nerdant.detector import Detection, ManualDetector

BOTTLE = Detection("plastic_bottle", 0.9, (0.10, 0.20, 0.10, 0.10))
CAN = Detection("can", 0.8, (0.50, 0.50, 0.05, 0.05))
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 16


# ---------- helpers ----------

def start(client, db, name="Dune A"):
    db.execute("INSERT INTO campsites (name) VALUES (?)", (name,))
    db.commit()
    cid = db.execute("SELECT MAX(id) FROM campsites").fetchone()[0]
    r = client.post("/clean-camp/sessions", data={"campsite_id": cid})
    assert r.status_code == 303
    return int(r.headers["Location"].rstrip("/").rsplit("/", 1)[1])


def upload(client, sid, jpeg, n=1, json_mode=False, **kw):
    headers = {"Accept": "application/json"} if json_mode else {}
    files = [(io.BytesIO(jpeg), f"p{i}.jpg") for i in range(n)]
    return client.post(f"/clean-camp/session/{sid}/photos", data={"photos": files}, headers=headers, **kw)


def advance(client, sid, action, **kw):
    return client.post(f"/clean-camp/session/{sid}/advance", data={"action": action}, **kw)


def stage(db, sid):
    return db.execute("SELECT stage FROM clean_sessions WHERE id = ?", (sid,)).fetchone()[0]


def run_to_result(client, db, jpeg, detector, initial_n, final_n):
    sid = start(client, db)
    detector.results = [BOTTLE] * initial_n
    upload(client, sid, jpeg)
    advance(client, sid, "finish_initial")
    advance(client, sid, "start_final")
    detector.results = [BOTTLE] * final_n
    upload(client, sid, jpeg)
    advance(client, sid, "finish_final")
    assert stage(db, sid) == "result"
    return sid


def numbers(html):
    return {
        k: float(re.search(rf'data-result="{k}">\s*([\d.]+)\s*<', html).group(1))
        for k in ("initial", "remaining", "percent")
    }


# ---------- campsite selection and registration ----------

def test_page_lists_campsites_and_says_ai_is_on(client, db):
    db.execute("INSERT INTO campsites (name) VALUES ('Dune A')")
    db.commit()
    html = client.get("/clean-camp").get_data(as_text=True)
    assert "Dune A" in html
    assert "AI detection is on" in html


def test_page_explains_manual_mode_when_no_model_is_installed(tmp_path):
    app = create_app(db_path=str(tmp_path / "m.db"), detector=ManualDetector())
    html = app.test_client().get("/clean-camp").get_data(as_text=True)
    assert "AI detection is off" in html
    assert "mark litter yourself" in html


def test_register_campsite_creates_campsite_session_and_initial_scan(client, db):
    r = client.post(
        "/clean-camp/campsites",
        data={"name": "Dune B", "latitude": "23.13", "longitude": "53.77", "from_gps": "1"},
    )
    assert r.status_code == 303
    camp = db.execute("SELECT * FROM campsites").fetchone()
    assert (camp["name"], camp["data_source"], camp["latitude"]) == ("Dune B", "phone", 23.13)
    sess = db.execute("SELECT * FROM clean_sessions").fetchone()
    assert sess["stage"] == "initial_scan" and sess["campsite_id"] == camp["id"]
    assert r.headers["Location"].endswith(f"/clean-camp/session/{sess['id']}")
    scan = db.execute("SELECT * FROM scans").fetchone()
    assert (scan["kind"], scan["session_id"]) == ("initial", sess["id"])


def test_campsite_without_coordinates_is_manual(client, db):
    client.post("/clean-camp/campsites", data={"name": "Dune C"})
    camp = db.execute("SELECT * FROM campsites").fetchone()
    assert (camp["data_source"], camp["latitude"], camp["longitude"]) == ("manual", None, None)


@pytest.mark.parametrize(
    "data,message",
    [
        ({"name": "  "}, "Campsite name is required"),
        ({"name": "X", "latitude": "abc", "longitude": "1"}, "must be numbers"),
        ({"name": "X", "latitude": "120", "longitude": "1"}, "Latitude must be between"),
        ({"name": "X", "latitude": "1", "longitude": "200"}, "Longitude must be between"),
        ({"name": "X", "latitude": "1"}, "both latitude and longitude"),
    ],
)
def test_register_campsite_validation(client, db, data, message):
    r = client.post("/clean-camp/campsites", data=data, follow_redirects=True)
    assert message in r.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) FROM campsites").fetchone()[0] == 0


def test_start_session_for_unknown_campsite_is_404(client):
    assert client.post("/clean-camp/sessions", data={"campsite_id": 999}).status_code == 404


def test_unknown_session_page_is_404(client):
    assert client.get("/clean-camp/session/999").status_code == 404


# ---------- uploading photos ----------

def test_upload_saves_photos_runs_detector_and_stores_detections(client, db, detector, jpeg, app):
    sid = start(client, db)
    detector.results = [BOTTLE, CAN]
    assert upload(client, sid, jpeg, n=2).status_code == 303
    scan = db.execute("SELECT * FROM scans").fetchone()
    assert scan["image_count"] == 2 and detector.calls == 2
    rows = db.execute("SELECT * FROM detections ORDER BY id").fetchall()
    assert [r["image_index"] for r in rows] == [0, 0, 1, 1]
    first = rows[0]
    assert (first["category"], first["data_source"], first["is_manual_correction"]) == ("plastic_bottle", "phone", 0)
    assert first["confidence"] == pytest.approx(0.9)
    assert json.loads(first["bbox"]) == [0.1, 0.2, 0.1, 0.1]
    for i in (0, 1):
        assert os.path.exists(os.path.join(app.config["UPLOAD_DIR"], str(scan["id"]), f"{i}.jpg"))


def test_upload_json_mode(client, db, jpeg):
    sid = start(client, db)
    ok = upload(client, sid, jpeg, json_mode=True)
    assert ok.status_code == 200 and ok.get_json() == {"ok": True, "added": 1}
    url = f"/clean-camp/session/{sid}/photos"
    bad = client.post(url, data={"photos": [(io.BytesIO(b"hello"), "a.jpg")]}, headers={"Accept": "application/json"})
    assert bad.status_code == 400 and bad.get_json()["ok"] is False


def test_upload_requires_at_least_one_photo(client, db):
    sid = start(client, db)
    r = client.post(f"/clean-camp/session/{sid}/photos", data={}, follow_redirects=True)
    assert "Choose at least one photo" in r.get_data(as_text=True)


def test_upload_rejects_files_that_are_not_images(client, db):
    sid = start(client, db)
    r = client.post(
        f"/clean-camp/session/{sid}/photos",
        data={"photos": [(io.BytesIO(b"<html>nope</html>"), "evil.jpg")]},
        follow_redirects=True,
    )
    assert "is not a JPEG, PNG or WebP image" in r.get_data(as_text=True)
    assert db.execute("SELECT image_count FROM scans").fetchone()[0] == 0


def test_a_scan_holds_at_most_twelve_photos(client, db, jpeg):
    sid = start(client, db)
    assert upload(client, sid, jpeg, n=12).status_code == 303
    r = upload(client, sid, jpeg, n=1, follow_redirects=True)
    assert "at most 12 photos" in r.get_data(as_text=True)
    assert upload(client, sid, jpeg, n=13, json_mode=True).status_code == 400
    assert db.execute("SELECT image_count FROM scans").fetchone()[0] == 12


def test_upload_is_only_allowed_while_scanning(client, db, jpeg):
    sid = start(client, db)
    upload(client, sid, jpeg)
    advance(client, sid, "finish_initial")
    assert upload(client, sid, jpeg, json_mode=True).status_code == 409


def test_oversized_upload_is_refused(app, client, db, jpeg):
    sid = start(client, db)
    app.config["MAX_CONTENT_LENGTH"] = 100
    assert upload(client, sid, jpeg + b"x" * 500).status_code == 413


def test_detector_failure_keeps_the_photo_and_warns(client, db, detector, jpeg):
    sid = start(client, db)
    detector.error = RuntimeError("boom")
    r = upload(client, sid, jpeg, follow_redirects=True)
    assert "could not be analysed" in r.get_data(as_text=True)
    assert db.execute("SELECT image_count FROM scans").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM detections").fetchone()[0] == 0


@pytest.mark.parametrize("data,ext,mime", [(None, "jpg", "image/jpeg"), (PNG, "png", "image/png"), (WEBP, "webp", "image/webp")])
def test_photos_are_served_with_the_right_type(client, db, app, jpeg, data, ext, mime):
    data = data or jpeg
    sid = start(client, db)
    client.post(f"/clean-camp/session/{sid}/photos", data={"photos": [(io.BytesIO(data), f"x.{ext}")]})
    scan_id = db.execute("SELECT id FROM scans").fetchone()[0]
    r = client.get(f"/clean-camp/photos/{scan_id}/0")
    assert r.status_code == 200 and r.mimetype == mime and r.data == data
    assert client.get(f"/clean-camp/photos/{scan_id}/1").status_code == 404
    assert client.get("/clean-camp/photos/999/0").status_code == 404


# ---------- the stage sequence ----------

def test_finishing_a_scan_needs_a_photo(client, db, jpeg):
    sid = start(client, db)
    r = advance(client, sid, "finish_initial", follow_redirects=True)
    assert "Add at least one photo first" in r.get_data(as_text=True)
    assert stage(db, sid) == "initial_scan"
    upload(client, sid, jpeg)
    advance(client, sid, "finish_initial")
    assert stage(db, sid) == "cleaning"


def test_unknown_or_out_of_order_actions_do_nothing(client, db):
    sid = start(client, db)
    assert advance(client, sid, "nonsense").status_code == 400
    advance(client, sid, "start_final")
    assert stage(db, sid) == "initial_scan"


def test_final_photos_go_to_a_new_final_scan(client, db, jpeg):
    sid = start(client, db)
    upload(client, sid, jpeg)
    advance(client, sid, "finish_initial")
    advance(client, sid, "start_final")
    upload(client, sid, jpeg, n=2)
    scans = [(r["kind"], r["image_count"]) for r in db.execute("SELECT * FROM scans ORDER BY id")]
    assert scans == [("initial", 1), ("final", 2)]


# ---------- review: reject and add detections ----------

def first_detection(db):
    return db.execute("SELECT * FROM detections ORDER BY id").fetchone()


def test_reject_and_restore_a_detection_changes_the_count(client, db, detector, jpeg):
    sid = start(client, db)
    detector.results = [BOTTLE, CAN]
    upload(client, sid, jpeg)
    did = first_detection(db)["id"]
    r = client.post(f"/clean-camp/detections/{did}/reject", data={"rejected": "1"})
    assert r.status_code == 303 and r.headers["Location"].endswith(f"/clean-camp/session/{sid}")
    assert first_detection(db)["is_rejected"] == 1
    html = client.get(f"/clean-camp/session/{sid}").get_data(as_text=True)
    assert re.search(r'data-scan-total="\d+">\s*1\s*<', html)
    client.post(f"/clean-camp/detections/{did}/reject", data={"rejected": "0"})
    assert first_detection(db)["is_rejected"] == 0


def test_manual_detection_is_stored_as_a_manual_correction(client, db, jpeg):
    sid = start(client, db)
    upload(client, sid, jpeg)
    scan_id = db.execute("SELECT id FROM scans").fetchone()[0]
    r = client.post(f"/clean-camp/scans/{scan_id}/detections", data={"image_index": "0", "category": "can", "x": "0.5", "y": "0.5"})
    assert r.status_code == 303
    row = first_detection(db)
    assert (row["data_source"], row["is_manual_correction"], row["category"]) == ("manual", 1, "can")
    assert tuple(json.loads(row["bbox"])) == pytest.approx((0.46, 0.46, 0.08, 0.08))


def test_manual_marks_near_the_edge_stay_inside_the_photo(client, db, jpeg):
    sid = start(client, db)
    upload(client, sid, jpeg)
    scan_id = db.execute("SELECT id FROM scans").fetchone()[0]
    client.post(f"/clean-camp/scans/{scan_id}/detections", data={"image_index": "0", "category": "can", "x": "0", "y": "1"})
    assert tuple(json.loads(first_detection(db)["bbox"])) == pytest.approx((0.0, 0.92, 0.08, 0.08))


@pytest.mark.parametrize(
    "data",
    [
        {"image_index": "0", "category": "gold", "x": "0.5", "y": "0.5"},
        {"image_index": "0", "category": "can", "x": "1.5", "y": "0.5"},
        {"image_index": "0", "category": "can", "x": "abc", "y": "0.5"},
        {"image_index": "5", "category": "can", "x": "0.5", "y": "0.5"},
    ],
)
def test_invalid_manual_detections_are_refused(client, db, jpeg, data):
    sid = start(client, db)
    upload(client, sid, jpeg)
    scan_id = db.execute("SELECT id FROM scans").fetchone()[0]
    assert client.post(f"/clean-camp/scans/{scan_id}/detections", data=data).status_code == 400
    assert db.execute("SELECT COUNT(*) FROM detections").fetchone()[0] == 0


# ---------- result, pass mark, certificate ----------

def test_result_counts_only_accepted_detections(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=4, final_n=1)
    html = client.get(f"/clean-camp/session/{sid}").get_data(as_text=True)
    assert numbers(html) == {"initial": 4, "remaining": 1, "percent": 75}
    last = db.execute("SELECT id FROM detections ORDER BY id DESC").fetchone()[0]
    client.post(f"/clean-camp/detections/{last}/reject", data={"rejected": "1"})
    html = client.get(f"/clean-camp/session/{sid}").get_data(as_text=True)
    assert numbers(html) == {"initial": 4, "remaining": 0, "percent": 100}


def test_certificate_is_issued_when_the_pass_mark_is_reached(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=4, final_n=0)
    assert client.post(f"/clean-camp/session/{sid}/certificate").status_code == 303
    code = db.execute("SELECT certificate_code FROM clean_sessions").fetchone()[0]
    assert re.fullmatch(r"CC-[0-9A-F]{8}", code) and stage(db, sid) == "passed"
    page = client.get(f"/certificate/{code}").get_data(as_text=True)
    assert code in page and "Dune A" in page and "100%" in page and "AI-assisted" in page
    client.post(f"/clean-camp/session/{sid}/certificate")
    assert db.execute("SELECT certificate_code FROM clean_sessions").fetchone()[0] == code


def test_certificate_is_refused_below_the_pass_mark(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=4, final_n=1)
    r = client.post(f"/clean-camp/session/{sid}/certificate", follow_redirects=True)
    assert "below the pass mark" in r.get_data(as_text=True)
    assert db.execute("SELECT certificate_code FROM clean_sessions").fetchone()[0] is None
    assert stage(db, sid) == "result"


def test_pass_mark_is_configurable(app, client, db, detector, jpeg):
    app.config["CLEAN_THRESHOLD"] = 70
    sid = run_to_result(client, db, jpeg, detector, initial_n=4, final_n=1)
    client.post(f"/clean-camp/session/{sid}/certificate")
    assert stage(db, sid) == "passed"


def test_an_already_clean_campsite_can_pass(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=0, final_n=0)
    client.post(f"/clean-camp/session/{sid}/certificate")
    assert stage(db, sid) == "passed"


def test_unknown_certificate_is_404(client):
    assert client.get("/certificate/CC-00000000").status_code == 404


def test_a_passed_session_is_locked(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=1, final_n=0)
    client.post(f"/clean-camp/session/{sid}/certificate")
    did = first_detection(db)["id"]
    client.post(f"/clean-camp/detections/{did}/reject", data={"rejected": "1"})
    assert first_detection(db)["is_rejected"] == 0
    assert upload(client, sid, jpeg, json_mode=True).status_code == 409
    html = client.get(f"/clean-camp/session/{sid}").get_data(as_text=True)
    assert 'name="photos"' not in html and "Not litter" not in html


# ---------- cleaner requests ----------

def test_cleaner_request_is_stored_once_and_moves_the_stage(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=4, final_n=2)
    note = "Two bags behind the tent"
    assert client.post(f"/clean-camp/session/{sid}/cleaner-request", data={"note": note}).status_code == 303
    client.post(f"/clean-camp/session/{sid}/cleaner-request", data={"note": note})
    rows = db.execute("SELECT * FROM cleaner_requests").fetchall()
    assert len(rows) == 1
    row = rows[0]
    assert (row["status"], row["note"], row["data_source"]) == ("pending", note, "manual")
    initial_id = db.execute("SELECT id FROM scans WHERE kind='initial'").fetchone()[0]
    final_id = db.execute("SELECT MAX(id) FROM scans WHERE kind='final'").fetchone()[0]
    assert (row["initial_scan_id"], row["final_scan_id"]) == (initial_id, final_id)
    assert stage(db, sid) == "cleaner_requested"
    html = client.get(f"/clean-camp/session/{sid}").get_data(as_text=True)
    assert 'data-request-status="pending"' in html


def test_cleaner_request_needs_a_finished_final_scan(client, db, jpeg):
    sid = start(client, db)
    upload(client, sid, jpeg)
    client.post(f"/clean-camp/session/{sid}/cleaner-request", data={"note": "x"})
    assert db.execute("SELECT COUNT(*) FROM cleaner_requests").fetchone()[0] == 0


def test_no_cleaner_request_after_passing(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=2, final_n=0)
    client.post(f"/clean-camp/session/{sid}/certificate")
    client.post(f"/clean-camp/session/{sid}/cleaner-request", data={"note": "x"})
    assert db.execute("SELECT COUNT(*) FROM cleaner_requests").fetchone()[0] == 0


def test_scan_again_starts_a_new_final_scan(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=4, final_n=2)
    client.post(f"/clean-camp/session/{sid}/cleaner-request", data={"note": "x"})
    advance(client, sid, "scan_again")
    assert stage(db, sid) == "final_scan"
    assert db.execute("SELECT COUNT(*) FROM scans WHERE kind='final'").fetchone()[0] == 2


# ---------- what each stage shows ----------

def test_each_stage_shows_its_own_controls(client, db, jpeg):
    sid = start(client, db)
    page = lambda: client.get(f"/clean-camp/session/{sid}").get_data(as_text=True)  # noqa: E731
    assert "Finish initial scan" in page() and 'name="photos"' in page()
    upload(client, sid, jpeg)
    advance(client, sid, "finish_initial")
    assert "Start final scan" in page() and 'name="photos"' not in page()
    advance(client, sid, "start_final")
    assert "Finish final scan" in page() and 'name="photos"' in page()


def test_detection_boxes_are_drawn_as_percentages(client, db, detector, jpeg):
    sid = start(client, db)
    detector.results = [BOTTLE]
    upload(client, sid, jpeg)
    html = client.get(f"/clean-camp/session/{sid}").get_data(as_text=True)
    assert "left: 10.0%" in html and "top: 20.0%" in html


def test_stylesheet_and_script_are_served(client):
    assert client.get("/static/js/clean_camp.js").status_code == 200


# ---------- found in code review ----------

def test_photo_numbers_continue_across_uploads_without_overwriting(client, db, app, jpeg):
    sid = start(client, db)
    upload(client, sid, jpeg, n=1)
    upload(client, sid, jpeg, n=2)
    scan = db.execute("SELECT id, image_count FROM scans").fetchone()
    assert scan["image_count"] == 3
    for i in range(3):
        assert os.path.exists(os.path.join(app.config["UPLOAD_DIR"], str(scan["id"]), f"{i}.jpg"))


def test_campsite_name_has_a_length_limit(client, db):
    r = client.post("/clean-camp/campsites", data={"name": "x" * 81}, follow_redirects=True)
    assert "80 characters or fewer" in r.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) FROM campsites").fetchone()[0] == 0


def test_filenames_in_error_messages_are_escaped(client, db):
    sid = start(client, db)
    r = client.post(
        f"/clean-camp/session/{sid}/photos",
        data={"photos": [(io.BytesIO(b"nope"), "<b onmouseover=alert(1)>.jpg")]},
        follow_redirects=True,
    )
    html = r.get_data(as_text=True)
    assert "<b onmouseover=alert(1)>" not in html and "&lt;b onmouseover=alert(1)&gt;" in html


def test_stored_percentage_follows_review_edits_and_resets_on_rescan(client, db, detector, jpeg):
    sid = run_to_result(client, db, jpeg, detector, initial_n=4, final_n=1)
    pct = lambda: db.execute("SELECT cleanup_pct FROM clean_sessions").fetchone()[0]  # noqa: E731
    assert pct() == pytest.approx(75)
    last = db.execute("SELECT id FROM detections ORDER BY id DESC").fetchone()[0]
    client.post(f"/clean-camp/detections/{last}/reject", data={"rejected": "1"})
    assert pct() == pytest.approx(100)
    scan_id = db.execute("SELECT MAX(id) FROM scans WHERE kind='final'").fetchone()[0]
    client.post(f"/clean-camp/scans/{scan_id}/detections", data={"image_index": "0", "category": "can", "x": "0.5", "y": "0.5"})
    assert pct() == pytest.approx(75)
    advance(client, sid, "scan_again")
    assert pct() is None
