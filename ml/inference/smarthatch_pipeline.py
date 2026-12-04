
#!/usr/bin/env python3

from pathlib import Path
from datetime import datetime
import argparse
import json
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


# ==========================================
# PROJECT CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.inference.egg_detector import EggDetector
from ml.preprocessing.egg_cropper import crop_detected_eggs


YOLO_MODEL_PATH = (
    PROJECT_ROOT / "models" / "yolo" /
    "yolov8n_egg_detector.onnx"
)

MOBILENET_MODEL_PATH = (
    PROJECT_ROOT / "models" / "mobilenetv2" /
    "SmartHatchML_MobileNetV2_Fertility_Baseline.tflite"
)

OUTPUT_ROOT = (
    PROJECT_ROOT / "data" / "processed" / "smarthatch_pipeline"
)

CLASS_NAMES = ["Fertile", "Infertile"]
INPUT_SIZE = (224, 224)

YOLO_CONFIDENCE_THRESHOLD = 0.25
YOLO_IOU_THRESHOLD = 0.45
YOLO_MAX_DETECTIONS = 100
INFERENCE_THREADS = 4
CROP_PADDING_RATIO = 0.08


# ==========================================
# MOBILENETV2 MODEL LOADING
# ==========================================

def get_interpreter_class():
    try:
        from ai_edge_litert.interpreter import Interpreter
        return Interpreter
    except ImportError:
        try:
            from tflite_runtime.interpreter import Interpreter
            return Interpreter
        except ImportError as error:
            raise RuntimeError(
                "LiteRT/TFLite interpreter is unavailable. "
                "Install ai-edge-litert or tflite-runtime "
                "in the active virtual environment."
            ) from error


def load_classifier():
    if not MOBILENET_MODEL_PATH.exists():
        raise FileNotFoundError(
            f"MobileNetV2 model not found: {MOBILENET_MODEL_PATH}"
        )

    Interpreter = get_interpreter_class()

    interpreter = Interpreter(
        model_path=str(MOBILENET_MODEL_PATH),
        num_threads=INFERENCE_THREADS
    )
    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()

    if not input_details or not output_details:
        raise RuntimeError("MobileNetV2 has no input or output tensors.")

    input_shape = tuple(input_details[0]["shape"])
    output_shape = tuple(output_details[0]["shape"])

    print("\n========== MOBILENETV2 MODEL ==========")
    print("Model:", MOBILENET_MODEL_PATH.name)
    print("Input shape:", input_shape)
    print("Input dtype:", input_details[0]["dtype"])
    print("Input quantization:", input_details[0]["quantization"])
    print("Output shape:", output_shape)
    print("Output dtype:", output_details[0]["dtype"])
    print("Output quantization:", output_details[0]["quantization"])

    if input_shape != (1, 224, 224, 3):
        raise ValueError(
            f"Unexpected MobileNetV2 input shape: {input_shape}"
        )

    if input_details[0]["dtype"] != np.float32:
        raise ValueError("Expected float32 MobileNetV2 input.")

    if output_shape != (1, 2):
        raise ValueError(
            f"Unexpected MobileNetV2 output shape: {output_shape}"
        )

    return interpreter, input_details, output_details


# ==========================================
# MOBILENETV2 PREPROCESSING AND CLASSIFICATION
# ==========================================

