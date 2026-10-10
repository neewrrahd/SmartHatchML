
"""
SmartHatch SHT45 Environmental Monitoring

Architecture:
    XH-W3001 -> Independent heater control
    SHT45 -> Raspberry Pi environmental monitoring

Modes:
    hardware - Reads the actual SHT45
    demo     - Uses simulated readings

This module does NOT control the heater.
"""

import json
import os

from pathlib import Path
from datetime import datetime


PROJECT_DIR = Path(__file__).resolve().parents[1]

CONFIG_PATH = (
    PROJECT_DIR
    / "config"
    / "environment.json"
)


def get_timestamp():
    return datetime.now().astimezone().isoformat(
        timespec="seconds"
    )


def load_config():
    with open(CONFIG_PATH, "r") as file:
        return json.load(file)


def get_sensor_mode():
    config = load_config()

    return os.getenv(
        "SMARTHATCH_SENSOR_MODE",
        config.get("sensor_mode", "hardware")
    ).strip().lower()


def read_hardware():
    """
    Read the actual SHT45 using Raspberry Pi I2C.

    Required libraries:
        adafruit-circuitpython-sht4x
        adafruit-blinka
    """

    try:
        import board
        import adafruit_sht4x

        i2c = board.I2C()

        sensor = adafruit_sht4x.SHT4x(i2c)

        temperature = float(
            sensor.temperature
        )

        humidity = float(
            sensor.relative_humidity
        )

        return {
            "success": True,
            "mode": "hardware",
            "status": "connected",
            "source": "SHT45",
            "temperature_c": round(
                temperature, 2
            ),
            "humidity_percent": round(
                humidity, 2
            ),
            "measured_at": get_timestamp(),
            "message": "Real SHT45 reading"
        }

    except Exception as error:
        return {
            "success": False,
            "mode": "hardware",
            "status": "unavailable",
            "source": "SHT45",
            "temperature_c": None,
            "humidity_percent": None,
            "measured_at": None,
            "message": (
                f"{type(error).__name__}: {error}"
            )
        }


def read_demo():
    """
    Development-only simulated sensor values.

    These values must never be presented
    as real sensor measurements.
    """

    return {
        "success": True,
        "mode": "demo",
        "status": "simulated",
        "source": "SIMULATED_SHT45",
        "temperature_c": 37.6,
        "humidity_percent": 60.0,
        "measured_at": get_timestamp(),
        "message": (
            "SIMULATED DATA - NOT A REAL SENSOR READING"
        )
    }


def get_environment_reading():
    mode = get_sensor_mode()

    if mode == "hardware":
        return read_hardware()

    if mode == "demo":
        return read_demo()

    raise ValueError(
        f"Unsupported sensor mode: {mode}"
    )


if __name__ == "__main__":
    reading = get_environment_reading()

    print()
    print("=== SmartHatch Environmental Sensor ===")
    print()

    print(
        json.dumps(
            reading,
            indent=4
        )
    )

    print()
    print("Heater Controller: XH-W3001")
    print("Heater Control: Independent")
