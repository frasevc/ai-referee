"""Lightweight local object detection foundation for AI Referee.

The bundled application downloads the Apache-2.0 YOLOX-Nano ONNX weights on
first use. This model detects generic COCO objects (including people and the
sports-ball class); it does NOT classify football incidents or make IFAB
decisions. Those require temporal, pose, pitch-geometry and rules analysis.
"""
from __future__ import annotations

import os
import threading
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np

MODEL_URL = "https://huggingface.co/inference4j/yolox-nano/resolve/main/model.onnx"
MODEL_FILENAME = "yolox-nano.onnx"
INPUT_SIZE = 416
COCO_PERSON = 0
COCO_SPORTS_BALL = 32
_lock = threading.Lock()
_net = None
_model_error: str | None = None


def model_directory() -> Path:
    configured = os.environ.get("AI_REFEREE_MODEL_DIR")
    if configured:
        return Path(configured)
    if os.name == "nt":
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(root) / "AI Referee" / "models"
    return Path.home() / ".local" / "share" / "ai-referee" / "models"


def model_path() -> Path:
    return model_directory() / MODEL_FILENAME


def model_status() -> dict[str, Any]:
    path = model_path()
    return {
        "available": path.is_file() and path.stat().st_size > 100_000,
        "model": MODEL_FILENAME,
        "license": "Apache-2.0",
        "download_required": not path.is_file(),
        "error": _model_error,
        "capabilities": ["person_detection", "sports_ball_detection"],
        "limitations": [
            "No player pose or limb keypoints",
            "No player identity or team classification",
            "No contact/foul/handball/offside verdict",
            "No calibrated pitch geometry",
        ],
    }


def _ensure_model() -> Path:
    path = model_path()
    if path.is_file() and path.stat().st_size > 100_000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".download")
    request = urllib.request.Request(
        MODEL_URL, headers={"User-Agent": "AI-Referee/0.3 local-model"}
    )
    with urllib.request.urlopen(request, timeout=90) as response, temporary.open("wb") as target:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            target.write(chunk)
    if temporary.stat().st_size < 100_000:
        temporary.unlink(missing_ok=True)
        raise RuntimeError("Downloaded object-detection model is unexpectedly small.")
    temporary.replace(path)
    return path


def _load_net():
    global _net, _model_error
    if _net is not None:
        return _net
    with _lock:
        if _net is not None:
            return _net
        try:
            path = _ensure_model()
            # pathlib reads Unicode Windows paths correctly. OpenCV's filename
            # overload can fail on Windows when the user profile contains non-ASCII
            # characters (for example "František"). Pass the model bytes instead.
            model_bytes = path.read_bytes()
            if len(model_bytes) < 100_000:
                raise RuntimeError(
                    f"Model file is incomplete ({len(model_bytes)} bytes): {path.name}"
                )
            if model_bytes.startswith((b"version https://git-lfs", b"<!DOCTYPE html", b"<html")):
                raise RuntimeError(
                    "Downloaded model is not an ONNX binary (Git LFS pointer or HTML response)."
                )
            _net = cv2.dnn.readNetFromONNX(model_bytes)
            _net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            _net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            _model_error = None
            return _net
        except Exception as exc:
            _model_error = f"{type(exc).__name__}: {exc}"
            raise RuntimeError("Local object-detection model could not be loaded: " + _model_error) from exc


def _decode_yolox(output: np.ndarray, scale: float, original_width: int, original_height: int,
                  confidence_threshold: float) -> list[dict[str, Any]]:
    prediction = np.asarray(output)
    prediction = np.squeeze(prediction)
    if prediction.ndim != 2 or prediction.shape[-1] < 85:
        raise RuntimeError(f"Unexpected YOLOX output shape: {prediction.shape}")

    grids: list[np.ndarray] = []
    strides: list[int] = []
    for stride in (8, 16, 32):
        grid_h = INPUT_SIZE // stride
        grid_w = INPUT_SIZE // stride
        yy, xx = np.meshgrid(np.arange(grid_h), np.arange(grid_w), indexing="ij")
        grids.append(np.stack((xx, yy), axis=-1).reshape(-1, 2))
        strides.extend([stride] * (grid_h * grid_w))
    grid = np.concatenate(grids, axis=0).astype(np.float32)
    stride_array = np.asarray(strides, dtype=np.float32)
    if len(prediction) != len(grid):
        raise RuntimeError(f"YOLOX grid/output mismatch: {len(grid)} vs {len(prediction)}")

    decoded = prediction[:, :4].astype(np.float32).copy()
    decoded[:, :2] = (decoded[:, :2] + grid) * stride_array[:, None]
    decoded[:, 2:4] = np.exp(np.clip(decoded[:, 2:4], -10, 10)) * stride_array[:, None]
    scores = prediction[:, 4:5] * prediction[:, 5:85]
    class_ids = np.argmax(scores, axis=1)
    confidence = scores[np.arange(len(scores)), class_ids]

    selected = np.where(
        (confidence >= confidence_threshold)
        & np.isin(class_ids, [COCO_PERSON, COCO_SPORTS_BALL])
    )[0]
    boxes: list[list[int]] = []
    confidences: list[float] = []
    labels: list[int] = []
    for index in selected:
        cx, cy, width, height = decoded[index]
        left = int(max(0, (cx - width / 2) / scale))
        top = int(max(0, (cy - height / 2) / scale))
        right = int(min(original_width, (cx + width / 2) / scale))
        bottom = int(min(original_height, (cy + height / 2) / scale))
        if right <= left or bottom <= top:
            continue
        boxes.append([left, top, right - left, bottom - top])
        confidences.append(float(confidence[index]))
        labels.append(int(class_ids[index]))

    if not boxes:
        return []
    keep = cv2.dnn.NMSBoxes(boxes, confidences, confidence_threshold, 0.45)
    results = []
    for raw_index in np.asarray(keep).reshape(-1):
        i = int(raw_index)
        x, y, width, height = boxes[i]
        label = "person" if labels[i] == COCO_PERSON else "sports_ball"
        results.append({
            "label": label,
            "confidence": round(confidences[i], 4),
            "bbox": {"x": x, "y": y, "width": width, "height": height},
        })
    return results


def detect_people_and_ball(frame: np.ndarray, confidence_threshold: float = 0.25) -> list[dict[str, Any]]:
    """Return generic person/sports-ball boxes for one BGR frame."""
    if frame is None or frame.ndim != 3:
        raise ValueError("Expected a valid BGR video frame.")
    height, width = frame.shape[:2]
    scale = min(INPUT_SIZE / width, INPUT_SIZE / height)
    resized_width = max(1, int(round(width * scale)))
    resized_height = max(1, int(round(height * scale)))
    resized = cv2.resize(frame, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((INPUT_SIZE, INPUT_SIZE, 3), 114, dtype=np.uint8)
    canvas[:resized_height, :resized_width] = resized
    blob = cv2.dnn.blobFromImage(canvas, scalefactor=1.0, size=(INPUT_SIZE, INPUT_SIZE),
                                 mean=(0, 0, 0), swapRB=False, crop=False)
    net = _load_net()
    net.setInput(blob)
    output = net.forward()
    return _decode_yolox(output, scale, width, height, confidence_threshold)
