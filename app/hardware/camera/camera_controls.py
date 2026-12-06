import re
import shutil
import subprocess
from pathlib import Path

from app.hardware.camera.camera_service import (
    DEFAULT_DEVICE,
    CameraBusyError,
    CameraCaptureError,
    _CAMERA_LOCK
)


# ==========================================
# CAMERA CONTROL DEFINITIONS
# ==========================================

CAMERA_CONTROL_SPECS = {
    "brightness": {
        "kind": "integer",
        "min": -64,
        "max": 64,
        "default": 0
    },
    "contrast": {
        "kind": "integer",
        "min": 0,
        "max": 64,
        "default": 34
    },
    "saturation": {
        "kind": "integer",
        "min": 0,
        "max": 128,
        "default": 64
    },
    "hue": {
        "kind": "integer",
        "min": -40,
        "max": 40,
        "default": 0
    },
    "white_balance_automatic": {
        "kind": "boolean",
        "default": 1
    },
    "gamma": {
        "kind": "integer",
        "min": 72,
        "max": 500,
        "default": 110
    },
    "gain": {
        "kind": "integer",
        "min": 0,
        "max": 100,
        "default": 0
    },
    "power_line_frequency": {
        "kind": "menu",
        "options": {
            0: "Disabled",
            1: "50 Hz",
            2: "60 Hz"
        },
        "default": 1
    },
    "white_balance_temperature": {
        "kind": "integer",
        "min": 2800,
        "max": 6500,
        "default": 4600
    },
    "sharpness": {
        "kind": "integer",
        "min": 0,
        "max": 6,
        "default": 3
    },
    "backlight_compensation": {
        "kind": "integer",
        "min": 0,
        "max": 6,
        "default": 3
    },
    "auto_exposure": {
        "kind": "menu",
        "options": {
            1: "Manual Mode",
            3: "Aperture Priority Mode"
        },
        "default": 3
    },
    "exposure_time_absolute": {
        "kind": "integer",
        "min": 1,
        "max": 5000,
        "default": 157
    },
    "exposure_dynamic_framerate": {
        "kind": "boolean",
        "default": 0
    }
}


CONTROL_ORDER = tuple(CAMERA_CONTROL_SPECS.keys())

DEFAULT_CONTROL_TIMEOUT = 10


# ==========================================
# CAMERA CONTROL VALIDATION
# ==========================================

def _validate_timeout(timeout):

    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or timeout <= 0
    ):
        raise ValueError(
            "Camera control timeout must be positive."
        )


def _validate_controls(controls):
    """
    Validate and normalize requested camera controls.

    Unknown parameters, unsupported menu values,
    invalid types, and out-of-range values are rejected.
    """

    if not isinstance(controls, dict):
        raise ValueError(
            "Camera controls must be provided as an object."
        )

    if not controls:
        raise ValueError(
            "At least one camera parameter must be provided."
        )

    validated = {}

    for name, value in controls.items():

        if name not in CAMERA_CONTROL_SPECS:
            raise ValueError(
                f"Unsupported camera parameter: {name}"
            )

        specification = CAMERA_CONTROL_SPECS[name]
        kind = specification["kind"]

        # --------------------------------------
        # BOOLEAN CONTROLS
        # --------------------------------------

        if kind == "boolean":

            if isinstance(value, bool):
                value = int(value)

            elif (
                not isinstance(value, int)
                or value not in (0, 1)
            ):
                raise ValueError(
                    f"{name} must be true, false, 0, or 1."
                )

        # --------------------------------------
        # INTEGER CONTROLS
        # --------------------------------------

        elif kind == "integer":

            if (
                isinstance(value, bool)
                or not isinstance(value, int)
            ):
                raise ValueError(
                    f"{name} must be an integer."
                )

            minimum = specification["min"]
            maximum = specification["max"]

            if not minimum <= value <= maximum:
                raise ValueError(
                    f"{name} must be between "
                    f"{minimum} and {maximum}."
                )

        # --------------------------------------
        # MENU CONTROLS
        # --------------------------------------

        elif kind == "menu":

            if (
                isinstance(value, bool)
                or not isinstance(value, int)
            ):
                raise ValueError(
                    f"{name} must be an integer menu value."
                )

            if value not in specification["options"]:
                raise ValueError(
                    f"Invalid {name} value: {value}. "
                    f"Allowed values: "
                    f"{list(specification['options'].keys())}"
                )

        validated[name] = value

    # Maintain deterministic hardware setting order.

    return {
        name: validated[name]
        for name in CONTROL_ORDER
        if name in validated
    }


