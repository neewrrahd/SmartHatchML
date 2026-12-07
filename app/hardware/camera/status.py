"""Camera device availability checks for SmartHatchML."""

import os
import stat
from pathlib import Path


def get_camera_status(device="/dev/video0"):
    """
    Check whether the configured camera device is available.

    This checks the Linux video device node and the application's
    read/write permissions. It does not start or stop a camera stream.
    """

    if not isinstance(device, (str, Path)) or not str(device).strip():
        return "not_connected"

    device_path = Path(device)

    try:
        device_info = device_path.stat()

        # A V4L2 camera should be exposed as a character device.
        if not stat.S_ISCHR(device_info.st_mode):
            return "not_connected"

        # The Flask process must be able to access the device.
        if not os.access(device_path, os.R_OK | os.W_OK):
            return "not_connected"

        return "connected"

    except (OSError, ValueError):
        return "not_connected"
