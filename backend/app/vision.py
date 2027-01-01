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
        "capabilities": ["person_detection", "sports_ball_detection", "multi_person_pose", "limb_keypoints", "jersey_color_team_clustering", "player_tracking"],
        "limitations": [
            "Pose landmarks can be missed for small, distant or occluded players",
            "Team assignment is heuristic and based on visible jersey colors",
            "Player tracking IDs can change after occlusion or missed detections",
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


# MediaPipe Pose Landmarker Lite (Apache-2.0). The task bundle is downloaded
# separately on first use and cached beside the YOLOX model.
POSE_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task"
POSE_MODEL_FILENAME = "pose_landmarker_full.task"
POSE_MODEL_SHA256 = "5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1"
_pose_landmarker = None
_pose_error: str | None = None
_pose_lock = threading.Lock()
POSE_CONNECTIONS = [
    (7, 8), (7, 11), (8, 12), (11, 12),
    (11, 13), (13, 15), (15, 17), (15, 19), (15, 21),
    (12, 14), (14, 16), (16, 18), (16, 20), (16, 22),
    (11, 23), (12, 24), (23, 24),
    (23, 25), (25, 27), (27, 29), (29, 31),
    (24, 26), (26, 28), (28, 30), (30, 32),
]
POSE_NAMES = [
    "nose", "left_eye_inner", "left_eye", "left_eye_outer", "right_eye_inner",
    "right_eye", "right_eye_outer", "left_ear", "right_ear", "mouth_left",
    "mouth_right", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_pinky", "right_pinky", "left_index",
    "right_index", "left_thumb", "right_thumb", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle", "left_heel",
    "right_heel", "left_foot_index", "right_foot_index",
]


def pose_model_path() -> Path:
    return model_directory() / POSE_MODEL_FILENAME


def _ensure_pose_model() -> Path:
    import hashlib
    path = pose_model_path()
    if path.is_file():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest == POSE_MODEL_SHA256:
            return path
        path.unlink(missing_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".download")
    request = urllib.request.Request(POSE_MODEL_URL, headers={"User-Agent": "AI-Referee/0.4"})
    with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as target:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            target.write(chunk)
    digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
    if digest != POSE_MODEL_SHA256:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Pose model SHA-256 mismatch: {digest}")
    temporary.replace(path)
    return path


def _get_pose_landmarker():
    global _pose_landmarker, _pose_error
    if _pose_landmarker is not None:
        return _pose_landmarker
    with _pose_lock:
        if _pose_landmarker is not None:
            return _pose_landmarker
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision as mp_vision
            options = mp_vision.PoseLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_buffer=_ensure_pose_model().read_bytes()),
                running_mode=mp_vision.RunningMode.IMAGE,
                num_poses=20,
                min_pose_detection_confidence=0.35,
                min_pose_presence_confidence=0.35,
                min_tracking_confidence=0.35,
                output_segmentation_masks=False,
            )
            _pose_landmarker = mp_vision.PoseLandmarker.create_from_options(options)
            _pose_error = None
            return _pose_landmarker
        except Exception as exc:
            _pose_error = f"{type(exc).__name__}: {exc}"
            raise RuntimeError("Pose model could not be loaded: " + _pose_error) from exc


def _pose_bbox(points: list[dict[str, Any]], width: int, height: int) -> dict[str, int]:
    visible = [p for p in points if p["visibility"] >= 0.20]
    if not visible:
        return {"x": 0, "y": 0, "width": 0, "height": 0}
    xs = [p["x"] for p in visible]
    ys = [p["y"] for p in visible]
    x1, x2 = max(0, min(xs)), min(width - 1, max(xs))
    y1, y2 = max(0, min(ys)), min(height - 1, max(ys))
    return {"x": int(x1), "y": int(y1),
            "width": max(1, int(x2 - x1)), "height": max(1, int(y2 - y1))}


