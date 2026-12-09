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
    from app.routes.environment import environment_bp
    from app.routes.controller import controller_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(incubation_bp)
    app.register_blueprint(candling_bp)
    app.register_blueprint(camera_bp)
    app.register_blueprint(environment_bp)
    app.register_blueprint(controller_bp)

    # DATABASE TABLES

    with app.app_context():
        db.create_all()

    # SHT45 STATUS MONITOR

    from app.services.sht45_status_monitor import (
        SHT45StatusMonitor
    )

    sht45_monitor = SHT45StatusMonitor(
        bus_number=app.config.get("SHT45_I2C_BUS", 1),
        address=app.config.get("SHT45_I2C_ADDRESS", 0x44),
        measurement_delay=app.config.get(
            "SHT45_MEASUREMENT_DELAY_SECONDS",
            0.01
        ),
        check_interval_seconds=app.config.get(
            "SHT45_STATUS_CHECK_INTERVAL_SECONDS",
            15
        )
    )

    app.extensions["sht45_status_monitor"] = sht45_monitor

    # SHT45 STARTUP VERIFICATION

    if (
        app.config.get("SHT45_CHECK_ON_STARTUP", True)
        and not app.config.get("TESTING", False)
    ):

        sensor_status = sht45_monitor.check(force=True)

        if sensor_status == "connected":

            app.logger.info(
                "SHT45 successfully verified during startup."
            )

        else:

            app.logger.warning(
                "SHT45 startup verification status: %s. "
                "Automatic rechecking remains enabled.",
                sensor_status
            )

    # CAMERA DEFAULTS

    if (
        app.config.get(
            "CANDLING_CAMERA_APPLY_DEFAULTS_ON_STARTUP",
            True
        )
        and not app.config.get("TESTING", False)
    ):

        from app.hardware.camera.camera_controls import (
            restore_camera_defaults
        )

        try:

            result = restore_camera_defaults(
                device=app.config.get(
                    "CANDLING_CAMERA_DEVICE",
                    "/dev/video0"
                ),
                timeout=int(app.config.get(
                    "CANDLING_CAMERA_CONTROL_TIMEOUT",
                    10
                ))
            )

            app.logger.info(
                "Applied and verified camera defaults for %s "
                "(%d controls).",
                result["device"],
                len(result["updated"])
            )

        except Exception as error:

            app.logger.warning(
                "Unable to apply camera defaults during startup: %s",
                error
            )

    return app
