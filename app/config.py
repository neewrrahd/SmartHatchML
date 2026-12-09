import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(
    Path(__file__).resolve().parent.parent / ".env"
)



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

    CANDLING_CAMERA_CONTROL_TIMEOUT = int(
        os.getenv("CANDLING_CAMERA_CONTROL_TIMEOUT", "10")
    )

    # Apply the camera driver's reported defaults whenever the
    # SmartHatchML application starts. Set to 0 to disable this behavior.
    CANDLING_CAMERA_APPLY_DEFAULTS_ON_STARTUP = os.getenv(
        "CANDLING_CAMERA_APPLY_DEFAULTS_ON_STARTUP",
        "1"
    ).strip().lower() in {"1", "true", "yes", "on"}



    # ======================================
    # SHT45 ENVIRONMENT MONITORING
    # ======================================

    SHT45_I2C_BUS = int(
        os.getenv("SHT45_I2C_BUS", "1")
    )

    SHT45_I2C_ADDRESS = int(
        os.getenv("SHT45_I2C_ADDRESS", "0x44"),
        0
    )

    SHT45_MEASUREMENT_DELAY_SECONDS = float(
        os.getenv("SHT45_MEASUREMENT_DELAY_SECONDS", "0.01")
    )

    ENVIRONMENT_HISTORY_DEFAULT_LIMIT = int(
        os.getenv("ENVIRONMENT_HISTORY_DEFAULT_LIMIT", "50")
    )

    ENVIRONMENT_HISTORY_MAX_LIMIT = int(
        os.getenv("ENVIRONMENT_HISTORY_MAX_LIMIT", "500")
    )

    # Dashboard polling is near-real-time while the Environment page is open.
    ENVIRONMENT_POLL_INTERVAL_MS = int(
        os.getenv("ENVIRONMENT_POLL_INTERVAL_MS", "2000")
    )

    # Reuse a recent sample when multiple browser requests arrive together.
    ENVIRONMENT_SAMPLE_CACHE_SECONDS = float(
        os.getenv("ENVIRONMENT_SAMPLE_CACHE_SECONDS", "0.75")
    )

    # Persist historical records less frequently than live sensor sampling.
    ENVIRONMENT_DATABASE_RECORD_INTERVAL_SECONDS = float(
        os.getenv("ENVIRONMENT_DATABASE_RECORD_INTERVAL_SECONDS", "30")
    )

    ENVIRONMENT_HISTORY_REFRESH_INTERVAL_MS = int(
        os.getenv("ENVIRONMENT_HISTORY_REFRESH_INTERVAL_MS", "30000")
    )

    # SHT45 CONNECTION MONITORING

    SHT45_CHECK_ON_STARTUP = os.getenv(
        "SHT45_CHECK_ON_STARTUP",
        "1"
    ).strip().lower() in {"1", "true", "yes", "on"}

    SHT45_STATUS_CHECK_INTERVAL_SECONDS = float(
        os.getenv("SHT45_STATUS_CHECK_INTERVAL_SECONDS", "15")
    )


    # ======================================
    # ESP32 CONTROLLER CONFIGURATION
    # ======================================

    ESP32_API_TOKEN = os.getenv(
        "ESP32_API_TOKEN",
        ""
    )

    CONTROLLER_STALE_SECONDS = int(
        os.getenv(
            "CONTROLLER_STALE_SECONDS",
            "20"
        )
    )