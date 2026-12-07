"""SHT45 connection monitoring and automatic recovery detection."""

import logging
from math import isfinite
from threading import Lock
from time import monotonic

from app.hardware.sensors.sht45 import (
    SHT45Sensor,
    SHT45Error,
    SHT45UnavailableError,
)

from app.services.environment_service import (
    get_sht45_status,
    set_sht45_status,
)

logger = logging.getLogger(__name__)


class SHT45StatusMonitor:

    def __init__(
        self,
        bus_number=1,
        address=0x44,
        measurement_delay=0.01,
        check_interval_seconds=15.0,
        sensor_factory=None,
        monotonic_clock=monotonic,
    ):

        interval = float(check_interval_seconds)

        if not isfinite(interval) or interval <= 0:
            raise ValueError(
                "SHT45 status check interval must be greater than zero."
            )

        self.bus_number = bus_number
        self.address = address
        self.measurement_delay = measurement_delay
        self.check_interval_seconds = interval
        self.sensor_factory = sensor_factory
        self._monotonic = monotonic_clock

        self._lock = Lock()
        self._last_check_monotonic = None

    def check(self, force=False):

        if not isinstance(force, bool):
            raise ValueError("force must be a boolean.")

        with self._lock:

            now = self._monotonic()

            if (
                not force
                and self._last_check_monotonic is not None
                and now - self._last_check_monotonic
                < self.check_interval_seconds
            ):
                return get_sht45_status()

            try:

                factory = self.sensor_factory or SHT45Sensor

                sensor = factory(
                    bus_number=self.bus_number,
                    address=self.address,
                    measurement_delay=self.measurement_delay,
                )

                # Actual I2C measurement; never saved to the database.
                sensor.read_measurement()

                set_sht45_status("connected")

                logger.info(
                    "SHT45 connection verification successful."
                )

            except SHT45UnavailableError as error:

                set_sht45_status("not_connected")

                logger.warning(
                    "SHT45 unavailable: %s",
                    error
                )

            except SHT45Error as error:

                set_sht45_status("error")

                logger.warning(
                    "SHT45 communication error: %s",
                    error
                )

            except Exception:

                set_sht45_status("error")

                logger.exception(
                    "Unexpected SHT45 verification failure."
                )

            finally:

                self._last_check_monotonic = self._monotonic()

            return get_sht45_status()
