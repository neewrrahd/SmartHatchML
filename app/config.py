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

    # ======================================
    # CAMERA CONFIGURATION
    # ======================================

    CANDLING_CAMERA_DEVICE = os.getenv(
        "CANDLING_CAMERA_DEVICE",
        "/dev/video0"
    )

    CANDLING_CAMERA_WIDTH = int(
        os.getenv("CANDLING_CAMERA_WIDTH", "1920")
    )

    CANDLING_CAMERA_HEIGHT = int(
        os.getenv("CANDLING_CAMERA_HEIGHT", "1080")
    )

    CANDLING_CAMERA_FPS = int(
        os.getenv("CANDLING_CAMERA_FPS", "5")
    )

    CANDLING_CAMERA_SKIP_FRAMES = int(
        os.getenv("CANDLING_CAMERA_SKIP_FRAMES", "5")
    )

    CANDLING_CAMERA_TIMEOUT = int(
        os.getenv("CANDLING_CAMERA_TIMEOUT", "30")
    )

    CANDLING_CAMERA_PREVIEW_WIDTH = int(
        os.getenv("CANDLING_CAMERA_PREVIEW_WIDTH", "1280")
    )

    CANDLING_CAMERA_PREVIEW_HEIGHT = int(
        os.getenv("CANDLING_CAMERA_PREVIEW_HEIGHT", "720")
    )

    CANDLING_CAMERA_PREVIEW_FPS = int(
        os.getenv("CANDLING_CAMERA_PREVIEW_FPS", "10")
    )

    CANDLING_CAMERA_PREVIEW_ATTACH_TIMEOUT = int(
        os.getenv("CANDLING_CAMERA_PREVIEW_ATTACH_TIMEOUT", "15")
    )
