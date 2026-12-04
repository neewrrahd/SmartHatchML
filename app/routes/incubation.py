from datetime import date

from flask import Blueprint, jsonify, request

from database.models import IncubationBatch

from app.services.incubation_service import (
    create_incubation_batch,
    serialize_batch
)


incubation_bp = Blueprint(
    "incubation",
    __name__
)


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

    batch = db_batch = IncubationBatch.query.get(batch_id)

    if db_batch is None:

        return jsonify({

            "success": False,

            "error": "Incubation batch not found."

        }), 404

    return jsonify({

        "success": True,

        "batch": serialize_batch(batch)

    }), 200
