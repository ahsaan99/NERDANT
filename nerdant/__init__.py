import os

from flask import Flask

from . import db
from .cleanup import DEFAULT_THRESHOLD
from .clean_camp import register_clean_camp
from .detector import load_detector
from .routes import register_routes


def create_app(db_path=None, detector=None):
    app = Flask(__name__)
    app.config["DATABASE"] = db_path or os.path.join(app.instance_path, "nerdant.db")
    data_dir = os.path.dirname(os.path.abspath(app.config["DATABASE"]))
    os.makedirs(data_dir, exist_ok=True)
    app.config["UPLOAD_DIR"] = os.path.join(data_dir, "uploads")
    app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # one upload request
    app.config["CLEAN_THRESHOLD"] = float(os.environ.get("NERDANT_CLEAN_THRESHOLD", DEFAULT_THRESHOLD))
    # Only signs the short "flash" messages. A new key each start is fine here.
    app.config["SECRET_KEY"] = os.environ.get("NERDANT_SECRET_KEY") or os.urandom(24)

    if detector is None:
        default_model = os.path.join(os.path.dirname(app.root_path), "models", "litter.onnx")
        detector = load_detector(
            os.environ.get("NERDANT_MODEL", default_model),
            os.environ.get("NERDANT_MODEL_LABELS"),
            float(os.environ.get("NERDANT_MODEL_CONF", "0.25")),
        )
    app.extensions["detector"] = detector

    db.init_app(app)
    register_routes(app)
    register_clean_camp(app)
    return app
