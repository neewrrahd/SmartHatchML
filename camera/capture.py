"""
SmartHatch Camera Interface

Current mode:
    Mock camera capture using uploaded images.

Future mode:
    Raspberry Pi Camera Module capture.

The rest of SmartHatch should call capture_image()
instead of directly communicating with the camera.
"""

from pathlib import Path
from datetime import datetime
from uuid import uuid4
import shutil


PROJECT_DIR = Path.home() / "SmartHatchML"

UPLOAD_DIR = PROJECT_DIR / "captures" / "uploads"
CAMERA_DIR = PROJECT_DIR / "captures" / "camera"

CAMERA_DIR.mkdir(
    parents=True,
    exist_ok=True
)

VALID_IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp"
}


def get_latest_uploaded_image():
    """
    Find the most recently uploaded image.

    Returns:
        Path to the newest uploaded image.

    Raises:
        FileNotFoundError if no uploaded images exist.
    """

    if not UPLOAD_DIR.exists():
        raise FileNotFoundError(
            "Upload directory does not exist."
        )

    images = [
        file
        for file in UPLOAD_DIR.iterdir()
        if file.is_file()
        and file.suffix.lower() in VALID_IMAGE_EXTENSIONS
    ]

    if not images:
        raise FileNotFoundError(
            "No uploaded images are available for mock capture."
        )

    latest_image = max(
        images,
        key=lambda file: file.stat().st_mtime
    )

    return latest_image


def capture_image(
    batch="test",
    source_image=None
):
    """
    Capture an image using the SmartHatch camera interface.

    Current behavior:
        Copies an uploaded image and treats it as a
        mock Raspberry Pi Camera capture.

    Future behavior:
        This function will directly capture an image
        using the Raspberry Pi Camera Module.

    Args:
        batch:
            Name of the egg batch being captured.
            Examples:
                chicken
                duck
                goose
                test

        source_image:
            Optional path to an image that should be
            used as the mock camera source.

            If not supplied, the latest uploaded image
            will automatically be used.

    Returns:
        Dictionary containing capture information.
    """

    if source_image is None:

        source = get_latest_uploaded_image()

    else:

        source = Path(source_image)

        if not source.exists():
            raise FileNotFoundError(
                f"Source image not found: {source}"
            )

        if source.suffix.lower() not in VALID_IMAGE_EXTENSIONS:
            raise ValueError(
                f"Unsupported image format: {source.suffix}"
            )

    safe_batch = str(batch).lower().replace(
        " ",
        "_"
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    unique_id = uuid4().hex[:8]

    filename = (
        f"mock_{safe_batch}_"
        f"{timestamp}_"
        f"{unique_id}"
        f"{source.suffix.lower()}"
    )

    destination = CAMERA_DIR / filename

    shutil.copy2(
        source,
        destination
    )

    return {
        "success": True,
        "mode": "mock",
        "batch": safe_batch,
        "image_path": str(destination),
        "filename": filename,
        "source_image": str(source),
        "captured_at": datetime.now().isoformat(
            timespec="seconds"
        )
    }


if __name__ == "__main__":

    print("SmartHatch Camera Test")
    print("----------------------")

    try:

        result = capture_image(
            batch="test"
        )

        print("Capture Status : SUCCESS")
        print(f"Camera Mode    : {result['mode']}")
        print(f"Batch          : {result['batch']}")
        print(f"Image          : {result['filename']}")
        print(f"Saved To       : {result['image_path']}")
        print(f"Captured At    : {result['captured_at']}")

    except Exception as error:

        print("Capture Status : FAILED")
        print(f"Error          : {error}")