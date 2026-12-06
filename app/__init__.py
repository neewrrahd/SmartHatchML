import os
from pathlib import Path

from flask import Flask

from app.config import Config
from database.database import db


# ==========================================
# PROJECT ROOT
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent


# ==========================================
# APPLICATION FACTORY
# ==========================================

def create_app(config_class=Config):

    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static")
    )

    # ======================================
    # APPLICATION CONFIGURATION
    # ======================================

    app.config.from_object(config_class)

    # ======================================
    # INSTANCE DIRECTORY
    # ======================================

    os.makedirs(
        app.instance_path,
        exist_ok=True
    )

    # ======================================
    # DATABASE INITIALIZATION
    # ======================================

    db.init_app(app)

    from database import models

    # ======================================
    # IMPORT APPLICATION ROUTES
    # ======================================

    from app.routes.dashboard import dashboard_bp
    from app.routes.system import system_bp
    from app.routes.incubation import incubation_bp
    from app.routes.candling import candling_bp
    from app.routes.camera import camera_bp

    # ======================================
    # REGISTER BLUEPRINTS
    # ======================================

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(incubation_bp)
    app.register_blueprint(candling_bp)
    app.register_blueprint(camera_bp)

    # ======================================
    # DATABASE TABLE INITIALIZATION
    # ======================================

    with app.app_context():
        db.create_all()

    return app
