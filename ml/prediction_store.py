"""
SmartHatch ML Prediction Database Storage

Stores machine-learning prediction history
inside the SmartHatch SQLite database.
"""

import sqlite3

from pathlib import Path
from datetime import datetime


PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


def save_ml_prediction(
    slot_id,
    prediction_type,
    prediction,
    confidence,
    model_name,
    image_path,
    created_at=None
):
    """
    Save one ML prediction to SQLite.

    Args:
        slot_id:
            Egg position such as C01, D04, G10.

        prediction_type:
            Examples:
                egg_type
                candling
                incubation_stage

        prediction:
            Predicted class.

        confidence:
            Confidence value from 0.0 to 1.0.

        model_name:
            Name of model used.

        image_path:
            Image used for prediction.

        created_at:
            Optional ISO timestamp.

    Returns:
        Database row ID.
    """

    if created_at is None:

        created_at = datetime.now().isoformat(
            timespec="seconds"
        )

    conn = sqlite3.connect(DB_PATH)

    cursor = conn.execute(
        """
        INSERT INTO ml_predictions (
            slot_id,
            prediction_type,
            prediction,
            confidence,
            model_name,
            image_path,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slot_id,
            prediction_type,
            prediction,
            confidence,
            model_name,
            str(image_path),
            created_at
        )
    )

    prediction_id = cursor.lastrowid

    conn.commit()
    conn.close()

    return prediction_id