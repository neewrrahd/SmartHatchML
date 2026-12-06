from pathlib import Path
import shutil
import subprocess
from threading import Lock, Timer
from uuid import uuid4

from PIL import Image


# ==========================================
# CAMERA CONFIGURATION
# ==========================================

DEFAULT_DEVICE = "/dev/video0"

DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080
DEFAULT_FPS = 5

DEFAULT_PREVIEW_WIDTH = 1280
DEFAULT_PREVIEW_HEIGHT = 720
DEFAULT_PREVIEW_FPS = 10

DEFAULT_SKIP_FRAMES = 5
DEFAULT_TIMEOUT = 30

DEFAULT_STREAM_ATTACH_TIMEOUT = 15

# One lock protects physical camera access across both capture and preview.
_CAMERA_LOCK = Lock()

# This lock protects the active preview record.
_STREAM_STATE_LOCK = Lock()

_ACTIVE_STREAM = None


# ==========================================
# CAMERA EXCEPTIONS
# ==========================================

class CameraCaptureError(RuntimeError):
    """Raised when webcam acquisition or streaming fails."""


class CameraBusyError(CameraCaptureError):
    """Raised when another operation currently owns the camera."""


# ==========================================
# INTERNAL STREAM HELPERS
# ==========================================

def _close_process_pipes(process):
    """Close FFmpeg pipes without allowing cleanup errors to escape."""

    if process is None:
        return

    for pipe in (process.stdout, process.stderr):
        if pipe is None:
            continue

        try:
            pipe.close()
        except (OSError, ValueError):
            pass


def _terminate_process(process):
    """Terminate FFmpeg, escalating to kill if it does not exit."""

    if process is None:
        return

    try:
        if process.poll() is None:
            process.terminate()

            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)

    except (OSError, ProcessLookupError, subprocess.SubprocessError):
        try:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)
        except (OSError, ProcessLookupError, subprocess.SubprocessError):
            pass

    finally:
        _close_process_pipes(process)


def _take_active_stream(
    process=None,
    stream_id=None,
    only_if_unattached=False
):
    """
    Atomically take ownership of the active stream record.

    Removing the record under _STREAM_STATE_LOCK ensures only one
    cleanup caller can release the physical camera lock.
    """

    global _ACTIVE_STREAM

    with _STREAM_STATE_LOCK:

        record = _ACTIVE_STREAM

        if record is None:
            return None

        if process is not None and record["process"] is not process:
            return None

        if stream_id is not None and record["stream_id"] != stream_id:
            return None

        if only_if_unattached and record["attached"]:
            return None

        _ACTIVE_STREAM = None

        timer = record.get("attach_timer")
        if timer is not None:
            timer.cancel()

        return record


def _finish_stream_record(record):
    """Terminate a taken stream record and release camera ownership once."""

    if record is None:
        return False

    try:
        _terminate_process(record["process"])
    finally:
        # The record was removed atomically before this point.
        # Therefore only this cleanup caller can release the lock.
        try:
            _CAMERA_LOCK.release()
        except RuntimeError:
            # Defensive guard: never let duplicate cleanup crash Flask.
            pass

    return True


def _expire_unattached_stream(stream_id):
    """Release a preview reservation if the browser never attaches."""

    record = _take_active_stream(
        stream_id=stream_id,
        only_if_unattached=True
    )

    if record is not None:
        _finish_stream_record(record)


# ==========================================
# STILL IMAGE CAPTURE
# ==========================================

