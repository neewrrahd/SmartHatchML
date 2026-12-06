import pytest

from app.hardware.sensors.sht45 import (
    SHT45Sensor,
    SHT45CRCError,
    SHT45CommunicationError,
    SHT45UnavailableError,
    calculate_crc8,
    decode_measurement,
)


def word_with_crc(value):
    word = [value >> 8, value & 0xFF]
    return word + [calculate_crc8(word)]


def valid_frame(temperature_raw=32768, humidity_raw=32768):
    return bytes(
        word_with_crc(temperature_raw) +
        word_with_crc(humidity_raw)
    )


class FakeMessage:
    def __init__(self, address, direction, data):
        self.address = address
        self.direction = direction
        self.buffer = bytearray(data)

    def __iter__(self):
        return iter(self.buffer)


class FakeMessageFactory:
    @staticmethod
    def write(address, data):
        return FakeMessage(address, "write", data)

    @staticmethod
    def read(address, length):
        return FakeMessage(address, "read", [0] * length)


class FakeBus:
    def __init__(self, frame):
        self.frame = bytes(frame)
        self.messages = []
        self.closed = False

    def i2c_rdwr(self, message):
        self.messages.append(message)

        if message.direction == "read":
            message.buffer[:] = self.frame

    def close(self):
        self.closed = True


def make_sensor(bus, sleeps=None):
    sleeps = sleeps if sleeps is not None else []

    return SHT45Sensor(
        bus_number=1,
        address=0x44,
        measurement_delay=0.01,
        bus_factory=lambda number: bus,
        message_factory=FakeMessageFactory,
        sleep_function=sleeps.append,
    )


def test_crc8_known_vector():
    assert calculate_crc8([0xBE, 0xEF]) == 0x92


def test_decode_valid_measurement():
    result = decode_measurement(valid_frame())

    assert result["temperature_c"] == pytest.approx(42.5, abs=0.01)
    assert result["humidity_percent"] == pytest.approx(56.5, abs=0.01)
    assert result["raw_temperature"] == 32768
    assert result["raw_humidity"] == 32768


def test_read_measurement_sends_high_precision_command_and_closes_bus():
    bus = FakeBus(valid_frame())
    sleeps = []

    result = make_sensor(bus, sleeps).read_measurement()

    assert result["temperature_c"] == pytest.approx(42.5, abs=0.01)
    assert result["humidity_percent"] == pytest.approx(56.5, abs=0.01)
    assert bytes(bus.messages[0]) == bytes([0xFD])
    assert bus.messages[0].address == 0x44
    assert bus.messages[1].direction == "read"
    assert bus.closed is True
    assert sleeps == [0.01]


def test_reject_temperature_crc_mismatch():
    frame = bytearray(valid_frame())
    frame[2] ^= 0xFF

    with pytest.raises(SHT45CRCError, match="Temperature"):
        decode_measurement(frame)


def test_reject_humidity_crc_mismatch():
    frame = bytearray(valid_frame())
    frame[5] ^= 0xFF

    with pytest.raises(SHT45CRCError, match="Humidity"):
        decode_measurement(frame)


def test_reject_short_measurement_frame():
    with pytest.raises(SHT45CommunicationError, match="Expected 6"):
        decode_measurement([1, 2, 3])


def test_relative_humidity_is_clamped_to_physical_range():
    low = decode_measurement(valid_frame(humidity_raw=0))
    high = decode_measurement(valid_frame(humidity_raw=65535))

    assert low["humidity_percent"] == 0.0
    assert high["humidity_percent"] == 100.0


def test_i2c_oserror_is_reported_as_sensor_unavailable():
    class BrokenBus:
        def i2c_rdwr(self, message):
            raise OSError("No such device")

        def close(self):
            pass

    sensor = make_sensor(BrokenBus())

    with pytest.raises(SHT45UnavailableError, match="Unable to communicate"):
        sensor.read_measurement()


def test_invalid_i2c_address_is_rejected():
    with pytest.raises(ValueError, match="7-bit"):
        SHT45Sensor(address=0x80)


def test_invalid_bus_number_is_rejected():
    with pytest.raises(ValueError, match="bus number"):
        SHT45Sensor(bus_number=-1)
