from flask import Blueprint, jsonify
from sqlalchemy import text

from database.database import db
from app.services.environment_service import get_sht45_status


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

            "camera": "not_connected",

            "sht45": get_sht45_status(),

            "candling_leds": "not_installed"

        }

    }), 200 if overall_status == "ok" else 503