def capture_image(
    destination_path,
    device=DEFAULT_DEVICE,
    width=DEFAULT_WIDTH,
    height=DEFAULT_HEIGHT,
    fps=DEFAULT_FPS,
    skip_frames=DEFAULT_SKIP_FRAMES,
    timeout=DEFAULT_TIMEOUT
):
    """
    Capture and validate one JPEG image using v4l2-ctl.

    The same physical-camera lock is used by preview and capture.
    """

    destination_path = Path(destination_path).resolve()
    device_path = Path(device)

    if width <= 0 or height <= 0:
        raise ValueError("Camera resolution must be positive.")

    if fps <= 0:
        raise ValueError("Camera FPS must be positive.")

    if skip_frames < 0:
        raise ValueError("Frame skip cannot be negative.")

    if timeout <= 0:
        raise ValueError("Camera timeout must be positive.")

    executable = shutil.which("v4l2-ctl")

    if executable is None:
        raise CameraCaptureError("v4l2-ctl is not installed.")

    if not device_path.exists():
        raise CameraCaptureError(
            f"Camera device not found: {device}"
        )

    destination_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    destination_path.unlink(missing_ok=True)

    command = [
        executable,
        "-d",
        str(device_path),
        (
            f"--set-fmt-video="
            f"width={width},"
            f"height={height},"
            f"pixelformat=MJPG"
        ),
        f"--set-parm={fps}",
        "--stream-mmap=3",
        f"--stream-skip={skip_frames}",
        "--stream-count=1",
        f"--stream-to={destination_path}"
    ]

    if not _CAMERA_LOCK.acquire(timeout=10):
        raise CameraBusyError(
            "The camera is currently in use. "
            "Stop the live preview before capturing."
        )

    try:
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False
            )

        except subprocess.TimeoutExpired as error:
            destination_path.unlink(missing_ok=True)
            raise CameraCaptureError(
                "Camera capture timed out."
            ) from error

        except OSError as error:
            destination_path.unlink(missing_ok=True)
            raise CameraCaptureError(
                f"Unable to execute camera capture: {error}"
            ) from error

    finally:
        _CAMERA_LOCK.release()

    if result.returncode != 0:
        destination_path.unlink(missing_ok=True)

        details = (
            result.stderr.strip()
            or result.stdout.strip()
            or "Unknown camera error."
        )

        raise CameraCaptureError(
            f"Camera capture failed: {details[:500]}"
        )

    if (
        not destination_path.is_file()
        or destination_path.stat().st_size == 0
    ):
        destination_path.unlink(missing_ok=True)
        raise CameraCaptureError(
            "Camera did not produce a valid image file."
        )

    try:
        with Image.open(destination_path) as image:
            image.verify()

        with Image.open(destination_path) as image:
            actual_width, actual_height = image.size
            image_format = image.format

        if image_format != "JPEG":
            raise CameraCaptureError(
                "Camera output is not a JPEG image."
            )

        if (actual_width, actual_height) != (width, height):
            raise CameraCaptureError(
                "Unexpected camera resolution: "
                f"{actual_width}x{actual_height}. "
                f"Expected {width}x{height}."
            )

    except CameraCaptureError:
        destination_path.unlink(missing_ok=True)
        raise

    except Exception as error:
        destination_path.unlink(missing_ok=True)
        raise CameraCaptureError(
            f"Captured image validation failed: {error}"
        ) from error

    return {
        "success": True,
        "device": str(device_path),
        "image_path": str(destination_path),
        "width": actual_width,
        "height": actual_height,
        "format": image_format,
        "fps": fps,
        "size_bytes": destination_path.stat().st_size
    }


# ==========================================
# START LIVE CAMERA STREAM
# ==========================================

