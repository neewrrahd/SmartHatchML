from flask import Blueprint, jsonify, current_app
from sqlalchemy import text

from database.database import db
from app.hardware.camera.status import get_camera_status
from app.services.controller_service import get_controller_status


system_bp = Blueprint("system", __name__)


@system_bp.route("/api/health", methods=["GET"])
def health():

    database_status = "connected"

    try:
        db.session.execute(text("SELECT 1"))

    except Exception:
        db.session.rollback()
        database_status = "error"

    camera_device = current_app.config.get(
        "CANDLING_CAMERA_DEVICE",
        "/dev/video0"
    )

    camera_status = get_camera_status(camera_device)

    controller_health = {
        "controller_status": "not_connected",
        "sensor_status": "not_connected",
        "last_seen_at": None,
        "age_seconds": None
    }

    if database_status == "connected":
        try:
            controller_health = get_controller_status(
                stale_seconds=int(
                    current_app.config.get(
                        "CONTROLLER_STALE_SECONDS", 20
                    )
                )
            )

        except Exception:
            db.session.rollback()
            current_app.logger.exception(
                "Unable to retrieve ESP32 controller health."
            )

            controller_health = {
                "controller_status": "error",
                "sensor_status": "unknown",
                "last_seen_at": None,
                "age_seconds": None
            }

    overall_status = (
        "ok" if database_status == "connected" else "error"
    )

    return jsonify({
        "application": "SmartHatchML",
        "status": overall_status,
        "database": database_status,
        "hardware": {
            "camera": camera_status,
            "esp32_controller": controller_health.get(
                "controller_status", "not_connected"
            ),
            "sht45": controller_health.get(
                "sensor_status", "not_connected"
            ),
            "candling_leds": "not_installed"
        }
    }), 200 if overall_status == "ok" else 503
