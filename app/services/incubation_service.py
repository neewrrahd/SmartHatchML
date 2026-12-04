
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from database.database import db
from database.models import IncubationBatch, Egg


MAX_EGGS_PER_BATCH = 30


# ==========================================
# INCUBATION DAY CALCULATION
# ==========================================

def calculate_incubation_day(start_date, reference_date=None):
    """
    Calculate the current incubation day.

    The original starting date is considered Day 1.
    """

    if isinstance(start_date, datetime) or not isinstance(start_date, date):
        raise ValueError("A valid incubation start date is required.")

    if reference_date is None:
        reference_date = date.today()

    if isinstance(reference_date, datetime) or not isinstance(reference_date, date):
        raise ValueError("A valid reference date is required.")

    elapsed_days = (reference_date - start_date).days

    return elapsed_days + 1


# ==========================================
# CREATE INCUBATION BATCH
# ==========================================

def create_incubation_batch(
    batch_code,
    egg_count,
    start_date=None,
    completed_days=None,
    notes=None
):
    """
    Create an incubation batch and automatically
    generate its individual egg records.

    Users must provide either:
    - Original incubation start date
    - Number of completed incubation days

    Maximum capacity: 30 chicken eggs.
    """

    batch_code = str(batch_code or "").strip()

    if not batch_code:
        raise ValueError("Batch code is required.")

    if len(batch_code) > 40:
        raise ValueError("Batch code cannot exceed 40 characters.")

    if isinstance(egg_count, bool) or not isinstance(egg_count, int):
        raise ValueError("Egg count must be a whole number.")

    if not 1 <= egg_count <= MAX_EGGS_PER_BATCH:
        raise ValueError(
            f"Egg count must be between 1 and {MAX_EGGS_PER_BATCH}."
        )

    # Validate date inputs.

    if start_date is not None and completed_days is not None:
        raise ValueError(
            "Provide either the original start date "
            "or completed incubation days, not both."
        )

    if start_date is None and completed_days is None:
        raise ValueError(
            "An incubation start date or completed days is required."
        )

    # Resolve the original incubation date.

    if completed_days is not None:

        if (
            isinstance(completed_days, bool)
            or not isinstance(completed_days, int)
            or completed_days < 0
        ):
            raise ValueError(
                "Completed incubation days must be a non-negative integer."
            )

        resolved_start_date = (
            date.today() - timedelta(days=completed_days)
        )

    else:

        if (
            isinstance(start_date, datetime)
            or not isinstance(start_date, date)
        ):
            raise ValueError("A valid start date is required.")

        resolved_start_date = start_date

    if resolved_start_date > date.today():
        raise ValueError(
            "Incubation start date cannot be in the future."
        )

    # Create batch record.

    batch = IncubationBatch(
        batch_code=batch_code,
        start_date=resolved_start_date,
        status="active",
        notes=notes
    )

    try:

        db.session.add(batch)

        db.session.flush()

        # Automatically generate egg positions.

        eggs = []

        for position in range(1, egg_count + 1):

            egg = Egg(
                batch_id=batch.id,
                position=position,
                egg_code=f"{batch_code}-E{position:02d}",
                status="incubating"
            )

            eggs.append(egg)

        db.session.add_all(eggs)

        db.session.commit()

        return batch

    except IntegrityError as error:

        db.session.rollback()

        raise ValueError(
            "Batch code already exists or violates a database constraint."
        ) from error

    except Exception:

        db.session.rollback()

        raise


# ==========================================
# SERIALIZE INCUBATION BATCH
# ==========================================

def serialize_batch(batch):
    """
    Convert an incubation batch into a
    JSON-compatible dictionary.
    """

    today = date.today()

    eggs = sorted(
        batch.eggs,
        key=lambda egg: egg.position
    )

    return {

        "id": batch.id,

        "batch_code": batch.batch_code,

        "start_date": batch.start_date.isoformat(),

        "incubation_day": calculate_incubation_day(
            batch.start_date,
            today
        ),

        "status": batch.status,

        "egg_count": len(eggs),

        "incubating_count": sum(
            egg.status == "incubating"
            for egg in eggs
        ),

        "hatched_count": sum(
            egg.status == "hatched"
            for egg in eggs
        ),

        "removed_count": sum(
            egg.status == "removed"
            for egg in eggs
        ),

        "eggs": [

            {
                "id": egg.id,

                "egg_code": egg.egg_code,

                "position": egg.position,

                "status": egg.status

            }

            for egg in eggs

        ],

        "notes": batch.notes,

        "created_at": (
            batch.created_at.isoformat()
            if batch.created_at
            else None
        )

    }
