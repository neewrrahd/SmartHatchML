import os
from pathlib import Path

from flask import Flask

from app.config import Config
from database.database import db


BASE_DIR = Path(__file__).resolve().parent.parent


def create_app(config_class=Config):

    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static")
    )

    app.config.from_object(config_class)

    os.makedirs(
        app.instance_path,
        exist_ok=True
    )

    # DATABASE

    db.init_app(app)

    from database import models

    # ROUTES

    from app.routes.dashboard import dashboard_bp
    from app.routes.system import system_bp
    from app.routes.incubation import incubation_bp
    from app.routes.candling import candling_bp
    from app.routes.camera import camera_bp
    from app.routes.controller import controller_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(incubation_bp)
    app.register_blueprint(candling_bp)
    app.register_blueprint(camera_bp)
    app.register_blueprint(controller_bp)

    # DATABASE TABLES

    with app.app_context():
        db.create_all()
        from database.controller_migration import migrate_controller_setpoint
        migrate_controller_setpoint(db.engine)

        from database.candling_interlock_migration import (
            migrate_candling_interlock_protocol
        )
        migrate_candling_interlock_protocol(db.engine)

        from database.candling_session_migration import (
            migrate_candling_session_status
        )
        migrate_candling_session_status(db.engine)

    # When explicitly enabled, claim the candling GPIO at application startup
    # and initialize it OFF before any capture request can use it.
    if app.config.get("CANDLING_LED_ENABLED", False):
        try:
            from app.hardware.candling import initialize_candling_led
            initialize_candling_led(
                pin=int(app.config.get("CANDLING_LED_GPIO", 17)),
                active_high=bool(app.config.get("CANDLING_LED_ACTIVE_HIGH", True)),
            )
        except Exception:
            app.logger.exception(
                "Candling LED GPIO initialization failed; candling capture will remain unavailable."
            )

    return app
