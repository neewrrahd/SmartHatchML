from datetime import date

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from database.database import db
from database.models import IncubationBatch, Egg

from app.services.incubation_service import (
    create_incubation_batch,
    serialize_batch
)


incubation_bp = Blueprint(
    "incubation",
    __name__
)


# ==========================================
# ALLOWED EGG STATUSES
# ==========================================

ALLOWED_EGG_STATUSES = {
    "incubating",
    "hatched",
    "removed",
    "archived"
}


# ==========================================
# GET ALL INCUBATION BATCHES
# ==========================================

@incubation_bp.route(
    "/api/batches",
    methods=["GET"]
)
def get_batches():

    batches = IncubationBatch.query.order_by(
        IncubationBatch.created_at.desc()
    ).all()

    return jsonify({

        "success": True,

        "count": len(batches),

        "batches": [
            serialize_batch(batch)
            for batch in batches
        ]

    }), 200


# ==========================================
# CREATE INCUBATION BATCH
# ==========================================

@incubation_bp.route(
    "/api/batches",
    methods=["POST"]
)
def create_batch():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):

        return jsonify({

            "success": False,

            "error": "A valid JSON request body is required."

        }), 400

    batch_code = data.get("batch_code")
    egg_count = data.get("egg_count")
    start_date = data.get("start_date")
    completed_days = data.get("completed_days")
    notes = data.get("notes")

    # Validate optional notes.

    if notes is not None and not isinstance(notes, str):

        return jsonify({

            "success": False,

            "error": "Notes must be text."

        }), 400

    # Convert date string into Python date.

    parsed_start_date = None

    if start_date is not None:

        if not isinstance(start_date, str):

            return jsonify({

                "success": False,

                "error": "Start date must use YYYY-MM-DD format."

            }), 400

        try:

            parsed_start_date = date.fromisoformat(
                start_date
            )

        except ValueError:

            return jsonify({

                "success": False,

                "error": "Invalid start date. Use YYYY-MM-DD."

            }), 400

    # Create batch through incubation service.

    try:

        batch = create_incubation_batch(

            batch_code=batch_code,

            egg_count=egg_count,

            start_date=parsed_start_date,

            completed_days=completed_days,

            notes=notes

        )

        return jsonify({

            "success": True,

            "message": "Incubation batch created successfully.",

            "batch": serialize_batch(batch)

        }), 201

    except ValueError as error:

        return jsonify({

            "success": False,

            "error": str(error)

        }), 400


# ==========================================
# GET SPECIFIC INCUBATION BATCH
# ==========================================

@incubation_bp.route(
    "/api/batches/<int:batch_id>",
    methods=["GET"]
)
def get_batch(batch_id):

    batch = db.session.get(
        IncubationBatch,
        batch_id
    )

    if batch is None:

        return jsonify({

            "success": False,

            "error": "Incubation batch not found."

        }), 404

    return jsonify({

        "success": True,

        "batch": serialize_batch(batch)

    }), 200


# ==========================================
# UPDATE INDIVIDUAL EGG STATUS
# ==========================================

@incubation_bp.route(
    "/api/eggs/<int:egg_id>/status",
    methods=["PATCH"]
)
def update_egg_status(egg_id):

    data = request.get_json(silent=True)

    # Validate request body.

    if not isinstance(data, dict):

        return jsonify({

            "success": False,

            "error": "A valid JSON request body is required."

        }), 400

    requested_status = data.get("status")

    # Validate status data type.

    if not isinstance(requested_status, str):

        return jsonify({

            "success": False,

            "error": "Egg status must be text."

        }), 400

    requested_status = requested_status.strip().lower()

    # Validate allowed statuses.

    if requested_status not in ALLOWED_EGG_STATUSES:

        return jsonify({

            "success": False,

            "error": (
                "Invalid egg status. Allowed statuses are: "
                "incubating, hatched, removed, archived."
            )

        }), 400

    # Find the individual egg.

    egg = db.session.get(
        Egg,
        egg_id
    )

    if egg is None:

        return jsonify({

            "success": False,

            "error": "Egg record not found."

        }), 404

    # Update and save egg status.

    egg.status = requested_status

    try:

        db.session.commit()

    except SQLAlchemyError:

        db.session.rollback()

        return jsonify({

            "success": False,

            "error": "Unable to save egg status. Please try again."

        }), 500

    # Return updated egg information.

    return jsonify({

        "success": True,

        "message": "Egg status updated successfully.",

        "egg": {

            "id": egg.id,

            "egg_code": egg.egg_code,

            "position": egg.position,

            "status": egg.status,

            "batch_id": egg.batch_id,

            "batch_code": egg.batch.batch_code

        }

    }), 200
