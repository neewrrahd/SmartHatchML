"""
SmartHatch Individual Egg Image Cropper

Current prototype:
    Splits one batch image into 10 equal egg regions.

Temporary tray layout:
    2 rows x 5 columns

Later:
    Replace the equal grid with calibrated coordinates
    based on the actual SmartHatch tray and Pi Camera.
"""

from pathlib import Path
from datetime import datetime
from uuid import uuid4

from PIL import Image


PROJECT_DIR = Path.home() / "SmartHatchML"

CROP_DIR = PROJECT_DIR / "captures" / "crops"

CROP_DIR.mkdir(
    parents=True,
    exist_ok=True
)


BATCH_CONFIG = {

    "chicken": {
        "prefix": "C",
        "rows": 2,
        "columns": 5
    },

    "duck": {
        "prefix": "D",
        "rows": 2,
        "columns": 5
    },

    "goose": {
        "prefix": "G",
        "rows": 2,
        "columns": 5
    }

}


VALID_IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp"
}


def validate_batch(batch):
    """
    Validate and normalize the egg batch name.
    """

    batch = str(batch).lower()

    if batch not in BATCH_CONFIG:
        raise ValueError(
            f"Invalid egg batch: {batch}"
        )

    return batch


def crop_batch_image(image_path, batch):
    """
    Split one batch image into 10 individual egg images.

    Args:
        image_path:
            Path to the captured batch image.

        batch:
            chicken
            duck
            goose

    Returns:
        Dictionary containing crop information.
    """

    batch = validate_batch(batch)

    image_path = Path(image_path)

    if not image_path.exists():
        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    if image_path.suffix.lower() not in VALID_IMAGE_EXTENSIONS:
        raise ValueError(
            f"Unsupported image format: {image_path.suffix}"
        )

    config = BATCH_CONFIG[batch]

    prefix = config["prefix"]
    rows = config["rows"]
    columns = config["columns"]

    output_dir = CROP_DIR / batch

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    image = Image.open(image_path)

    width, height = image.size

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    results = []

    slot_number = 1

    for row in range(rows):

        for column in range(columns):

            left = column * width // columns

            top = row * height // rows

            right = (column + 1) * width // columns

            bottom = (row + 1) * height // rows

            slot_id = f"{prefix}{slot_number:02}"

            unique_id = uuid4().hex[:6]

            filename = (
                f"{slot_id}_"
                f"{timestamp}_"
                f"{unique_id}.jpg"
            )

            output_path = (
                output_dir
                / filename
            )

            crop = image.crop(
                (
                    left,
                    top,
                    right,
                    bottom
                )
            )

            if crop.mode != "RGB":
                crop = crop.convert("RGB")

            crop.save(
                output_path,
                format="JPEG",
                quality=95
            )

            results.append(
                {
                    "slot_id": slot_id,
                    "batch": batch,
                    "image_path": str(output_path),
                    "filename": filename,
                    "bounding_box": {
                        "left": left,
                        "top": top,
                        "right": right,
                        "bottom": bottom
                    }
                }
            )

            slot_number += 1

    image.close()

    return {
        "success": True,
        "batch": batch,
        "source_image": str(image_path),
        "image_width": width,
        "image_height": height,
        "crop_count": len(results),
        "crops": results
    }


if __name__ == "__main__":

    import sys

    print("SmartHatch Egg Cropper")
    print("----------------------")

    if len(sys.argv) < 3:

        print(
            "Usage: python -m image_processing.cropper "
            "<image_path> <batch>"
        )

        print()

        print(
            "Example: python -m image_processing.cropper "
            "captures/camera/example.jpg chicken"
        )

        sys.exit(1)

    source_image = sys.argv[1]
    batch_name = sys.argv[2]

    try:

        result = crop_batch_image(
            source_image,
            batch_name
        )

        print(
            f"Batch      : {result['batch']}"
        )

        print(
            f"Source     : {result['source_image']}"
        )

        print(
            f"Image Size : "
            f"{result['image_width']} x "
            f"{result['image_height']}"
        )

        print(
            f"Crops      : {result['crop_count']}"
        )

        print()

        for crop in result["crops"]:

            print(
                f"{crop['slot_id']} "
                f"→ {crop['filename']}"
            )

    except Exception as error:

        print(
            f"Crop failed: {error}"
        )