# ==========================================
# HARDWARE UTILITIES
# ==========================================

def _get_v4l2_executable():

    executable = shutil.which("v4l2-ctl")

    if executable is None:
        raise CameraCaptureError(
            "v4l2-ctl is not installed."
        )

    return executable


def _validate_camera_device(device):

    device_path = Path(device)

    if not device_path.exists():
        raise CameraCaptureError(
            f"Camera device not found: {device}"
        )

    return device_path


def _run_v4l2_command(
    command,
    timeout=DEFAULT_CONTROL_TIMEOUT
):
    """
    Execute v4l2-ctl and normalize hardware errors.
    """

    try:

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False
        )

    except subprocess.TimeoutExpired as error:

        raise CameraCaptureError(
            "Camera control operation timed out."
        ) from error

    except OSError as error:

        raise CameraCaptureError(
            f"Unable to execute v4l2-ctl: {error}"
        ) from error

    if result.returncode != 0:

        details = (
            result.stderr.strip()
            or result.stdout.strip()
            or "Unknown V4L2 error."
        )

        raise CameraCaptureError(
            f"Camera control operation failed: {details[:500]}"
        )

    return result.stdout


# ==========================================
# READ CAMERA CONTROLS
# ==========================================

def _parse_control_output(output):
    """
    Parse v4l2-ctl --get-ctrl output.

    Example:
        brightness: 0
        contrast: 34
    """

    values = {}

    pattern = re.compile(
        r"^\s*([a-zA-Z0-9_]+)\s*:\s*(-?\d+)",
        re.MULTILINE
    )

    for match in pattern.finditer(output):

        name = match.group(1)
        value = int(match.group(2))

        if name in CAMERA_CONTROL_SPECS:
            values[name] = value

    missing = [
        name
        for name in CONTROL_ORDER
        if name not in values
    ]

    if missing:
        raise CameraCaptureError(
            "Unable to read camera parameters: "
            + ", ".join(missing)
        )

    return values


def _read_controls_unlocked(
    device=DEFAULT_DEVICE,
    timeout=DEFAULT_CONTROL_TIMEOUT
):
    """
    Internal reader.

    Caller must already own _CAMERA_LOCK.
    """

    device_path = _validate_camera_device(device)
    executable = _get_v4l2_executable()

    control_names = ",".join(CONTROL_ORDER)

    command = [
        executable,
        "-d",
        str(device_path),
        f"--get-ctrl={control_names}"
    ]

    output = _run_v4l2_command(
        command,
        timeout
    )

    return _parse_control_output(output)


def get_camera_controls(
    device=DEFAULT_DEVICE,
    timeout=DEFAULT_CONTROL_TIMEOUT
):
    """
    Retrieve the current hardware camera settings.

    Refuses to access the webcam while another operation
    owns the shared camera lock.
    """

    _validate_timeout(timeout)

    if not _CAMERA_LOCK.acquire(blocking=False):
        raise CameraBusyError(
            "The camera is currently in use. "
            "Stop the live preview before reading settings."
        )

    try:

        return _read_controls_unlocked(
            device=device,
            timeout=timeout
        )

    finally:

        _CAMERA_LOCK.release()


# ==========================================
# CAMERA CONTROL CAPABILITIES
# ==========================================

def get_camera_control_capabilities():
    """
    Return supported settings and their hardware ranges.
    """

    capabilities = {}

    for name, specification in CAMERA_CONTROL_SPECS.items():

        item = {
            "kind": specification["kind"],
            "default": specification["default"]
        }

        if "min" in specification:
            item["min"] = specification["min"]

        if "max" in specification:
            item["max"] = specification["max"]

        if "options" in specification:

            item["options"] = [
                {
                    "value": value,
                    "label": label
                }
                for value, label
                in specification["options"].items()
            ]

        capabilities[name] = item

    return capabilities


# ==========================================
# WRITE CAMERA CONTROLS
# ==========================================

