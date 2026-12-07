from flask import Blueprint, jsonify, current_app
from sqlalchemy import text

from database.database import db

from app.services.environment_service import get_sht45_status
from app.hardware.camera.status import get_camera_status


system_bp = Blueprint(
    "system",
    __name__
)


@system_bp.route("/api/health", methods=["GET"])
def health():

    database_status = "connected"

    try:

        db.session.execute(text("SELECT 1"))

    except Exception:

        db.session.rollback()
        database_status = "error"

    # CAMERA STATUS

    camera_device = current_app.config.get(
        "CANDLING_CAMERA_DEVICE",
        "/dev/video0"
    )

    camera_status = get_camera_status(camera_device)

    # SHT45 STATUS

    sht45_monitor = current_app.extensions.get(
        "sht45_status_monitor"
    )

    if (
        sht45_monitor is not None
        and not current_app.config.get("TESTING", False)
    ):

        sht45_status = sht45_monitor.check()

    else:

        sht45_status = get_sht45_status()

    overall_status = (
        "ok"
        if database_status == "connected"
        else "error"
    )

    return jsonify({

        "application": "SmartHatchML",

        "status": overall_status,

        "database": database_status,

        "hardware": {

            "camera": camera_status,

            "sht45": sht45_status,

            "candling_leds": "not_installed"

        }

    }), 200 if overall_status == "ok" else 503