def _jersey_color(frame: np.ndarray, landmarks: list[Any]) -> dict[str, Any] | None:
    # Sample the central upper-body/torso region, not the grass or shorts.
    if len(landmarks) < 25:
        return None
    ls, rs, lh, rh = landmarks[11], landmarks[12], landmarks[23], landmarks[24]
    if min(float(ls.visibility), float(rs.visibility), float(lh.visibility), float(rh.visibility)) < 0.25:
        return None
    h, w = frame.shape[:2]
    shoulder_x = (float(ls.x) + float(rs.x)) * 0.5 * w
    shoulder_y = (float(ls.y) + float(rs.y)) * 0.5 * h
    hip_y = (float(lh.y) + float(rh.y)) * 0.5 * h
    shoulder_width = max(8.0, abs(float(ls.x) - float(rs.x)) * w)
    cx = int(shoulder_x)
    cy = int((shoulder_y * 0.35 + hip_y * 0.65))
    rx = max(3, int(shoulder_width * 0.28))
    ry = max(4, int(abs(hip_y - shoulder_y) * 0.18))
    x1, x2 = max(0, cx-rx), min(w, cx+rx+1)
    y1, y2 = max(0, cy-ry), min(h, cy+ry+1)
    if x2 <= x1 or y2 <= y1:
        return None
    crop = frame[y1:y2, x1:x2]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    pixels = hsv[(hsv[:, 1] > 45) & (hsv[:, 2] > 35) & (hsv[:, 2] < 250)]
    if len(pixels) < 8:
        return None
    median = np.median(pixels, axis=0)
    hsv_pixel = np.uint8([[median]])
    bgr = cv2.cvtColor(hsv_pixel, cv2.COLOR_HSV2BGR)[0, 0]
    hex_color = "#{:02X}{:02X}{:02X}".format(int(bgr[2]), int(bgr[1]), int(bgr[0]))
    return {"h": float(median[0]), "s": float(median[1]), "v": float(median[2]), "hex": hex_color}


def _assign_teams(players: list[dict[str, Any]]) -> None:
    colored = [p for p in players if p.get("jersey_color")]
    for player in players:
        player["team"] = "unknown"
        player["team_confidence"] = 0.0
    if len(colored) < 2:
        return
    # Cluster jersey colors in perceptual Lab space. Do not force a split if
    # the two kits are visually too similar in this frame.
    hsv = np.array([[[p["jersey_color"]["h"], p["jersey_color"]["s"], p["jersey_color"]["v"]]]
                    for p in colored], dtype=np.uint8)
    bgr = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    if len(colored) < 3:
        distance = float(np.linalg.norm(lab[0] - lab[1]))
        if distance < 22:
            return
        labels = np.array([0, 1], dtype=np.int32)
        centers = lab.copy()
    else:
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
        _compactness, labels, centers = cv2.kmeans(lab, 2, None, criteria, 5, cv2.KMEANS_PP_CENTERS)
        if float(np.linalg.norm(centers[0] - centers[1])) < 22:
            return
    # Stable A/B naming for a given frame: order clusters by median hue.
    hue_means = []
    for cluster in (0, 1):
        hues = [colored[i]["jersey_color"]["h"] for i in range(len(colored)) if int(labels[i]) == cluster]
        hue_means.append(float(np.median(hues)) if hues else 999.0)
    order = sorted((0, 1), key=lambda c: hue_means[c])
    cluster_names = {order[0]: "team_a", order[1]: "team_b"}
    separation = float(np.linalg.norm(centers[0] - centers[1]))
    for i, player in enumerate(colored):
        player["team"] = cluster_names[int(labels[i])]
        within_cluster_distance = float(np.linalg.norm(lab[i] - centers[int(labels[i])]))
        player["team_confidence"] = round(max(0.5, min(0.95, 0.55 + separation / 100 - within_cluster_distance / 200)), 2)


