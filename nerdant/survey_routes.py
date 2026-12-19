"""Environmental survey pages and APIs (Stage 3)."""
from flask import abort, jsonify, redirect, render_template, request, url_for

from .db import get_db
from .online import OnlineError
from .sensor import PORT_RE
from .survey import (
    LAYERS, MEASUREMENT_LIMITS, MIN_HEAT_POINTS, RANGES, SENSOR_FILTERS, count_surveys, create_survey,
    get_survey, list_surveys, validate_survey,
)


def register_survey(app):
    @app.before_request
    def start_sensor_once():
        # Started by the first request rather than at import time, so the Flask
        # debug reloader's parent process never opens the COM port as well.
        sensor = app.extensions["sensor"]
        if app.config["START_SENSOR"] and not sensor.running:
            sensor.start()

    @app.get("/api/sensor/latest")
    def sensor_latest():
        response = jsonify(app.extensions["sensor"].snapshot())
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/sensor/history")
    def sensor_history():
        try:
            limit = int(request.args.get("limit", "150"))
        except ValueError:
            limit = 0
        if not 1 <= limit <= 300:
            return jsonify(error="limit must be a whole number from 1 to 300"), 400
        response = jsonify(readings=app.extensions["sensor"].recent(limit))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/sensor/ports")
    def sensor_ports():
        ports = app.extensions["list_ports"]()
        response = jsonify(pyserial=ports is not None, ports=ports or [], current=app.extensions["sensor"].port)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/sensor/port")
    def sensor_set_port():
        # Changes which COM port is read. Only the laptop itself may do this.
        if request.remote_addr not in ("127.0.0.1", "::1"):
            return jsonify(error="The serial port can only be changed from the laptop running NERDANT."), 403
        origin = request.headers.get("Origin")
        if origin and origin.rstrip("/") != request.host_url.rstrip("/"):
            return jsonify(error="That request came from a different web page."), 403
        port = (request.form.get("port") or (request.get_json(silent=True) or {}).get("port") or "").strip()
        if not PORT_RE.match(port):
            return jsonify(error="That is not a serial port name. Use a name like COM5."), 400
        sensor = app.extensions["sensor"]
        try:
            sensor.configure(port=port)
        except ValueError as error:
            return jsonify(error=str(error)), 409
        return jsonify(sensor.snapshot())

    def _form_page(form, errors, status=200):
        snapshot = app.extensions["sensor"].snapshot()
        return render_template("survey_form.html", form=form, errors=errors, snap=snapshot,
                               limits=MEASUREMENT_LIMITS, online_enabled=app.extensions["online"].enabled), status

    @app.get("/map/survey")
    def survey_form():
        return _form_page({}, {})

    @app.post("/map/survey")
    def survey_save():
        values, errors = validate_survey(request.form, app.extensions["sensor"], app.extensions["online"])
        if errors:
            return _form_page(request.form, errors, 400)
        survey_id = create_survey(get_db(), values)
        return redirect(url_for("survey_detail", survey_id=survey_id), code=303)

    @app.get("/map/surveys/<int:survey_id>")
    def survey_detail(survey_id):
        survey = get_survey(get_db(), survey_id)
        if survey is None:
            abort(404)
        return render_template("survey_detail.html", s=survey, back="map")

    @app.get("/map")
    def env_map():
        return render_template("map.html", layers=LAYERS, min_heat=MIN_HEAT_POINTS, snap=app.extensions["sensor"].snapshot())

    @app.get("/api/surveys")
    def surveys_api():
        range_key = request.args.get("range", "all")
        sensor = request.args.get("sensor", "any")
        if range_key not in RANGES:
            return jsonify(error=f"range must be one of: {', '.join(RANGES)}"), 400
        if sensor not in SENSOR_FILTERS:
            return jsonify(error=f"sensor must be one of: {', '.join(SENSOR_FILTERS)}"), 400
        db = get_db()
        surveys = list_surveys(db, range_key, sensor)
        response = jsonify(count=len(surveys), total=count_surveys(db), surveys=surveys, layers=LAYERS,
                           min_heat_points=MIN_HEAT_POINTS)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/ranger/surveys")
    def ranger_surveys():
        db = get_db()
        return render_template("ranger_surveys.html", surveys=list_surveys(db, limit=500), total=count_surveys(db))

    @app.get("/ranger/surveys/<int:survey_id>")
    def ranger_survey(survey_id):
        survey = get_survey(get_db(), survey_id)
        if survey is None:
            abort(404)
        return render_template("ranger_survey.html", s=survey)

    def _online_answer(call):
        try:
            return call()
        except OnlineError as error:
            status = 503 if "switched off" in str(error) else 502
            return jsonify(ok=False, error=str(error)), status

    @app.post("/api/weather")
    def online_weather():
        try:
            lat, lon = float(request.form["latitude"]), float(request.form["longitude"])
        except (KeyError, ValueError):
            lat = lon = float("nan")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return jsonify(ok=False, error="Enter valid coordinates first."), 400

        def fetch():
            result = app.extensions["online"].fetch_weather(lat, lon)
            values = {k: result[k] for k in ("temperature_c", "humidity_pct", "pressure_hpa", "conditions")}
            return jsonify(ok=True, label="Online Weather", fetch_id=result["fetch_id"], values=values,
                           provider=result["provider"], observed_at=result["observed_at"])
        return _online_answer(fetch)

    @app.post("/api/location/ip")
    def online_ip_location():
        def fetch():
            result = app.extensions["online"].fetch_ip_location()
            return jsonify(ok=True, label="Approximate IP Location", **result)
        return _online_answer(fetch)
