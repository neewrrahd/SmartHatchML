from pathlib import Path

import numpy as np

from PIL import Image, ImageOps


# ==========================================
# CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

MODEL_PATH = (
    PROJECT_ROOT /
    "models" /
    "mobilenetv2" /
    "SmartHatchML_MobileNetV2_Fertility_Baseline.tflite"
)

CROP_DIRECTORY = (
    PROJECT_ROOT /
    "data" /
    "captures" /
    "yolo_test" /
    "crops"
)

CLASS_NAMES = [
    "Fertile",
    "Infertile"
]

INPUT_SIZE = (224, 224)


# ==========================================
# LOAD LITERT INTERPRETER
# ==========================================

try:
    from ai_edge_litert.interpreter import Interpreter

except ImportError:
    from tflite_runtime.interpreter import Interpreter


def load_model():

    if not MODEL_PATH.exists():
        raise FileNotFoundError(MODEL_PATH)

    interpreter = Interpreter(
        model_path=str(MODEL_PATH),
        num_threads=4
    )

    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()

    print("\n========== MODEL INFORMATION ==========")

    print("Model:", MODEL_PATH.name)

    for item in input_details:
        print("\nINPUT:")
        print("Shape:", item["shape"])
        print("Dtype:", item["dtype"])
        print("Quantization:", item["quantization"])

    for item in output_details:
        print("\nOUTPUT:")
        print("Shape:", item["shape"])
        print("Dtype:", item["dtype"])
        print("Quantization:", item["quantization"])

    expected_shape = (1, 224, 224, 3)

    if tuple(input_details[0]["shape"]) != expected_shape:
        raise ValueError(
            f"Unexpected model input shape: "
            f"{input_details[0]['shape']}"
        )

    if input_details[0]["dtype"] != np.float32:
        raise ValueError(
            "Expected float32 MobileNetV2 input."
        )

    if tuple(output_details[0]["shape"]) != (1, 2):
        raise ValueError(
            f"Unexpected model output shape: "
            f"{output_details[0]['shape']}"
        )

    return interpreter, input_details, output_details


# ==========================================
# IMAGE PREPROCESSING
# ==========================================

def preprocess_image(image_path):

    with Image.open(image_path) as opened:

        image = ImageOps.exif_transpose(
            opened
        ).convert("RGB")

    original_size = image.size

    image = image.resize(
        INPUT_SIZE,
        Image.Resampling.BILINEAR
    )

    image_array = np.asarray(
        image,
        dtype=np.float32
    )

    # IMPORTANT:
    # Keep pixel values in the 0-255 range.
    # The trained model contains its own
    # MobileNetV2 preprocessing operation.

    image_array = np.expand_dims(
        image_array,
        axis=0
    )

    return image_array, original_size


# ==========================================
# CLASSIFICATION
# ==========================================

def classify_egg(
    interpreter,
    input_details,
    output_details,
    image_path
):

    image_array, original_size = preprocess_image(
        image_path
    )

    interpreter.set_tensor(
        input_details[0]["index"],
        image_array
    )

    interpreter.invoke()

    output = interpreter.get_tensor(
        output_details[0]["index"]
    )

    predictions = np.asarray(
        output,
        dtype=np.float32
    ).reshape(-1)

    if len(predictions) != 2:
        raise ValueError(
            f"Expected 2 predictions, got {predictions}"
        )

    class_index = int(
        np.argmax(predictions)
    )

    predicted_class = CLASS_NAMES[class_index]

    confidence = float(
        predictions[class_index]
    )

    return {
        "image": image_path.name,
        "original_size": original_size,
        "class": predicted_class,
        "class_index": class_index,
        "confidence": confidence,
        "scores": predictions.tolist()
    }


# ==========================================
# MAIN TEST
# ==========================================

def main():

    print("\n========== SMARTHATCHML MOBILENETV2 TEST ==========")

    interpreter, input_details, output_details = load_model()

    crop_paths = sorted(
        CROP_DIRECTORY.rglob("*.jpg")
    )

    if not crop_paths:
        raise FileNotFoundError(
            f"No egg crops found in {CROP_DIRECTORY}"
        )

    print("\nEgg crops found:", len(crop_paths))

    print("\n========== RUNNING CLASSIFICATION ==========")

    results = []

    for image_path in crop_paths:

        try:

            result = classify_egg(
                interpreter,
                input_details,
                output_details,
                image_path
            )

            results.append(result)

            print("\n----------------------------------------")

            print("Image:", result["image"])

            print("Original dimensions:", result["original_size"])

            print("Prediction:", result["class"])

            print("Class index:", result["class_index"])

            print(
                "Confidence:",
                f"{result['confidence'] * 100:.2f}%"
            )

            print("Raw output:", result["scores"])

        except Exception as error:

            print("\nERROR:", image_path)

            print(type(error).__name__, error)

    # ======================================
    # SUMMARY
    # ======================================

    print("\n========== CLASSIFICATION SUMMARY ==========")

    print("Total crops:", len(crop_paths))

    print("Successful predictions:", len(results))

    fertile = sum(
        1 for item in results
        if item["class"] == "Fertile"
    )

    infertile = sum(
        1 for item in results
        if item["class"] == "Infertile"
    )

    print("Predicted Fertile:", fertile)

    print("Predicted Infertile:", infertile)

    print("\n[PASS] MobileNetV2 inference test completed.")


if __name__ == "__main__":
    main()