def start_camera_stream(
    device=DEFAULT_DEVICE,
    width=DEFAULT_PREVIEW_WIDTH,
    height=DEFAULT_PREVIEW_HEIGHT,
    fps=DEFAULT_PREVIEW_FPS,
    stream_id=None,
    attach_timeout=DEFAULT_STREAM_ATTACH_TIMEOUT
):
    """
    Start one FFmpeg MJPEG preview and register its ownership.

    The camera remains locked until stop_camera_stream() takes
    and cleans up this exact stream record.
    """

    global _ACTIVE_STREAM

    device_path = Path(device)

    if width <= 0 or height <= 0:
        raise ValueError("Preview resolution must be positive.")

    if fps <= 0:
        raise ValueError("Preview FPS must be positive.")

    if attach_timeout <= 0:
        raise ValueError("Stream attach timeout must be positive.")

    executable = shutil.which("ffmpeg")

    if executable is None:
        raise CameraCaptureError("FFmpeg is not installed.")

    if not device_path.exists():
        raise CameraCaptureError(
            f"Camera device not found: {device}"
        )

    stream_id = str(stream_id or uuid4().hex)

    if not _CAMERA_LOCK.acquire(blocking=False):
        raise CameraBusyError(
            "The camera is already being used by another "
            "preview or capture process."
        )

    process = None
    record_registered = False

    command = [
        executable,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-f",
        "v4l2",
        "-input_format",
        "mjpeg",
        "-video_size",
        f"{width}x{height}",
        "-framerate",
        str(fps),
        "-i",
        str(device_path),
        "-an",
        "-c:v",
        "copy",
        "-f",
        "mjpeg",
        "pipe:1"
    ]

    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0
        )

        timer = Timer(
            attach_timeout,
            _expire_unattached_stream,
            args=(stream_id,)
        )
        timer.daemon = True

        with _STREAM_STATE_LOCK:
            if _ACTIVE_STREAM is not None:
                raise CameraBusyError(
                    "Another camera preview is already registered."
                )

            _ACTIVE_STREAM = {
                "stream_id": stream_id,
                "process": process,
                "attached": False,
                "attach_timer": timer
            }

            record_registered = True

        timer.start()

        return process

    except Exception as error:
        if record_registered:
            record = _take_active_stream(
                process=process,
                stream_id=stream_id
            )
            if record is not None:
                _finish_stream_record(record)
        else:
            _terminate_process(process)
            try:
                _CAMERA_LOCK.release()
            except RuntimeError:
                pass

        if isinstance(error, CameraCaptureError):
            raise

        raise CameraCaptureError(
            f"Unable to start camera preview: {error}"
        ) from error


# ==========================================
# ATTACH BROWSER TO ACTIVE STREAM
# ==========================================

def attach_camera_stream(stream_id):
    """Allow exactly one browser response to consume a stream."""

    with _STREAM_STATE_LOCK:
        record = _ACTIVE_STREAM

        if record is None or record["stream_id"] != stream_id:
            raise CameraCaptureError(
                "Camera preview session was not found or has expired."
            )

        if record["attached"]:
            raise CameraCaptureError(
                "This camera preview already has an active connection."
            )

        record["attached"] = True

        timer = record.get("attach_timer")
        if timer is not None:
            timer.cancel()

        return record["process"]


# ==========================================
# READ MJPEG FRAMES
# ==========================================

def iter_camera_frames(process):
    """
    Extract individual JPEG frames from FFmpeg stdout.
    """

    if process.stdout is None:
        raise CameraCaptureError(
            "Camera stream output is unavailable."
        )

    buffer = bytearray()
    jpeg_start = b"\xff\xd8"
    jpeg_end = b"\xff\xd9"
    maximum_buffer_size = 10 * 1024 * 1024

    while True:
        try:
            chunk = process.stdout.read(4096)
        except (OSError, ValueError):
            break

        if not chunk:
            break

        buffer.extend(chunk)

        while True:
            start = buffer.find(jpeg_start)

            if start < 0:
                if len(buffer) > 1:
                    del buffer[:-1]
                break

            if start > 0:
                del buffer[:start]

            end = buffer.find(jpeg_end, 2)

            if end < 0:
                if len(buffer) > maximum_buffer_size:
                    last_start = buffer.rfind(jpeg_start, 2)

                    if last_start > 0:
                        del buffer[:last_start]
                    else:
                        buffer.clear()
                break

            frame = bytes(buffer[:end + 2])
            del buffer[:end + 2]

            yield frame

    return_code = process.poll()

    if return_code is None:
        try:
            return_code = process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            return_code = None

    if return_code not in (0, None):
        raise CameraCaptureError(
            "FFmpeg camera stream stopped unexpectedly."
        )


# ==========================================
# STOP LIVE CAMERA STREAM
# ==========================================

def stop_camera_stream(process=None, stream_id=None):
    """
    Stop one specific stream and release camera ownership once.

    Safe to call repeatedly from the stop endpoint, response
    cleanup callback, stream generator, or browser disconnect.
    """

    if process is None and stream_id is None:
        return False

    record = _take_active_stream(
        process=process,
        stream_id=stream_id
    )

    if record is None:
        return False

    return _finish_stream_record(record)