def _write_controls_unlocked(
    device,
    controls,
    timeout=DEFAULT_CONTROL_TIMEOUT
):
    """
    Internal hardware writer.

    Orders dependent settings correctly during both
    normal application and rollback.
    """

    device_path = _validate_camera_device(device)
    executable = _get_v4l2_executable()

    names = [
        name for name in CONTROL_ORDER
        if name in controls
    ]

    # Restore temperature before enabling automatic WB.
    if (
        "white_balance_automatic" in controls
        and controls.get("white_balance_automatic") == 1
        and "white_balance_temperature" in names
    ):
        names.remove("white_balance_temperature")
        index = names.index("white_balance_automatic")
        names.insert(index, "white_balance_temperature")

    # Restore exposure before switching to automatic mode.
    if (
        "auto_exposure" in controls
        and controls.get("auto_exposure") != 1
        and "exposure_time_absolute" in names
    ):
        names.remove("exposure_time_absolute")
        index = names.index("auto_exposure")
        names.insert(index, "exposure_time_absolute")

    settings = ",".join(
        f"{name}={controls[name]}"
        for name in names
    )

    command = [
        executable,
        "-d",
        str(device_path),
        f"--set-ctrl={settings}"
    ]

    _run_v4l2_command(
        command,
        timeout
    )

# ==========================================
# APPLY A COMPLETE CAMERA PROFILE
# ==========================================

def _write_control_profile_unlocked(
    device,
    controls,
    timeout=DEFAULT_CONTROL_TIMEOUT
):
    """
    Apply a complete profile while safely handling dependent controls.

    White-balance temperature is writable only in manual white-balance
    mode, and exposure time is writable only in manual exposure mode.
    The profile is therefore applied in three phases:

        1. Temporarily enable both manual modes.
        2. Apply all remaining values, including temperature and exposure.
        3. Restore the profile's requested automatic/manual modes.

    The caller must already own _CAMERA_LOCK.
    """

    mode_names = {
        "white_balance_automatic",
        "auto_exposure"
    }

    temporary_modes = {}

    if "white_balance_automatic" in controls:
        temporary_modes["white_balance_automatic"] = 0

    if "auto_exposure" in controls:
        temporary_modes["auto_exposure"] = 1

    if temporary_modes:
        _write_controls_unlocked(
            device,
            temporary_modes,
            timeout
        )

    dependent_and_image_controls = {
        name: value
        for name, value in controls.items()
        if name not in mode_names
    }

    if dependent_and_image_controls:
        _write_controls_unlocked(
            device,
            dependent_and_image_controls,
            timeout
        )

    final_modes = {
        name: controls[name]
        for name in CONTROL_ORDER
        if name in mode_names and name in controls
    }

    if final_modes:
        _write_controls_unlocked(
            device,
            final_modes,
            timeout
        )


# ==========================================
# V4L2 DRIVER-REPORTED DEFAULTS
# ==========================================

def get_camera_default_controls():
    """Return the UGREEN camera driver's reported default values."""

    return {
        name: specification["default"]
        for name, specification in CAMERA_CONTROL_SPECS.items()
    }


def restore_camera_defaults(
    overrides=None,
    device=DEFAULT_DEVICE,
    timeout=DEFAULT_CONTROL_TIMEOUT
):
    """
    Restore all supported controls to their V4L2-reported defaults.

    Optional validated overrides are merged over the default profile,
    allowing a staged reset plus manual dashboard adjustments.

    The operation is atomic with respect to the shared camera lock,
    verifies every value using hardware readback, and attempts to
    restore the previous settings if applying the profile fails.
    """

    _validate_timeout(timeout)

    target_controls = get_camera_default_controls()

    if overrides is not None:
        if not isinstance(overrides, dict):
            raise ValueError(
                "Camera default overrides must be provided as an object."
            )

        if overrides:
            target_controls.update(
                _validate_controls(overrides)
            )

    target_controls = _validate_controls(target_controls)

    if not _CAMERA_LOCK.acquire(blocking=False):
        raise CameraBusyError(
            "The camera is currently in use. "
            "Stop the live preview before restoring defaults."
        )

    try:

        current = _read_controls_unlocked(
            device=device,
            timeout=timeout
        )

        previous = {
            name: current[name]
            for name in target_controls
        }

        try:

            _write_control_profile_unlocked(
                device,
                target_controls,
                timeout
            )

            verified = _read_controls_unlocked(
                device=device,
                timeout=timeout
            )

            mismatches = {
                name: {
                    "expected": value,
                    "actual": verified[name]
                }
                for name, value in target_controls.items()
                if verified[name] != value
            }

            if mismatches:
                raise CameraCaptureError(
                    "Camera defaults verification failed: "
                    f"{mismatches}"
                )

        except Exception as apply_error:

            try:
                _write_control_profile_unlocked(
                    device,
                    previous,
                    timeout
                )

            except Exception as rollback_error:
                raise CameraCaptureError(
                    "Driver defaults could not be applied, "
                    "and restoring the previous camera settings "
                    f"also failed: {rollback_error}"
                ) from apply_error

            if isinstance(apply_error, CameraCaptureError):
                raise CameraCaptureError(
                    f"{apply_error} Previous settings restored."
                ) from apply_error

            raise CameraCaptureError(
                "Unable to restore driver-reported camera "
                f"defaults: {apply_error}. Previous settings restored."
            ) from apply_error

        return {
            "success": True,
            "device": str(device),
            "updated": list(target_controls.keys()),
            "controls": verified
        }

    finally:
        _CAMERA_LOCK.release()


