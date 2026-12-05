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

    # Load application configuration.
    app.config.from_object(config_class)

    # Create instance directory.
    os.makedirs(
        app.instance_path,
        exist_ok=True
    )

    # Initialize database.
    db.init_app(app)

    # Register database models.
    from database import models

    # Import application routes.
    from app.routes.dashboard import dashboard_bp
    from app.routes.system import system_bp
    from app.routes.incubation import incubation_bp
    from app.routes.candling import candling_bp

    # Register blueprints.
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(incubation_bp)
    app.register_blueprint(candling_bp)

    # Initialize missing database tables.
    with app.app_context():
        db.create_all()

    return app
