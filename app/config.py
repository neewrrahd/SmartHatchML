import os


class Config:

    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "development-only-change-me"
    )

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "sqlite:///smarthatchml.db"
    )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    JSON_SORT_KEYS = False

    # ======================================
    # CANDLING CONFIGURATION
    # ======================================

    MAX_CONTENT_LENGTH = 20 * 1024 * 1024

    CANDLING_CONFIDENCE_THRESHOLD = float(
        os.getenv(
            "CANDLING_CONFIDENCE_THRESHOLD",
            "0.80"
        )
    )