# ==========================================
# DEPENDENT CONTROL VALIDATION
# ==========================================

def _validate_control_dependencies(
    requested,
    current
):
    """
    Ensure dependent settings are only changed
    when their corresponding modes are manual.
    """

    # --------------------------------------
    # WHITE BALANCE
    # --------------------------------------

    if "white_balance_temperature" in requested:

        automatic = requested.get(
            "white_balance_automatic",
            current["white_balance_automatic"]
        )

        if automatic == 1:
            raise ValueError(
                "Disable automatic white balance "
                "before changing white balance temperature."
            )

    # --------------------------------------
    # EXPOSURE
    # --------------------------------------

    if "exposure_time_absolute" in requested:

        exposure_mode = requested.get(
            "auto_exposure",
            current["auto_exposure"]
        )

        if exposure_mode != 1:
            raise ValueError(
                "Set auto_exposure to manual mode (1) "
                "before changing exposure time."
            )


# ==========================================
# APPLY CAMERA SETTINGS
# ==========================================

def set_camera_controls(
    controls,
    device=DEFAULT_DEVICE,
    timeout=DEFAULT_CONTROL_TIMEOUT
):
    """
    Apply one or more camera settings.

    Features:
        - Hardware range validation.
        - Shared camera lock.
        - Automatic/manual dependency validation.
        - Hardware readback verification.
        - Previous-value restoration on failure.

    The caller must stop live preview before applying
    settings because preview owns the physical camera.
    """

    _validate_timeout(timeout)

    requested = _validate_controls(controls)

    if not _CAMERA_LOCK.acquire(blocking=False):
        raise CameraBusyError(
            "The camera is currently in use. "
            "Stop the live preview before changing settings."
        )

    try:

        # Read current hardware configuration.

        current = _read_controls_unlocked(
            device=device,
            timeout=timeout
        )

        # Validate dependent parameters.

        _validate_control_dependencies(
            requested,
            current
        )

        # Save original values for rollback.

        previous = {
            name: current[name]
            for name in requested
        }

        # ----------------------------------
        # APPLY AND VERIFY
        # ----------------------------------

        try:

            _write_controls_unlocked(
                device,
                requested,
                timeout
            )

            verified = _read_controls_unlocked(
                device,
                timeout
            )

            mismatches = {
                name: {
                    "expected": value,
                    "actual": verified[name]
                }
                for name, value in requested.items()
                if verified[name] != value
            }

            if mismatches:
                raise CameraCaptureError(
                    f"Camera settings verification failed: "
                    f"{mismatches}"
                )

        except Exception as apply_error:

            # Attempt to restore previous values.

            try:

                _write_controls_unlocked(
                    device,
                    previous,
                    timeout
                )

            except Exception as rollback_error:

                raise CameraCaptureError(
                    "Camera settings could not be applied, "
                    "and restoring the previous settings "
                    f"also failed: {rollback_error}"
                ) from apply_error

            if isinstance(apply_error, CameraCaptureError):

                raise CameraCaptureError(
                    f"{apply_error} Previous settings restored."
                ) from apply_error

            raise CameraCaptureError(
                f"Unable to apply camera settings: {apply_error}. "
                "Previous settings restored."
            ) from apply_error

        return {
            "success": True,
            "device": str(device),
            "updated": list(requested.keys()),
            "controls": verified
        }

    finally:

        _CAMERA_LOCK.release()
