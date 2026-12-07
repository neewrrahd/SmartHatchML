import stat

from app.hardware.camera import status


def test_missing_camera_returns_not_connected(tmp_path):

    device = tmp_path / "video0"

    assert status.get_camera_status(device) == "not_connected"


def test_regular_file_is_not_a_camera(tmp_path):

    device = tmp_path / "video0"
    device.touch()

    assert status.get_camera_status(device) == "not_connected"


def test_available_camera_returns_connected(tmp_path, monkeypatch):

    device = tmp_path / "video0"
    device.touch()

    monkeypatch.setattr(
        status.stat,
        "S_ISCHR",
        lambda mode: True
    )

    monkeypatch.setattr(
        status.os,
        "access",
        lambda path, mode: True
    )

    assert status.get_camera_status(device) == "connected"


def test_camera_without_permissions_returns_not_connected(
    tmp_path,
    monkeypatch
):

    device = tmp_path / "video0"
    device.touch()

    monkeypatch.setattr(
        status.stat,
        "S_ISCHR",
        lambda mode: True
    )

    monkeypatch.setattr(
        status.os,
        "access",
        lambda path, mode: False
    )

    assert status.get_camera_status(device) == "not_connected"


def test_empty_camera_device_returns_not_connected():

    assert status.get_camera_status("") == "not_connected"
