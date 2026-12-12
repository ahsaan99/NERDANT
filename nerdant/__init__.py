import os

from flask import Flask

from . import db
from .routes import register_routes


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DATABASE"] = db_path or os.path.join(app.instance_path, "nerdant.db")
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)

    db.init_app(app)
    register_routes(app)
    return app