def analyze_frame(frame: np.ndarray) -> dict[str, Any]:
    """Run object detection, multi-person pose estimation and jersey-color grouping."""
    detections = detect_people_and_ball(frame)
    height, width = frame.shape[:2]
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    import mediapipe as mp
    result = _get_pose_landmarker().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    players: list[dict[str, Any]] = []
    for pose_index, pose in enumerate(result.pose_landmarks):
        points = []
        raw_points = []
        for index, landmark in enumerate(pose):
            point = {
                "name": POSE_NAMES[index],
                "x": round(float(landmark.x) * width, 2),
                "y": round(float(landmark.y) * height, 2),
                "z": round(float(landmark.z), 4),
                "visibility": round(float(landmark.visibility), 3),
            }
            points.append(point)
            raw_points.append(landmark)
        bbox = _pose_bbox(points, width, height)
        if bbox["width"] < 3 or bbox["height"] < 3:
            continue
        color = _jersey_color(frame, raw_points)
        players.append({
            "pose_index": pose_index,
            "bbox": bbox,
            "keypoints": points,
            "jersey_color": color,
            "team": "unknown",
            "team_confidence": 0.0,
        })
    _assign_teams(players)
    return {"detections": detections, "players": players,
            "pose_model": POSE_MODEL_FILENAME, "pose_model_loaded": True}


def update_player_tracks(players: list[dict[str, Any]], tracker: dict[str, Any],
                         frame_shape: tuple[int, ...]) -> None:
    """Greedy IoU/center-distance tracker for sampled frames; IDs may reset after occlusion."""
    h, w = frame_shape[:2]
    diagonal = max(1.0, float((w*w + h*h) ** 0.5))
    tracks = tracker.setdefault("tracks", {})
    used: set[int] = set()
    for player in players:
        box = player["bbox"]
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2
        best_id, best_score = None, -1.0
        for track_id, old in tracks.items():
            tid = int(track_id)
            if tid in used or tracker.get("frame_index", 0) - old["last_seen"] > 4:
                continue
            ob = old["bbox"]
            ox, oy = ob["x"] + ob["width"]/2, ob["y"] + ob["height"]/2
            distance = ((cx-ox)**2 + (cy-oy)**2) ** 0.5 / diagonal
            ix1, iy1 = max(box["x"], ob["x"]), max(box["y"], ob["y"])
            ix2 = min(box["x"]+box["width"], ob["x"]+ob["width"])
            iy2 = min(box["y"]+box["height"], ob["y"]+ob["height"])
            inter = max(0, ix2-ix1) * max(0, iy2-iy1)
            union = box["width"]*box["height"] + ob["width"]*ob["height"] - inter
            iou = inter / union if union else 0.0
            score = max(iou, 1.0-distance/0.16) if distance < 0.16 else iou
            if (iou > 0.02 or distance < 0.08) and score > best_score:
                best_id, best_score = tid, score
        if best_id is None:
            best_id = int(tracker.get("next_id", 1))
            tracker["next_id"] = best_id + 1
        used.add(best_id)
        player["track_id"] = best_id
        if best_id in tracks:
            tracks[best_id]["bbox"] = box
            tracks[best_id]["last_seen"] = tracker.get("frame_index", 0)
            if player.get("jersey_color"):
                tracks[best_id]["jersey_color"] = player["jersey_color"]
                tracks[best_id]["team"] = player["team"]
        else:
            tracks[best_id] = {"bbox": box, "last_seen": tracker.get("frame_index", 0),
                               "jersey_color": player.get("jersey_color"), "team": player["team"]}
    tracker["frame_index"] = int(tracker.get("frame_index", 0)) + 1


def vision_status() -> dict[str, Any]:
    base = model_status()
    pose_path = pose_model_path()
    base["pose_model"] = POSE_MODEL_FILENAME
    base["pose_model_available"] = pose_path.is_file() and pose_path.stat().st_size > 1_000_000
    base["pose_model_error"] = _pose_error
    base["capabilities"] = ["person_detection", "sports_ball_detection", "multi_person_pose",
                            "limb_keypoints", "jersey_color_team_clustering", "sampled_frame_player_tracking"]
    base["limitations"] = ["Small, distant or occluded players may have missing keypoints",
                           "Team labels are heuristic and depend on visible jersey colors",
                           "Tracking IDs may change after long occlusion or missed sampled frames",
                           "No foul, handball or offside verdict is implemented"]
    return base
