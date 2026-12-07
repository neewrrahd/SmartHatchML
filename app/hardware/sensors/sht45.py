"""Low-level driver for the Sensirion SHT4x/SHT45 temperature and humidity sensor.

Uses the high-precision, no-heater measurement command (0xFD).
The smbus2 dependency is imported lazily so the rest of SmartHatchML and
hardware-independent tests can run when the sensor is not connected.
"""

import time
from threading import Lock


DEFAULT_I2C_ADDRESS = 0x44
MEASURE_HIGH_PRECISION_COMMAND = 0xFD
MEASUREMENT_FRAME_LENGTH = 6

_I2C_TRANSACTION_LOCK = Lock()


class SHT45Error(Exception):
    """Base exception for SHT45 sensor errors."""


class SHT45UnavailableError(SHT45Error):
    """Raised when the I2C device or smbus2 transport is unavailable."""


class SHT45CommunicationError(SHT45Error):
    """Raised when an I2C transaction or response is invalid."""


class SHT45CRCError(SHT45CommunicationError):
    """Raised when a measurement word fails its CRC check."""


def calculate_crc8(data):
    """Calculate the SHT4x CRC-8 (polynomial 0x31, initial value 0xFF)."""
    crc = 0xFF

    for byte in data:
        crc ^= int(byte)

        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x31) & 0xFF
            else:
                crc = (crc << 1) & 0xFF

    return crc


def decode_measurement(frame):
    """Validate and convert a six-byte SHT4x measurement frame."""
    payload = bytes(frame)

    if len(payload) != MEASUREMENT_FRAME_LENGTH:
        raise SHT45CommunicationError(
            f"Expected 6 measurement bytes, received {len(payload)}."
        )

    temperature_word = payload[0:2]
    humidity_word = payload[3:5]

    if calculate_crc8(temperature_word) != payload[2]:
        raise SHT45CRCError("Temperature measurement CRC validation failed.")

    if calculate_crc8(humidity_word) != payload[5]:
        raise SHT45CRCError("Humidity measurement CRC validation failed.")

    raw_temperature = (payload[0] << 8) | payload[1]
    raw_humidity = (payload[3] << 8) | payload[4]

    temperature_c = -45.0 + (175.0 * raw_temperature / 65535.0)
    humidity_percent = -6.0 + (125.0 * raw_humidity / 65535.0)

    # Sensirion's conversion formula can produce values slightly outside
    # the physical relative-humidity range. Clamp only the reported RH.
    humidity_percent = max(0.0, min(100.0, humidity_percent))

    return {
        "temperature_c": round(temperature_c, 2),
        "humidity_percent": round(humidity_percent, 2),
        "raw_temperature": raw_temperature,
        "raw_humidity": raw_humidity,
    }


class SHT45Sensor:
    """Read high-precision temperature and relative humidity over I2C."""

    def __init__(
        self,
        bus_number=1,
        address=DEFAULT_I2C_ADDRESS,
        measurement_delay=0.01,
        bus_factory=None,
        message_factory=None,
        sleep_function=None,
    ):
        if not isinstance(bus_number, int) or bus_number < 0:
            raise ValueError("I2C bus number must be a non-negative integer.")

        if not isinstance(address, int) or not 0x08 <= address <= 0x77:
            raise ValueError("I2C address must be a valid 7-bit address.")

        if measurement_delay < 0:
            raise ValueError("Measurement delay cannot be negative.")

        self.bus_number = bus_number
        self.address = address
        self.measurement_delay = float(measurement_delay)
        self._bus_factory = bus_factory
        self._message_factory = message_factory
        self._sleep = sleep_function or time.sleep

    def _resolve_transport(self):
        bus_factory = self._bus_factory
        message_factory = self._message_factory

        if bus_factory is None or message_factory is None:
            try:
                from smbus2 import SMBus, i2c_msg
            except ImportError as error:
                raise SHT45UnavailableError(
                    "The smbus2 package is not installed. "
                    "Install it with: pip install smbus2"
                ) from error

            if bus_factory is None:
                bus_factory = SMBus

            if message_factory is None:
                message_factory = i2c_msg

        return bus_factory, message_factory

    def read_measurement(self):
        """Perform a serialized high-precision measurement."""
        with _I2C_TRANSACTION_LOCK:
            return self._read_measurement_locked()

    def _read_measurement_locked(self):
        """Perform the actual command, wait, and read sequence."""
        bus = None

        try:
            bus_factory, message_factory = self._resolve_transport()
            bus = bus_factory(self.bus_number)

            command = message_factory.write(
                self.address,
                [MEASURE_HIGH_PRECISION_COMMAND]
            )
            bus.i2c_rdwr(command)

            self._sleep(self.measurement_delay)

            response = message_factory.read(
                self.address,
                MEASUREMENT_FRAME_LENGTH
            )
            bus.i2c_rdwr(response)

            frame = bytes(response)

        except SHT45Error:
            raise

        except OSError as error:
            raise SHT45UnavailableError(
                f"Unable to communicate with the SHT45 on I2C bus "
                f"{self.bus_number} at address 0x{self.address:02X}: {error}"
            ) from error

        except Exception as error:
            raise SHT45CommunicationError(
                f"SHT45 I2C communication failed: {error}"
            ) from error

        finally:
            if bus is not None:
                try:
                    bus.close()
                except Exception:
                    pass

        return decode_measurement(frame)
