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
    # ENVIRONMENT DASHBOARD CONFIGURATION
    # ======================================

    ENVIRONMENT_POLL_INTERVAL_MS = int(
        os.getenv("ENVIRONMENT_POLL_INTERVAL_MS", "2000")
    )

    ENVIRONMENT_HISTORY_REFRESH_INTERVAL_MS = int(
        os.getenv("ENVIRONMENT_HISTORY_REFRESH_INTERVAL_MS", "30000")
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

    # ======================================
    # CANDLING HARDWARE / ESP32 INTERLOCK
    # ======================================

    # Keep the physical LED disabled by default. Enable only for a controlled
    # capture after the MOSFET input polarity and GPIO wiring are verified.
    CANDLING_LED_ENABLED = os.getenv(
        "CANDLING_LED_ENABLED",
        "0"
    ).strip().lower() in {"1", "true", "yes", "on"}

    CANDLING_LED_GPIO = int(
        os.getenv("CANDLING_LED_GPIO", "17")
    )

    CANDLING_LED_ACTIVE_HIGH = os.getenv(
        "CANDLING_LED_ACTIVE_HIGH",
        "1"
    ).strip().lower() in {"1", "true", "yes", "on"}

    CANDLING_LED_WARMUP_SECONDS = float(
        os.getenv("CANDLING_LED_WARMUP_SECONDS", "0.30")
    )

    # Candling capture is allowed only with the v2.1-hardened ESP32 build.
    # Keep this exact version in sync with the ESP32 firmware constant.
    CANDLING_REQUIRED_FIRMWARE_VERSION = os.getenv(
        "CANDLING_REQUIRED_FIRMWARE_VERSION",
        "0.9.1-dev"
    )

    CANDLING_INTERLOCK_ACK_TIMEOUT_SECONDS = float(
        os.getenv("CANDLING_INTERLOCK_ACK_TIMEOUT_SECONDS", "8")
    )

    ESP32_DEVICE_ID = os.getenv(
        "ESP32_DEVICE_ID",
        "SMARTHATCH_ESP32_001"
    )
