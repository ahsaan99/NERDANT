"""Litter detectors.

A detector has `is_ai`, `name`, and `detect(image_path) -> [Detection, ...]`.
Boxes are (x, y, width, height), each a fraction of the image from 0 to 1.

ManualDetector finds nothing: people mark litter themselves. It is what the app
uses when no model is installed. OnnxYoloDetector runs a YOLOv8-style ONNX model
you provide (it must be trained on litter; a generic model will miss most of it).
"""
import os
from dataclasses import dataclass

try:  # optional: only needed to run a model (see requirements-model.txt)
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


@dataclass(frozen=True)
class Detection:
    category: str
    confidence: float
    box: tuple


class ManualDetector:
    name = "manual"
    is_ai = False

    def __init__(self, reason="No detection model is installed."):
        self.reason = reason

    def detect(self, image_path):
        return []


def _nms(boxes, scores, iou_threshold):
    """Greedy non-maximum suppression. boxes are (n, 4) x1, y1, x2, y2."""
    order = scores.argsort()[::-1]
    keep = []
    while len(order):
        i = order[0]
        keep.append(i)
        if len(order) == 1:
            break
        rest = order[1:]
        x1 = np.maximum(boxes[i, 0], boxes[rest, 0])
        y1 = np.maximum(boxes[i, 1], boxes[rest, 1])
        x2 = np.minimum(boxes[i, 2], boxes[rest, 2])
        y2 = np.minimum(boxes[i, 3], boxes[rest, 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        area_i = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
        area_r = (boxes[rest, 2] - boxes[rest, 0]) * (boxes[rest, 3] - boxes[rest, 1])
        iou = inter / np.maximum(area_i + area_r - inter, 1e-9)
        order = rest[iou <= iou_threshold]
    return keep


def decode_output(output, labels, scale, pad_x, pad_y, orig_w, orig_h, conf=0.25, iou=0.45):
    """Turn raw YOLOv8 output into Detections on the original image.

    `output` is (1, 4+classes, N) or (1, N, 4+classes) with boxes as
    centre-x, centre-y, width, height in the letterboxed model-input pixels.
    """
    out = np.asarray(output)
    if out.ndim == 3:
        out = out[0]
    features = 4 + len(labels)
    if out.shape[0] == features:
        out = out.T
    elif out.shape[1] != features:
        raise ValueError(f"Unexpected model output shape {tuple(out.shape)} for {len(labels)} classes")

    scores = out[:, 4:]
    class_ids = scores.argmax(axis=1)
    confidences = scores.max(axis=1)
    keep = confidences >= conf
    out, class_ids, confidences = out[keep], class_ids[keep], confidences[keep]
    if not len(out):
        return []

    cx, cy, w, h = out[:, 0], out[:, 1], out[:, 2], out[:, 3]
    boxes = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1)
    boxes[:, [0, 2]] = (boxes[:, [0, 2]] - pad_x) / scale
    boxes[:, [1, 3]] = (boxes[:, [1, 3]] - pad_y) / scale
    boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, orig_w)
    boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, orig_h)

    # Suppress overlaps per class by shifting each class far apart before NMS.
    shifted = boxes + (class_ids * (max(orig_w, orig_h) + 1))[:, None]
    results = []
    for i in _nms(shifted, confidences, iou):
        x1, y1, x2, y2 = boxes[i]
        if x2 - x1 <= 0 or y2 - y1 <= 0:
            continue
        results.append(
            Detection(
                labels[int(class_ids[i])],
                float(confidences[i]),
                (float(x1 / orig_w), float(y1 / orig_h), float((x2 - x1) / orig_w), float((y2 - y1) / orig_h)),
            )
        )
    return results


class OnnxYoloDetector:
    is_ai = True

    def __init__(self, session, labels, conf=0.25, iou=0.45, name="onnx-model"):
        self.session = session
        self.labels = list(labels)
        self.conf, self.iou, self.name = conf, iou, name
        model_input = session.get_inputs()[0]
        self.input_name = model_input.name
        size = model_input.shape[2] if len(model_input.shape) == 4 else None
        self.size = size if isinstance(size, int) else 640

    @classmethod
    def from_files(cls, model_path, labels_path=None, conf=0.25):
        import onnxruntime  # optional dependency

        session = onnxruntime.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        labels = []
        if labels_path and os.path.exists(labels_path):
            with open(labels_path, encoding="utf-8") as f:
                labels = [line.strip() for line in f if line.strip()]
        if not labels:
            raise ValueError("A labels file (one class name per line) is required next to the model.")
        return cls(session, labels, conf=conf, name=os.path.basename(model_path))

    def detect(self, image_path):
        from PIL import Image  # optional dependency

        with Image.open(image_path) as opened:
            image = opened.convert("RGB")
        orig_w, orig_h = image.size
        scale = min(self.size / orig_w, self.size / orig_h)
        new_w, new_h = round(orig_w * scale), round(orig_h * scale)
        pad_x, pad_y = (self.size - new_w) // 2, (self.size - new_h) // 2
        canvas = Image.new("RGB", (self.size, self.size), (114, 114, 114))
        canvas.paste(image.resize((new_w, new_h), Image.BILINEAR), (pad_x, pad_y))
        tensor = (np.asarray(canvas, dtype=np.float32) / 255.0).transpose(2, 0, 1)[None]
        output = self.session.run(None, {self.input_name: tensor})[0]
        return decode_output(
            output, self.labels, scale, pad_x, pad_y, orig_w, orig_h, conf=self.conf, iou=self.iou
        )


def load_detector(model_path, labels_path=None, conf=0.25):
    """The model if it can be loaded, otherwise manual marking (with the reason)."""
    if not os.path.exists(model_path):
        return ManualDetector(f"No model file found at {model_path}.")
    if labels_path is None:
        labels_path = os.path.splitext(model_path)[0] + ".labels.txt"
    try:
        return OnnxYoloDetector.from_files(model_path, labels_path, conf)
    except Exception as error:  # missing packages, corrupt model, no labels...
        return ManualDetector(f"Could not load {model_path}: {error}")