def preprocess_image(image_path):
    with Image.open(image_path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")

    original_size = image.size

    image = image.resize(
        INPUT_SIZE,
        Image.Resampling.BILINEAR
    )

    image_array = np.asarray(image, dtype=np.float32)

    # Keep the same preprocessing as the working test:
    # RGB, float32, 224x224, pixel range 0-255.
    # Do not divide by 255; preprocessing is inside the model.

    image_array = np.expand_dims(image_array, axis=0)

    return image_array, original_size


def classify_egg(
    interpreter,
    input_details,
    output_details,
    crop_path
):
    image_array, original_size = preprocess_image(crop_path)

    interpreter.set_tensor(
        input_details[0]["index"],
        image_array
    )
    interpreter.invoke()

    output = interpreter.get_tensor(
        output_details[0]["index"]
    )

    scores = np.asarray(output, dtype=np.float32).reshape(-1)

    if len(scores) != 2:
        raise ValueError(f"Expected 2 class scores, received: {scores}")

    if not np.isfinite(scores).all():
        raise ValueError(f"Non-finite model output: {scores}")

    class_index = int(np.argmax(scores))

    return {
        "class": CLASS_NAMES[class_index],
        "class_index": class_index,
        "confidence": float(scores[class_index]),
        "scores": scores.tolist(),
        "crop_dimensions": [
            int(original_size[0]),
            int(original_size[1])
        ]
    }


# ==========================================
# ANNOTATION
# ==========================================

def load_font(size):
    font_path = Path(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    )

    try:
        return ImageFont.truetype(str(font_path), size)
    except OSError:
        return ImageFont.load_default()


def annotate_results(image_path, egg_results, output_path):
    with Image.open(image_path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")

    draw = ImageDraw.Draw(image)
    image_width, image_height = image.size

    line_width = max(2, min(image_width, image_height) // 360)
    font_size = max(16, min(32, min(image_width, image_height) // 45))
    font = load_font(font_size)

    fertile = sum(item.get("class") == "Fertile" for item in egg_results)
    infertile = sum(item.get("class") == "Infertile" for item in egg_results)
    classified = fertile + infertile

    for item in egg_results:
        egg_id = item["egg_detection_id"]
        x1, y1, x2, y2 = [int(round(v)) for v in item["bbox"]]

        prediction = item.get("class")
        confidence = item.get("confidence")

        if prediction == "Fertile":
            color = (30, 170, 90)
            label = f"EGG {egg_id:02d} FERTILE {confidence * 100:.1f}%"
        elif prediction == "Infertile":
            color = (220, 65, 65)
            label = f"EGG {egg_id:02d} INFERTILE {confidence * 100:.1f}%"
        else:
            color = (235, 165, 35)
            label = f"EGG {egg_id:02d} REVIEW"

        draw.rectangle(
            (x1, y1, x2, y2),
            outline=color,
            width=line_width
        )

        text_box = draw.textbbox((0, 0), label, font=font)
        text_width = text_box[2] - text_box[0]
        text_height = text_box[3] - text_box[1]

        label_x = max(0, min(x1, image_width - text_width - 12))
        label_y = max(0, y1 - text_height - 12)

        draw.rectangle(
            (
                label_x,
                label_y,
                label_x + text_width + 12,
                label_y + text_height + 8
            ),
            fill=color
        )
        draw.text(
            (label_x + 6, label_y + 4),
            label,
            fill=(255, 255, 255),
            font=font
        )

    summary = (
        f"DETECTED: {len(egg_results)}  |  "
        f"CLASSIFIED: {classified}  |  "
        f"FERTILE: {fertile}  |  "
        f"INFERTILE: {infertile}"
    )

    summary_box = draw.textbbox((0, 0), summary, font=font)
    summary_width = summary_box[2] - summary_box[0]
    summary_height = summary_box[3] - summary_box[1]

    draw.rectangle(
        (15, 15, min(image_width - 1, summary_width + 35), summary_height + 35),
        fill=(20, 35, 50)
    )
    draw.text(
        (25, 23),
        summary,
        fill=(255, 255, 255),
        font=font
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, format="JPEG", quality=95, optimize=True)


# ==========================================
# INTEGRATED YOLO + MOBILENET PIPELINE
# ==========================================

def process_image(image_path):
    image_path = Path(image_path).expanduser().resolve()

    if not image_path.exists() or not image_path.is_file():
        raise FileNotFoundError(f"Source image not found: {image_path}")

    if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
        raise ValueError("Source image must be JPG, JPEG, or PNG.")

    started = time.perf_counter()

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = OUTPUT_ROOT / image_path.stem / run_id
    crops_dir = output_dir / "crops"
    annotated_path = output_dir / "annotated" / (
        f"{image_path.stem}_classified.jpg"
    )
    results_path = output_dir / "results.json"

    output_dir.mkdir(parents=True, exist_ok=True)

    # Load YOLO.
    print("\n========== LOADING YOLO EGG DETECTOR ==========")

    detector = EggDetector(
        model_path=YOLO_MODEL_PATH,
        confidence_threshold=YOLO_CONFIDENCE_THRESHOLD,
        iou_threshold=YOLO_IOU_THRESHOLD,
        max_detections=YOLO_MAX_DETECTIONS,
        intra_op_threads=INFERENCE_THREADS
    )

    # Load MobileNetV2 once and reuse it for every crop.
    interpreter, input_details, output_details = load_classifier()

    with Image.open(image_path) as opened:
        source_image = ImageOps.exif_transpose(opened)
        source_width, source_height = source_image.size

    print("\n========== SOURCE IMAGE ==========")
    print("Image:", image_path.name)
    print("Resolution:", f"{source_width}x{source_height}")

    # YOLO detection.
    print("\n========== RUNNING YOLO DETECTION ==========")
    detection_started = time.perf_counter()

    detections = detector.detect(image_path)

    detection_seconds = time.perf_counter() - detection_started

    print("Eggs detected:", len(detections))
    print("Detection time:", f"{detection_seconds:.3f} seconds")

    # Crop each detected egg at its original image resolution.
    print("\n========== CROPPING DETECTED EGGS ==========")

    crop_records = crop_detected_eggs(
        image_path,
        detections,
        crops_dir,
        padding_ratio=CROP_PADDING_RATIO
    )

    crops_by_id = {
        int(item["egg_detection_id"]): item
        for item in crop_records
    }

    print("Crops saved:", len(crop_records))

    # Classify each crop.
    print("\n========== RUNNING MOBILENETV2 CLASSIFICATION ==========")
    classification_started = time.perf_counter()

    egg_results = []

    for egg_id, detection in enumerate(detections, start=1):
        x1, y1, x2, y2 = detection["bbox"]

        result = {
            "egg_detection_id": egg_id,
            "bbox": [float(x1), float(y1), float(x2), float(y2)],
            "yolo_confidence": float(detection["confidence"]),
            "crop_path": None,
            "crop_dimensions": None,
            "class": None,
            "class_index": None,
            "confidence": None,
            "scores": None,
            "error": None
        }

        crop_record = crops_by_id.get(egg_id)

        if crop_record is None:
            result["error"] = "Could not create crop for this detection."
            print(f"Egg {egg_id:02d}: CROP FAILED")
            egg_results.append(result)
            continue

        crop_path = Path(crop_record["crop_path"])
        result["crop_path"] = str(crop_path)

        try:
            prediction = classify_egg(
                interpreter,
                input_details,
                output_details,
                crop_path
            )

            result.update(prediction)

            print(
                f"Egg {egg_id:02d}: {prediction['class']} "
                f"({prediction['confidence'] * 100:.2f}%)"
            )

        except Exception as error:
            result["error"] = f"{type(error).__name__}: {error}"
            print(f"Egg {egg_id:02d}: CLASSIFICATION ERROR - {error}")

        egg_results.append(result)

    classification_seconds = time.perf_counter() - classification_started

    # Summarize successful predictions.
    fertile_count = sum(
        item["class"] == "Fertile" for item in egg_results
    )
    infertile_count = sum(
        item["class"] == "Infertile" for item in egg_results
    )
    successful_count = fertile_count + infertile_count
    failed_count = len(egg_results) - successful_count

    # Annotate the original image with each egg's classification.
    print("\n========== GENERATING ANNOTATED IMAGE ==========")

    annotate_results(
        image_path,
        egg_results,
        annotated_path
    )

    total_seconds = time.perf_counter() - started

    # Save machine-readable results.
    results_data = {
        "project": "SmartHatchML",
        "created_at": datetime.now().astimezone().isoformat(),
        "source_image": str(image_path),
        "source_resolution": {
            "width": source_width,
            "height": source_height
        },
        "models": {
            "egg_detector": YOLO_MODEL_PATH.name,
            "egg_classifier": MOBILENET_MODEL_PATH.name,
            "classifier_classes": CLASS_NAMES
        },
        "settings": {
            "yolo_confidence_threshold": YOLO_CONFIDENCE_THRESHOLD,
            "yolo_iou_threshold": YOLO_IOU_THRESHOLD,
            "crop_padding_ratio": CROP_PADDING_RATIO,
            "mobilenet_input_size": list(INPUT_SIZE),
            "mobilenet_input_pixel_range": "0-255"
        },
        "summary": {
            "total_detections": len(detections),
            "successful_classifications": successful_count,
            "classification_errors": failed_count,
            "predicted_fertile": fertile_count,
            "predicted_infertile": infertile_count
        },
        "timing_seconds": {
            "yolo_detection": round(detection_seconds, 4),
            "mobilenet_classification": round(classification_seconds, 4),
            "total_pipeline": round(total_seconds, 4)
        },
        "eggs": egg_results,
        "output_files": {
            "annotated_image": str(annotated_path),
            "crops_directory": str(crops_dir),
            "results_json": str(results_path)
        }
    }

    with results_path.open("w", encoding="utf-8") as file:
        json.dump(results_data, file, indent=4, ensure_ascii=False)

    # Terminal summary.
    print("\n==============================================")
    print("SMARTHATCHML INTEGRATED PIPELINE COMPLETED")
    print("==============================================")
    print("Source image:", image_path.name)
    print("Source resolution:", f"{source_width}x{source_height}")
    print("Eggs detected:", len(detections))
    print("Successful classifications:", successful_count)
    print("Classification errors:", failed_count)
    print("Predicted Fertile:", fertile_count)
    print("Predicted Infertile:", infertile_count)

    print("\nTiming:")
    print("YOLO detection:", f"{detection_seconds:.3f} seconds")
    print("MobileNetV2:", f"{classification_seconds:.3f} seconds")
    print("Total:", f"{total_seconds:.3f} seconds")

    print("\nAnnotated image:")
    print(annotated_path)
    print("\nIndividual egg crops:")
    print(crops_dir)
    print("\nJSON results:")
    print(results_path)

    if detections and successful_count == len(detections):
        print("\n[PASS] Every detected egg was classified.")
    else:
        print(
            "\n[WARNING] Pipeline finished, but some eggs were not "
            "detected or classified successfully."
        )

    print(
        "Predictions are for review only. "
        "Do not automatically remove eggs based on these results."
    )
    print("==============================================")

    return results_data


# ==========================================
# COMMAND-LINE ENTRY POINT
# ==========================================

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Run YOLO egg detection followed by MobileNetV2 "
            "Fertile/Infertile classification."
        )
    )

    parser.add_argument(
        "image",
        help=(
            "Source image path. Relative paths are resolved "
            "from the SmartHatchML project root."
        )
    )

    args = parser.parse_args()

    image_path = Path(args.image).expanduser()

    if not image_path.is_absolute():
        image_path = PROJECT_ROOT / image_path

    process_image(image_path)


if __name__ == "__main__":
    main()
