from pathlib import Path

import numpy as np
import onnxruntime as ort

from PIL import Image, ImageOps


class EggDetector:

    def __init__(
        self,
        model_path="models/yolo/yolov8n_egg_detector.onnx",
        confidence_threshold=0.25,
        iou_threshold=0.45,
        max_detections=100,
        intra_op_threads=4
    ):

        self.model_path = Path(model_path)

        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.max_detections = max_detections

        self.class_names = {
            0: "egg"
        }

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"YOLO model not found: {self.model_path}"
            )

        # ======================================
        # ONNX RUNTIME CONFIGURATION
        # ======================================

        options = ort.SessionOptions()

        options.intra_op_num_threads = intra_op_threads
        options.inter_op_num_threads = 1

        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL

        options.graph_optimization_level = (
            ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        )

        # ======================================
        # LOAD MODEL
        # ======================================

        self.session = ort.InferenceSession(
            str(self.model_path),
            sess_options=options,
            providers=["CPUExecutionProvider"]
        )

        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

        input_shape = self.session.get_inputs()[0].shape

        if len(input_shape) != 4:
            raise ValueError(
                f"Unexpected YOLO input shape: {input_shape}"
            )

        if isinstance(input_shape[1], int) and input_shape[1] != 3:
            raise ValueError("YOLO model must accept RGB images.")

        self.input_size = (
            int(input_shape[2])
            if isinstance(input_shape[2], int)
            else 640
        )

        if (
            isinstance(input_shape[3], int)
            and input_shape[3] != self.input_size
        ):
            raise ValueError("Expected square YOLO input.")

        print("YOLO egg detector loaded successfully.")
        print("Model:", self.model_path)
        print("Input size:", self.input_size)

    # ==========================================
    # IMAGE LETTERBOX PREPROCESSING
    # ==========================================

    def preprocess(self, image):

        original_width, original_height = image.size

        scale = min(
            self.input_size / original_width,
            self.input_size / original_height
        )

        resized_width = max(
            1,
            round(original_width * scale)
        )

        resized_height = max(
            1,
            round(original_height * scale)
        )

        resized = image.resize(
            (resized_width, resized_height),
            Image.Resampling.BILINEAR
        )

        pad_width = self.input_size - resized_width
        pad_height = self.input_size - resized_height

        left = pad_width // 2
        right = pad_width - left

        top = pad_height // 2
        bottom = pad_height - top

        canvas = Image.new(
            "RGB",
            (self.input_size, self.input_size),
            (114, 114, 114)
        )

        canvas.paste(resized, (left, top))

        image_array = np.asarray(
            canvas,
            dtype=np.float32
        )

        image_array = image_array / 255.0

        image_array = image_array.transpose(
            2, 0, 1
        )

        image_array = np.expand_dims(
            image_array,
            axis=0
        )

        metadata = {
            "original_width": original_width,
            "original_height": original_height,
            "scale_x": resized_width / original_width,
            "scale_y": resized_height / original_height,
            "pad_left": left,
            "pad_top": top
        }

        return image_array, metadata

    # ==========================================
    # NON-MAXIMUM SUPPRESSION
    # ==========================================

    @staticmethod
    def calculate_iou(box, boxes):

        x1 = np.maximum(box[0], boxes[:, 0])
        y1 = np.maximum(box[1], boxes[:, 1])

        x2 = np.minimum(box[2], boxes[:, 2])
        y2 = np.minimum(box[3], boxes[:, 3])

        intersection_width = np.maximum(
            0,
            x2 - x1
        )

        intersection_height = np.maximum(
            0,
            y2 - y1
        )

        intersection = (
            intersection_width * intersection_height
        )

        box_area = (
            max(0, box[2] - box[0]) *
            max(0, box[3] - box[1])
        )

        boxes_area = (
            np.maximum(0, boxes[:, 2] - boxes[:, 0]) *
            np.maximum(0, boxes[:, 3] - boxes[:, 1])
        )

        union = box_area + boxes_area - intersection

        return intersection / np.maximum(
            union,
            1e-7
        )

    def apply_nms(self, boxes, scores):

        if len(boxes) == 0:
            return []

        order = np.argsort(scores)[::-1]

        # Limit worst-case NMS workload.
        order = order[:3000]

        selected = []

        while order.size > 0:

            current = order[0]

            selected.append(current)

            if len(selected) >= self.max_detections:
                break

            remaining = order[1:]

            if remaining.size == 0:
                break

            ious = self.calculate_iou(
                boxes[current],
                boxes[remaining]
            )

            order = remaining[
                ious <= self.iou_threshold
            ]

        return selected

    # ==========================================
    # DECODE YOLO OUTPUT
    # ==========================================

    def decode_predictions(self, output, metadata):

        predictions = np.asarray(output)

        if predictions.ndim == 3:

            if predictions.shape[0] != 1:
                raise ValueError(
                    "Only batch size 1 is supported."
                )

            predictions = predictions[0]

        if predictions.ndim != 2:
            raise ValueError(
                f"Unexpected YOLO output: {predictions.shape}"
            )

        # Expected YOLOv8 output:
        # (5, 8400) -> (8400, 5)

        if predictions.shape[0] == 5:
            predictions = predictions.T

        elif predictions.shape[1] != 5:
            raise ValueError(
                f"Expected 5 output values per candidate, "
                f"received {predictions.shape}"
            )

        predictions = predictions.astype(
            np.float32,
            copy=False
        )

        # Single-class model:
        # cx, cy, width, height, egg_confidence

        scores = predictions[:, 4]

        valid = (
            np.isfinite(predictions).all(axis=1)
            & (scores >= self.confidence_threshold)
        )

        predictions = predictions[valid]

        if len(predictions) == 0:
            return []

        scores = predictions[:, 4]

        cx = predictions[:, 0]
        cy = predictions[:, 1]

        width = predictions[:, 2]
        height = predictions[:, 3]

        # Convert XYWH to XYXY.

        boxes = np.stack(
            [
                cx - width / 2,
                cy - height / 2,
                cx + width / 2,
                cy + height / 2
            ],
            axis=1
        )

        boxes[:, 0] = np.clip(
            boxes[:, 0], 0, self.input_size
        )

        boxes[:, 1] = np.clip(
            boxes[:, 1], 0, self.input_size
        )

        boxes[:, 2] = np.clip(
            boxes[:, 2], 0, self.input_size
        )

        boxes[:, 3] = np.clip(
            boxes[:, 3], 0, self.input_size
        )

        valid_boxes = (
            (boxes[:, 2] > boxes[:, 0]) &
            (boxes[:, 3] > boxes[:, 1])
        )

        boxes = boxes[valid_boxes]
        scores = scores[valid_boxes]

        selected = self.apply_nms(
            boxes,
            scores
        )

        boxes = boxes[selected]
        scores = scores[selected]

        # ======================================
        # MAP BACK TO ORIGINAL IMAGE
        # ======================================

        scale_x = metadata["scale_x"]
        scale_y = metadata["scale_y"]

        pad_left = metadata["pad_left"]
        pad_top = metadata["pad_top"]

        original_width = metadata["original_width"]
        original_height = metadata["original_height"]

        detections = []

        for box, confidence in zip(boxes, scores):

            x1 = (box[0] - pad_left) / scale_x
            y1 = (box[1] - pad_top) / scale_y

            x2 = (box[2] - pad_left) / scale_x
            y2 = (box[3] - pad_top) / scale_y

            x1 = float(np.clip(x1, 0, original_width))
            y1 = float(np.clip(y1, 0, original_height))

            x2 = float(np.clip(x2, 0, original_width))
            y2 = float(np.clip(y2, 0, original_height))

            if x2 <= x1 or y2 <= y1:
                continue

            detections.append({
                "bbox": (x1, y1, x2, y2),
                "confidence": float(confidence),
                "class_id": 0,
                "class_name": "egg"
            })

        # Deterministic top-to-bottom, left-to-right ordering.
        detections.sort(
            key=lambda item: (
                (item["bbox"][1] + item["bbox"][3]) / 2,
                item["bbox"][0]
            )
        )

        return detections

    # ==========================================
    # PUBLIC DETECTION FUNCTION
    # ==========================================

    def detect(self, image_source):

        if isinstance(image_source, Image.Image):

            image = ImageOps.exif_transpose(
                image_source
            ).convert("RGB")

        else:

            with Image.open(image_source) as opened:

                image = ImageOps.exif_transpose(
                    opened
                ).convert("RGB")

        tensor, metadata = self.preprocess(image)

        outputs = self.session.run(
            [self.output_name],
            {self.input_name: tensor}
        )

        detections = self.decode_predictions(
            outputs[0],
            metadata
        )

        return detections
