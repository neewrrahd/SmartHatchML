import pytest

from flask import Flask

from app.hardware.camera.camera_service import (
    CameraBusyError,
    CameraCaptureError
)

from app.routes import camera as camera_routes


# ==========================================
# TEST APPLICATION
# ==========================================

@pytest.fixture
def client():

    app = Flask(__name__)

    app.config["TESTING"] = True

    app.register_blueprint(
        camera_routes.camera_bp
    )

    return app.test_client()


# ==========================================
# SAMPLE CAMERA DATA
# ==========================================

SAMPLE_CONTROLS = {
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
    "backlight_compensation": 0,
    "auto_exposure": 1,
    "exposure_time_absolute": 60,
    "exposure_dynamic_framerate": 0
}


SAMPLE_CAPABILITIES = {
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
    }
}


# ==========================================
# TEST 1: GET CURRENT CAMERA SETTINGS
# ==========================================

def test_get_camera_controls(
    client,
    monkeypatch
):

    monkeypatch.setattr(
        camera_routes,
        "get_camera_controls",
        lambda **kwargs: SAMPLE_CONTROLS
    )

    response = client.get(
        "/api/candling/camera/controls"
    )

    data = response.get_json()

    assert response.status_code == 200

    assert data["success"] is True

    assert data["device"] == "/dev/video0"

    assert data["controls"] == SAMPLE_CONTROLS


# ==========================================
# TEST 2: GET CAMERA CAPABILITIES
# ==========================================

def test_get_camera_capabilities(
    client,
    monkeypatch
):

    monkeypatch.setattr(
        camera_routes,
        "get_camera_control_capabilities",
        lambda: SAMPLE_CAPABILITIES
    )

    response = client.get(
        "/api/candling/camera/controls/capabilities"
    )

    data = response.get_json()

    assert response.status_code == 200

    assert data["success"] is True

    assert data["capabilities"] == SAMPLE_CAPABILITIES


# ==========================================
# TEST 3: APPLY CAMERA SETTINGS
# ==========================================

def test_apply_camera_controls(
    client,
    monkeypatch
):

    requested_controls = {
        "brightness": 15,
        "contrast": 40
    }

    expected_result = {
        "success": True,
        "device": "/dev/video0",
        "updated": [
            "brightness",
            "contrast"
        ],
        "controls": {
            **SAMPLE_CONTROLS,
            **requested_controls
        }
    }

    def mock_set_controls(
        controls,
        device,
        timeout
    ):

        assert controls == requested_controls

        assert device == "/dev/video0"

        assert timeout == 10

        return expected_result

    monkeypatch.setattr(
        camera_routes,
        "set_camera_controls",
        mock_set_controls
    )

    response = client.post(
        "/api/candling/camera/controls",
        json={
            "controls": requested_controls
        }
    )

    data = response.get_json()

    assert response.status_code == 200

    assert data["success"] is True

    assert data["updated"] == [
        "brightness",
        "contrast"
    ]

    assert data["controls"]["brightness"] == 15


# ==========================================
# TEST 4: INVALID JSON REQUEST
# ==========================================

def test_reject_invalid_json(
    client
):

    response = client.post(
        "/api/candling/camera/controls",
        data="invalid-json",
        content_type="application/json"
    )

    assert response.status_code == 400

    assert response.get_json()["success"] is False


# ==========================================
# TEST 5: MISSING CONTROLS OBJECT
# ==========================================

def test_reject_missing_controls(
    client
):

    response = client.post(
        "/api/candling/camera/controls",
        json={}
    )

    assert response.status_code == 400


# ==========================================
# TEST 6: INVALID CONTROLS TYPE
# ==========================================

def test_reject_invalid_controls_type(
    client
):

    response = client.post(
        "/api/candling/camera/controls",
        json={
            "controls": "brightness"
        }
    )

    assert response.status_code == 400


# ==========================================
# TEST 7: CAMERA BUSY WHEN READING
# ==========================================

def test_camera_busy_when_reading(
    client,
    monkeypatch
):

    def mock_busy(**kwargs):

        raise CameraBusyError(
            "The camera is currently in use."
        )

    monkeypatch.setattr(
        camera_routes,
        "get_camera_controls",
        mock_busy
    )

    response = client.get(
        "/api/candling/camera/controls"
    )

    assert response.status_code == 409


# ==========================================
# TEST 8: CAMERA BUSY WHEN APPLYING
# ==========================================

def test_camera_busy_when_applying(
    client,
    monkeypatch
):

    def mock_busy(**kwargs):

        raise CameraBusyError(
            "Stop the live preview before changing settings."
        )

    monkeypatch.setattr(
        camera_routes,
        "set_camera_controls",
        mock_busy
    )

    response = client.post(
        "/api/candling/camera/controls",
        json={
            "controls": {
                "brightness": 10
            }
        }
    )

    assert response.status_code == 409


# ==========================================
# TEST 9: INVALID CAMERA PARAMETER
# ==========================================

def test_reject_invalid_camera_parameter(
    client,
    monkeypatch
):

    def mock_invalid(**kwargs):

        raise ValueError(
            "Unsupported camera parameter: invalid_control"
        )

    monkeypatch.setattr(
        camera_routes,
        "set_camera_controls",
        mock_invalid
    )

    response = client.post(
        "/api/candling/camera/controls",
        json={
            "controls": {
                "invalid_control": 10
            }
        }
    )

    assert response.status_code == 400


# ==========================================
# TEST 10: HARDWARE ERROR WHEN READING
# ==========================================

def test_camera_hardware_error_when_reading(
    client,
    monkeypatch
):

    def mock_error(**kwargs):

        raise CameraCaptureError(
            "Camera device unavailable."
        )

    monkeypatch.setattr(
        camera_routes,
        "get_camera_controls",
        mock_error
    )

    response = client.get(
        "/api/candling/camera/controls"
    )

    assert response.status_code == 503


# ==========================================
# TEST 11: HARDWARE ERROR WHEN APPLYING
# ==========================================

def test_camera_hardware_error_when_applying(
    client,
    monkeypatch
):

    def mock_error(**kwargs):

        raise CameraCaptureError(
            "Unable to apply camera settings."
        )

    monkeypatch.setattr(
        camera_routes,
        "set_camera_controls",
        mock_error
    )

    response = client.post(
        "/api/candling/camera/controls",
        json={
            "controls": {
                "brightness": 10
            }
        }
    )

    assert response.status_code == 503


# ==========================================
# TEST 12: VERIFY CAMERA DEVICE CONFIGURATION
# ==========================================

def test_camera_device_configuration(
    client,
    monkeypatch
):

    monkeypatch.setitem(
        camera_routes.current_app.config
        if False else {},
        "unused",
        None
    )

    # The default device should be returned
    # when no environment override is configured.

    monkeypatch.setattr(
        camera_routes,
        "get_camera_controls",
        lambda **kwargs: SAMPLE_CONTROLS
    )

    response = client.get(
        "/api/candling/camera/controls"
    )

    assert response.status_code == 200

    assert response.get_json()["device"] == "/dev/video0"