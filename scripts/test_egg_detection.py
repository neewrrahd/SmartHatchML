from pathlib import Path
import sys
import time

from PIL import Image, ImageDraw, ImageFont, ImageOps

# ==========================================
# PROJECT PATH
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(
    0,
    str(PROJECT_ROOT)
)

from ml.inference.egg_detector import EggDetector
from ml.preprocessing.egg_cropper import crop_detected_eggs


CAPTURE_DIR = PROJECT_ROOT / "data" / "captures"

OUTPUT_DIR = (
    PROJECT_ROOT /
    "data" /
    "captures" /
    "yolo_test"
)

ANNOTATED_DIR = OUTPUT_DIR / "annotated"
CROPS_DIR = OUTPUT_DIR / "crops"

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png"
}


# ==========================================
# FONT CONFIGURATION
# ==========================================

def load_font(size):

    font_path = Path(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    )

    try:
        return ImageFont.truetype(
            str(font_path),
            size
        )

    except OSError:
        return ImageFont.load_default()


# ==========================================
# ANNOTATE DETECTIONS
# ==========================================

def annotate_image(
    image_path,
    detections,
    output_path
):

    with Image.open(image_path) as opened:

        image = ImageOps.exif_transpose(
            opened
        ).convert("RGB")

    draw = ImageDraw.Draw(image)

    width, height = image.size

    line_width = max(
        2,
        min(width, height) // 360
    )

    font_size = max(
        16,
        min(width, height) // 45
    )

    font = load_font(font_size)

    # ======================================
    # DRAW EGG BOUNDING BOXES
    # ======================================

    for index, detection in enumerate(
        detections,
        start=1
    ):

        x1, y1, x2, y2 = detection["bbox"]

        confidence = detection["confidence"]

        x1 = int(round(x1))
        y1 = int(round(y1))
        x2 = int(round(x2))
        y2 = int(round(y2))

        draw.rectangle(
            (x1, y1, x2, y2),
            outline=(255, 50, 50),
            width=line_width
        )

        label = (
            f"EGG {index:02d} "
            f"{confidence:.2f}"
        )

        text_box = draw.textbbox(
            (0, 0),
            label,
            font=font
        )

        text_width = text_box[2] - text_box[0]
        text_height = text_box[3] - text_box[1]

        label_top = max(
            0,
            y1 - text_height - 12
        )

        draw.rectangle(
            (
                x1,
                label_top,
                x1 + text_width + 12,
                label_top + text_height + 8
            ),
            fill=(190, 30, 30)
        )

        draw.text(
            (
                x1 + 6,
                label_top + 4
            ),
            label,
            fill=(255, 255, 255),
            font=font
        )

    # ======================================
    # DETECTION COUNT
    # ======================================

    summary = (
        f"DETECTED EGGS: {len(detections)}"
    )

    summary_box = draw.textbbox(
        (0, 0),
        summary,
        font=font
    )

    summary_width = (
        summary_box[2] - summary_box[0]
    )

    summary_height = (
        summary_box[3] - summary_box[1]
    )

    draw.rectangle(
        (
            15,
            15,
            summary_width + 35,
            summary_height + 35
        ),
        fill=(20, 35, 50)
    )

    draw.text(
        (25, 23),
        summary,
        fill=(255, 255, 255),
        font=font
    )

    # ======================================
    # SAVE ANNOTATED IMAGE
    # ======================================

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    image.save(
        output_path,
        format="JPEG",
        quality=95,
        optimize=True
    )


# ==========================================
# FIND SOURCE IMAGES
# ==========================================

def find_capture_images():

    images = []

    for path in sorted(
        CAPTURE_DIR.rglob("*")
    ):

        if not path.is_file():
            continue

        if OUTPUT_DIR in path.parents:
            continue

        if path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue

        images.append(path)

    return images


# ==========================================
# MAIN TEST
# ==========================================

def main():

    print("\n========== SMARTHATCHML YOLO TEST ==========")

    images = find_capture_images()

    if not images:

        print("No capture images found.")

        return

    print("Images found:", len(images))

    print("\n========== LOADING DETECTOR ==========")

    detector = EggDetector(
        confidence_threshold=0.25,
        iou_threshold=0.45,
        max_detections=100,
        intra_op_threads=4
    )

    ANNOTATED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    total_detections = 0

    print("\n========== RUNNING DETECTION ==========")

    for image_path in images:

        start_time = time.perf_counter()

        try:

            detections = detector.detect(
                image_path
            )

            elapsed = (
                time.perf_counter() - start_time
            )

            with Image.open(image_path) as img:
                width, height = img.size

            # ==================================
            # ANNOTATED IMAGE
            # ==================================

            annotated_path = (
                ANNOTATED_DIR /
                f"{image_path.stem}_annotated.jpg"
            )

            annotate_image(
                image_path,
                detections,
                annotated_path
            )

            # ==================================
            # INDIVIDUAL EGG CROPS
            # ==================================

            crop_output_dir = (
                CROPS_DIR /
                image_path.stem
            )

            crops = crop_detected_eggs(
                image_path,
                detections,
                crop_output_dir,
                padding_ratio=0.08
            )

            total_detections += len(detections)

            # ==================================
            # PRINT RESULTS
            # ==================================

            print("\n--------------------------------------")

            print("Image:", image_path.name)

            print(
                "Resolution:",
                f"{width}x{height}"
            )

            print(
                "Eggs detected:",
                len(detections)
            )

            print(
                "Crops saved:",
                len(crops)
            )

            print(
                "Inference time:",
                f"{elapsed:.3f} seconds"
            )

            print(
                "Annotated:",
                annotated_path
            )

            for index, detection in enumerate(
                detections,
                start=1
            ):

                print(
                    f"  Egg {index:02d}: "
                    f"confidence="
                    f"{detection['confidence']:.4f}, "
                    f"bbox={tuple(round(v, 1) for v in detection['bbox'])}"
                )

        except Exception as error:

            print("\nERROR processing:", image_path.name)
            print(type(error).__name__, error)

    # ======================================
    # FINAL SUMMARY
    # ======================================

    print("\n======================================")

    print("YOLO TEST COMPLETED")

    print("Total source images:", len(images))

    print("Total detections:", total_detections)

    print("Output directory:", OUTPUT_DIR)

    print("\nAnnotated images:")
    print(ANNOTATED_DIR)

    print("\nIndividual egg crops:")
    print(CROPS_DIR)

    print("\n======================================")


if __name__ == "__main__":
    main()
