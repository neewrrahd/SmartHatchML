from pathlib import Path
from math import floor, ceil

from PIL import Image, ImageOps


def crop_detected_eggs(
    image_path,
    detections,
    output_dir,
    padding_ratio=0.08,
    jpeg_quality=95
):

    image_path = Path(image_path)
    output_dir = Path(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    if not image_path.exists():
        raise FileNotFoundError(
            f"Source image not found: {image_path}"
        )

    with Image.open(image_path) as opened:

        image = ImageOps.exif_transpose(
            opened
        ).convert("RGB")

    image_width, image_height = image.size

    saved_crops = []

    for index, detection in enumerate(
        detections,
        start=1
    ):

        x1, y1, x2, y2 = detection["bbox"]

        confidence = detection["confidence"]

        # ======================================
        # ADD CROP MARGIN
        # ======================================

        box_width = x2 - x1
        box_height = y2 - y1

        pad_x = box_width * padding_ratio
        pad_y = box_height * padding_ratio

        crop_x1 = max(
            0,
            floor(x1 - pad_x)
        )

        crop_y1 = max(
            0,
            floor(y1 - pad_y)
        )

        crop_x2 = min(
            image_width,
            ceil(x2 + pad_x)
        )

        crop_y2 = min(
            image_height,
            ceil(y2 + pad_y)
        )

        if crop_x2 <= crop_x1 or crop_y2 <= crop_y1:
            continue

        # ======================================
        # EXTRACT ORIGINAL RESOLUTION CROP
        # ======================================

        cropped_image = image.crop(
            (
                crop_x1,
                crop_y1,
                crop_x2,
                crop_y2
            )
        )

        filename = (
            f"egg_{index:02d}_"
            f"conf_{confidence:.2f}.jpg"
        )

        destination = output_dir / filename

        cropped_image.save(
            destination,
            format="JPEG",
            quality=jpeg_quality,
            optimize=True
        )

        saved_crops.append({
            "egg_detection_id": index,
            "confidence": confidence,
            "crop_path": str(destination),
            "crop_width": cropped_image.width,
            "crop_height": cropped_image.height,
            "source_bbox": (
                x1, y1, x2, y2
            ),
            "crop_bbox": (
                crop_x1,
                crop_y1,
                crop_x2,
                crop_y2
            )
        })

    return saved_crops
