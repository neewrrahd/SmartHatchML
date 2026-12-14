"""Raspberry Pi GPIO controller for the 12V candling LED MOSFET module.

The Pi GPIO only drives the MOSFET module's logic input. The 12V LED strip
must use its separate 12V supply and a verified common-ground arrangement.
This module does not switch or connect mains voltage.
"""

from threading import RLock


class CandlingLedError(RuntimeError):
    """Raised when the candling LED output cannot be controlled safely."""


_LOCK = RLock()
_FACTORY = None
_DEVICE = None
_PIN = None
_ACTIVE_HIGH = None


def initialize_candling_led(pin=17, active_high=True):
    """Initialize the GPIO output in the OFF state.

    GPIO Zero and lgpio are imported lazily so the application can still run
    in development/test environments without Raspberry Pi GPIO libraries.
    """
    global _FACTORY, _DEVICE, _PIN, _ACTIVE_HIGH

    if isinstance(pin, bool) or not isinstance(pin, int) or not 0 <= pin <= 27:
        raise ValueError("Candling LED GPIO must be a BCM GPIO number from 0 to 27.")

    with _LOCK:
        if _DEVICE is not None:
            if _PIN != pin or _ACTIVE_HIGH != bool(active_high):
                raise CandlingLedError(
                    "Candling LED GPIO is already initialized with different settings."
                )
            _DEVICE.off()
            return _DEVICE

        try:
            from gpiozero import OutputDevice
            from gpiozero.pins.lgpio import LGPIOFactory

            _FACTORY = LGPIOFactory(chip=0)
            _DEVICE = OutputDevice(
                pin,
                active_high=bool(active_high),
                initial_value=False,
                pin_factory=_FACTORY,
            )
            _PIN = pin
            _ACTIVE_HIGH = bool(active_high)
            _DEVICE.off()
            return _DEVICE

        except Exception as error:
            _DEVICE = None
            if _FACTORY is not None:
                try:
                    _FACTORY.close()
                except Exception:
                    pass
            _FACTORY = None
            _PIN = None
            _ACTIVE_HIGH = None
            raise CandlingLedError(
                "Unable to initialize the candling MOSFET GPIO. "
                "Check GPIO Zero, lgpio, permissions, and wiring."
            ) from error


def turn_candling_led_on(pin=17, active_high=True):
    """Switch the MOSFET logic output ON."""
    with _LOCK:
        device = initialize_candling_led(pin=pin, active_high=active_high)
        try:
            device.on()
        except Exception as error:
            try:
                device.off()
            except Exception:
                pass
            raise CandlingLedError("Unable to activate the candling LED output.") from error


def turn_candling_led_off():
    """Switch the MOSFET logic output OFF; safe to call repeatedly."""
    with _LOCK:
        if _DEVICE is None:
            return True
        try:
            _DEVICE.off()
            return True
        except Exception as error:
            raise CandlingLedError("Unable to switch the candling LED output OFF.") from error


def get_candling_led_state():
    """Return the last logical GPIO output state, or None if uninitialized."""
    with _LOCK:
        if _DEVICE is None:
            return None
        try:
            return bool(_DEVICE.value)
        except Exception as error:
            raise CandlingLedError("Unable to read the candling LED GPIO state.") from error


def close_candling_led():
    """Switch OFF and release GPIO resources during controlled shutdown."""
    global _FACTORY, _DEVICE, _PIN, _ACTIVE_HIGH

    with _LOCK:
        if _DEVICE is not None:
            try:
                _DEVICE.off()
                _DEVICE.close()
            finally:
                _DEVICE = None

        if _FACTORY is not None:
            try:
                _FACTORY.close()
            finally:
                _FACTORY = None

        _PIN = None
        _ACTIVE_HIGH = None
