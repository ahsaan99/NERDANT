import re

import pytest

PAGES = {
    "/": "Home",
    "/clean-camp": "Clean Camp",
    "/map": "Map",
    "/eco": "Eco Impact",
    "/ranger": "Ranger",
}
SHELLS = {"/clean-camp": "Stage 2", "/map": "Stage 3", "/eco": "Stage 4"}


def stat(html, name):
    match = re.search(rf'data-stat="{name}">\s*(\d+)\s*<', html)
    assert match, f"stat {name!r} not found"
    return int(match.group(1))


@pytest.mark.parametrize("path", PAGES)
def test_every_page_loads_and_is_mobile_ready(client, path):
    response = client.get(path)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'name="viewport"' in html and "width=device-width" in html
    assert "NERDANT" in html
    assert "/static/css/app.css" in html


@pytest.mark.parametrize("path", PAGES)
def test_bottom_nav_links_to_all_five_sections(client, path):
    html = client.get(path).get_data(as_text=True)
    for target in PAGES:
        assert f'href="{target}"' in html


@pytest.mark.parametrize("path", PAGES)
def test_only_the_current_page_is_marked_active(client, path):
    html = client.get(path).get_data(as_text=True)
    assert html.count('aria-current="page"') == 1
    assert re.search(rf'href="{re.escape(path)}"[^>]*aria-current="page"', html)


def test_stylesheet_is_served(client):
    response = client.get("/static/css/app.css")
    assert response.status_code == 200
    assert "@media" in response.get_data(as_text=True)


def test_home_shows_module_shortcuts(client):
    html = client.get("/").get_data(as_text=True)
    for target in ("/clean-camp", "/map", "/eco"):
        assert html.count(f'href="{target}"') >= 2  # nav link + shortcut card


def test_home_counts_are_zero_on_an_empty_database(client):
    html = client.get("/").get_data(as_text=True)
    assert stat(html, "campsites") == 0
    assert stat(html, "surveys") == 0
    assert stat(html, "pending_requests") == 0


def test_home_counts_come_from_the_database(client, db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'Dune A')")
    db.execute("INSERT INTO campsites (id, name) VALUES (2, 'Dune B')")
    db.execute("INSERT INTO surveys (latitude, longitude) VALUES (23.1, 53.7)")
    db.execute("INSERT INTO cleaner_requests (campsite_id) VALUES (1)")
    db.execute("INSERT INTO cleaner_requests (campsite_id, status) VALUES (2, 'completed')")
    db.commit()
    html = client.get("/").get_data(as_text=True)
    assert stat(html, "campsites") == 2
    assert stat(html, "surveys") == 1
    assert stat(html, "pending_requests") == 1


def test_home_explains_the_data_source_labels(client):
    html = client.get("/").get_data(as_text=True)
    for label in ("Sensor", "Phone", "Manual", "Simulated"):
        assert label in html


@pytest.mark.parametrize("path,stage", SHELLS.items())
def test_unbuilt_modules_say_so_honestly(client, path, stage):
    html = client.get(path).get_data(as_text=True)
    assert "Not built yet" in html
    assert stage in html


def test_eco_page_warns_figures_will_be_simulated(client):
    html = client.get("/eco").get_data(as_text=True)
    assert "simulated" in html.lower()


def test_map_page_warns_mq_readings_are_relative(client):
    html = client.get("/map").get_data(as_text=True)
    assert "relative" in html.lower()


def test_ranger_is_labelled_as_a_demonstration_without_login(client):
    html = client.get("/ranger").get_data(as_text=True)
    assert "Demonstration mode" in html
    assert "not a secure" in html.lower()


def test_ranger_empty_states(client):
    html = client.get("/ranger").get_data(as_text=True)
    assert "No pending cleaner requests" in html
    assert "No survey records" in html


def test_ranger_lists_pending_requests_only(client, db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'Dune A')")
    db.execute("INSERT INTO campsites (id, name) VALUES (2, 'Dune B')")
    db.execute("INSERT INTO cleaner_requests (campsite_id, note) VALUES (1, 'Bags left')")
    db.execute("INSERT INTO cleaner_requests (campsite_id, status) VALUES (2, 'completed')")
    db.commit()
    html = client.get("/ranger").get_data(as_text=True)
    assert "Dune A" in html and "Bags left" in html
    assert "Dune B" not in html
    assert "badge-manual" in html
    assert "No pending cleaner requests" not in html


def test_ranger_lists_survey_records_with_source_labels(client, db):
    db.execute(
        "INSERT INTO surveys (latitude, longitude, location_name, noise_db, temperature_c) "
        "VALUES (23.13, 53.77, 'Liwa Oasis', 54.5, 41)"
    )
    db.commit()
    html = client.get("/ranger").get_data(as_text=True)
    assert "Liwa Oasis" in html
    assert "54.5" in html
    assert "badge-phone" in html and "badge-manual" in html
    assert "No survey records" not in html


def test_database_text_is_escaped(client, db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, '<script>alert(1)</script>')")
    db.execute("INSERT INTO cleaner_requests (campsite_id) VALUES (1)")
    db.commit()
    html = client.get("/ranger").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html


TITLES = {
    "/": "Home",
    "/clean-camp": "Clean Camp",
    "/map": "Environmental Map",
    "/eco": "Eco Impact",
    "/ranger": "Ranger Mode",
}


@pytest.mark.parametrize("path,title", TITLES.items())
def test_each_page_has_its_own_title(client, path, title):
    html = client.get(path).get_data(as_text=True)
    assert re.search(r"<title>(.*?)</title>", html).group(1) == f"{title} | NERDANT"
