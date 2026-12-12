import io
import re

from nerdant.detector import Detection

BOTTLE = Detection("plastic_bottle", 0.9, (0.10, 0.20, 0.10, 0.10))


def finished_session(client, db, detector, jpeg, initial_n, final_n, name="Dune A"):
    db.execute("INSERT INTO campsites (name) VALUES (?)", (name,))
    db.commit()
    cid = db.execute("SELECT MAX(id) FROM campsites").fetchone()[0]
    sid = int(client.post("/clean-camp/sessions", data={"campsite_id": cid}).headers["Location"].rsplit("/", 1)[1])
    post = lambda path, **kw: client.post(f"/clean-camp/session/{sid}/{path}", **kw)  # noqa: E731
    detector.results = [BOTTLE] * initial_n
    post("photos", data={"photos": [(io.BytesIO(jpeg), "a.jpg")]})
    post("advance", data={"action": "finish_initial"})
    post("advance", data={"action": "start_final"})
    detector.results = [BOTTLE] * final_n
    post("photos", data={"photos": [(io.BytesIO(jpeg), "b.jpg")]})
    post("advance", data={"action": "finish_final"})
    return sid


def request_id(db):
    return db.execute("SELECT id FROM cleaner_requests").fetchone()[0]


def test_ranger_lists_recent_campsite_reports_with_the_cleanup_percentage(client, db, detector, jpeg):
    sid = finished_session(client, db, detector, jpeg, 4, 1)
    html = client.get("/ranger").get_data(as_text=True)
    assert "Dune A" in html and "75%" in html and f'href="/ranger/sessions/{sid}"' in html


def test_ranger_report_is_read_only_and_shows_both_scans(client, db, detector, jpeg):
    sid = finished_session(client, db, detector, jpeg, 4, 1)
    html = client.get(f"/ranger/sessions/{sid}").get_data(as_text=True)
    assert "Initial scan" in html and "Final scan" in html and "Dune A" in html
    assert 'name="photos"' not in html and "/advance" not in html and "Not litter" not in html
    assert client.get("/ranger/sessions/999").status_code == 404


def test_pending_request_links_to_a_detail_page(client, db, detector, jpeg):
    sid = finished_session(client, db, detector, jpeg, 4, 2)
    client.post(f"/clean-camp/session/{sid}/cleaner-request", data={"note": "Bags left"})
    rid = request_id(db)
    assert f'href="/ranger/requests/{rid}"' in client.get("/ranger").get_data(as_text=True)
    page = client.get(f"/ranger/requests/{rid}").get_data(as_text=True)
    assert "Dune A" in page and "Bags left" in page and 'data-request-status="pending"' in page
    assert "Initial scan" in page and "Final scan" in page


def test_request_detail_works_without_any_scans(client, db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'Dune Z')")
    db.execute("INSERT INTO cleaner_requests (campsite_id) VALUES (1)")
    db.commit()
    assert client.get(f"/ranger/requests/{request_id(db)}").status_code == 200


def set_status(client, rid, status, **kw):
    return client.post(f"/ranger/requests/{rid}/status", data={"status": status}, **kw)


def status_of(db):
    return db.execute("SELECT status FROM cleaner_requests").fetchone()[0]


def test_ranger_moves_a_request_through_its_statuses(client, db, detector, jpeg):
    sid = finished_session(client, db, detector, jpeg, 4, 2)
    client.post(f"/clean-camp/session/{sid}/cleaner-request", data={"note": "x"})
    rid = request_id(db)
    set_status(client, rid, "accepted")
    assert status_of(db) == "accepted"
    assert 'data-request-status="accepted"' in client.get(f"/clean-camp/session/{sid}").get_data(as_text=True)
    set_status(client, rid, "completed")
    assert status_of(db) == "completed"
    updated = db.execute("SELECT updated_at FROM cleaner_requests").fetchone()[0]
    assert updated is not None


def test_invalid_status_changes_are_refused(client, db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'A')")
    db.execute("INSERT INTO cleaner_requests (campsite_id) VALUES (1)")
    db.commit()
    rid = request_id(db)
    assert set_status(client, rid, "bogus").status_code == 400
    r = set_status(client, rid, "completed", follow_redirects=True)  # pending -> completed is not allowed
    assert "cannot change" in r.get_data(as_text=True).lower()
    assert status_of(db) == "pending"
    set_status(client, rid, "cancelled")
    set_status(client, rid, "pending")
    assert status_of(db) == "cancelled"


def test_unknown_request_is_404(client):
    assert client.get("/ranger/requests/999").status_code == 404
    assert set_status(client, 999, "accepted").status_code == 404
