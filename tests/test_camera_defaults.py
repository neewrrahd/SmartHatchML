"""Tests for UGREEN camera driver-default restoration."""

import pytest

from app.hardware.camera import camera_controls as camera


class FakeCameraLock:
    def __init__(self, available=True):
        self.available = available
        self.acquired = False
        self.release_count = 0

    def acquire(self, blocking=False):
        if not self.available or self.acquired:
            return False
        self.acquired = True
        return True

    def release(self):
        if self.acquired:
            self.acquired = False
            self.release_count += 1


def reported_defaults():
    return {
        "brightness": 0,
        "contrast": 34,
        "saturation": 64,
        "hue": 0,
        "white_balance_automatic": 1,
        "gamma": 110,
        "gain": 0,
        "power_line_frequency": 1,
        "white_balance_temperature": 4600,
        "sharpness": 3,
        "backlight_compensation": 3,
        "auto_exposure": 3,
        "exposure_time_absolute": 157,
        "exposure_dynamic_framerate": 0,
    }


def non_default_settings():
    return {
        "brightness": 10,
        "contrast": 40,
        "saturation": 70,
        "hue": 5,
        "white_balance_automatic": 0,
        "gamma": 120,
        "gain": 8,
        "power_line_frequency": 2,
        "white_balance_temperature": 5200,
        "sharpness": 5,
        "backlight_compensation": 0,
        "auto_exposure": 1,
        "exposure_time_absolute": 60,
        "exposure_dynamic_framerate": 1,
    }


def test_camera_default_profile_matches_reported_ugreen_values():
    assert camera.get_camera_default_controls() == reported_defaults()


def test_restore_defaults_uses_safe_manual_then_default_mode_order(monkeypatch):
    state = non_default_settings()
    writes = []
    fake_lock = FakeCameraLock()

    monkeypatch.setattr(camera, "_CAMERA_LOCK", fake_lock)

    def fake_read(device, timeout):
        return dict(state)

    def fake_write(device, controls, timeout):
        writes.append(dict(controls))
        state.update(controls)

    monkeypatch.setattr(camera, "_read_controls_unlocked", fake_read)
    monkeypatch.setattr(camera, "_write_controls_unlocked", fake_write)

    result = camera.restore_camera_defaults(
        device="/dev/video-test",
        timeout=2
    )

    defaults = reported_defaults()
    mode_names = {"white_balance_automatic", "auto_exposure"}
    middle_phase = {
        name: value
        for name, value in defaults.items()
        if name not in mode_names
    }

    assert writes == [
        {
            "white_balance_automatic": 0,
            "auto_exposure": 1,
        },
        middle_phase,
        {
            "white_balance_automatic": 1,
            "auto_exposure": 3,
        },
    ]
    assert result["success"] is True
    assert result["device"] == "/dev/video-test"
    assert result["controls"] == defaults
    assert result["updated"] == list(defaults)
    assert state == defaults
    assert fake_lock.release_count == 1


def test_restore_defaults_rolls_back_if_hardware_readback_mismatches(
    monkeypatch
):
    state = non_default_settings()
    previous = dict(state)
    fake_lock = FakeCameraLock()
    read_count = 0

    monkeypatch.setattr(camera, "_CAMERA_LOCK", fake_lock)

    def fake_read(device, timeout):
        nonlocal read_count
        read_count += 1

        if read_count == 1:
            return dict(previous)

        if read_count == 2:
            mismatched = dict(state)
            mismatched["brightness"] = 99
            return mismatched

        return dict(state)

    def fake_write(device, controls, timeout):
        state.update(controls)

    monkeypatch.setattr(camera, "_read_controls_unlocked", fake_read)
    monkeypatch.setattr(camera, "_write_controls_unlocked", fake_write)

    with pytest.raises(
        camera.CameraCaptureError,
        match="Previous settings restored"
    ):
        camera.restore_camera_defaults(
            device="/dev/video-test",
            timeout=2
        )

    assert state == previous
    assert fake_lock.release_count == 1



def test_restore_defaults_merges_valid_manual_overrides(monkeypatch):
    state = non_default_settings()
    writes = []
    fake_lock = FakeCameraLock()
    monkeypatch.setattr(camera, "_CAMERA_LOCK", fake_lock)

    def fake_read(device, timeout):
        return dict(state)

    def fake_write(device, controls, timeout):
        writes.append(dict(controls))
        state.update(controls)

    monkeypatch.setattr(camera, "_read_controls_unlocked", fake_read)
    monkeypatch.setattr(camera, "_write_controls_unlocked", fake_write)

    result = camera.restore_camera_defaults(
        overrides={
            "brightness": 12,
            "white_balance_automatic": 0,
            "white_balance_temperature": 5200,
            "auto_exposure": 1,
            "exposure_time_absolute": 80,
        },
        device="/dev/video-test",
        timeout=2
    )

    expected = reported_defaults()
    expected.update({
        "brightness": 12,
        "white_balance_automatic": 0,
        "white_balance_temperature": 5200,
        "auto_exposure": 1,
        "exposure_time_absolute": 80,
    })

    assert result["controls"] == expected
    assert state == expected
    assert writes[0] == {
        "white_balance_automatic": 0,
        "auto_exposure": 1,
    }
    assert writes[-1] == {
        "white_balance_automatic": 0,
        "auto_exposure": 1,
    }


def test_restore_defaults_rejects_invalid_override(monkeypatch):
    fake_lock = FakeCameraLock()
    monkeypatch.setattr(camera, "_CAMERA_LOCK", fake_lock)

    with pytest.raises(ValueError, match="Unsupported camera parameter"):
        camera.restore_camera_defaults(
            overrides={"unknown_control": 1},
            device="/dev/video-test",
            timeout=2
        )

    assert fake_lock.release_count == 0

def test_restore_defaults_rejects_busy_camera_without_reading(monkeypatch):
    fake_lock = FakeCameraLock(available=False)
    monkeypatch.setattr(camera, "_CAMERA_LOCK", fake_lock)

    def unexpected_read(*args, **kwargs):
        pytest.fail("Camera settings should not be read while busy.")

    monkeypatch.setattr(
        camera,
        "_read_controls_unlocked",
        unexpected_read
    )

    with pytest.raises(camera.CameraBusyError):
        camera.restore_camera_defaults(
            device="/dev/video-test",
            timeout=2
        )

    assert fake_lock.release_count == 0
