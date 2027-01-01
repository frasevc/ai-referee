import base64
import os
import tempfile
from pathlib import Path

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .vision import POSE_CONNECTIONS, analyze_frame, update_player_tracks, vision_status

BUILD_ID = "0.4.0-build-1"
app = FastAPI(title="AI Referee API", version="0.4.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["null", "file://", "http://localhost", "http://127.0.0.1"],
    allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["*"],
)

MAX_FILE_SIZE = 200 * 1024 * 1024
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}
MAX_KEYFRAMES = 30
SAMPLE_INTERVAL_SECONDS = 2


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "mode": "local-video-inspection",
        "api_version": app.version,
        "build_id": BUILD_ID,
        "video_inspection": True,
        "ai_engine_connected": False,
        "decision_engine_connected": False,
        "object_detection_model": vision_status(),
        "incident_detection_connected": False,
    }


@app.get("/health/vision")
async def vision_health():
    """Load both local models and execute real object + pose inference."""
    import numpy as np
    try:
        result = analyze_frame(np.zeros((640, 640, 3), dtype=np.uint8))
        return {"status": "ok", "model_loaded": True, "pose_model_loaded": result["pose_model_loaded"],
                "inference": True, "detections": len(result["detections"]),
                "poses": len(result["players"]), "build_id": BUILD_ID}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Vision model check failed: {type(exc).__name__}: {exc}") from exc


@app.post("/api/analyze")
async def analyze_video(file: UploadFile = File(...), language: str = Form("cs")):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported video format")
    content = await file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Video exceeds 200 MB limit")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded video is empty")

    temp_path = None
    capture = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
            temp.write(content)
            temp_path = temp.name

        capture = cv2.VideoCapture(temp_path, cv2.CAP_FFMPEG)
        if not capture.isOpened():
            capture.release()
            capture = cv2.VideoCapture(temp_path)
        if not capture.isOpened():
            raise HTTPException(
                status_code=422,
                detail="Video decoder could not open this file. Try MP4 (H.264/AAC).",
            )

        reported_fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
        reported_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = reported_fps if 0 < reported_fps < 1000 else 0
        if width <= 0 or height <= 0:
            raise HTTPException(status_code=422, detail="Video has no readable image dimensions")

        # Decode sequentially instead of seeking to timestamps. Random seeking often
        # fails on variable-frame-rate and some phone/stream recordings.
        keyframes = []
        decoded_frames = 0
        next_sample_time = 0.0
        first_frame = None
        vision_frames = 0
        vision_error = None
        players = []
        detection_totals = {"person": 0, "sports_ball": 0}
        tracker = {"tracks": {}, "next_id": 1, "frame_index": 0}
        total_players = 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if first_frame is None:
                first_frame = frame
            decoded_frames += 1
            if fps > 0:
                current_time = (decoded_frames - 1) / fps
                should_sample = current_time + 0.001 >= next_sample_time
            else:
                # Unknown-FPS media: sample by decoded frame count using a conservative
                # estimate if metadata has a frame count, otherwise sample up to 30 frames.
                stride = max(1, reported_frames // MAX_KEYFRAMES) if reported_frames > 0 else 1
                current_time = None
                should_sample = (decoded_frames - 1) % stride == 0 and len(keyframes) < MAX_KEYFRAMES

            if should_sample and len(keyframes) < MAX_KEYFRAMES:
                detections = []
                players = []
                if vision_error is None:
                    try:
                        frame_analysis = analyze_frame(frame)
                        detections = frame_analysis["detections"]
                        players = frame_analysis["players"]
                        update_player_tracks(players, tracker, frame.shape)
                        total_players += len(players)
                        vision_frames += 1
                        for detection in detections:
                            detection_totals[detection["label"]] += 1
                    except Exception as exc:
                        # Keep video inspection available if first-run model download fails.
                        vision_error = f"{type(exc).__name__}: {exc}"

                frame_height, frame_width = frame.shape[:2]
                preview_width = min(960, frame_width)
                preview_height = max(1, int(frame_height * preview_width / frame_width))
                preview = cv2.resize(frame, (preview_width, preview_height))
                sx = preview_width / frame_width
                sy = preview_height / frame_height
                for detection in detections:
                    box = detection["bbox"]
                    x1, y1 = int(box["x"] * sx), int(box["y"] * sy)
                    x2, y2 = int((box["x"] + box["width"]) * sx), int((box["y"] + box["height"]) * sy)
                    color = (90, 235, 110) if detection["label"] == "person" else (40, 190, 255)
                    cv2.rectangle(preview, (x1, y1), x2, color, 2)
                    label = f'{detection["label"]} {detection["confidence"]:.2f}'
                    cv2.putText(preview, label, (x1, max(16, y1 - 5)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
                for player in players:
                    pb = player["bbox"]
                    x1, y1 = int(pb["x"] * sx), int(pb["y"] * sy)
                    x2, y2 = int((pb["x"] + pb["width"]) * sx), int((pb["y"] + pb["height"]) * sy)
                    team_color = (255, 170, 50) if player["team"] == "team_a" else ((180, 80, 230) if player["team"] == "team_b" else (170, 170, 170))
                    cv2.rectangle(preview, (x1, y1), (x2, y2), team_color, 2)
                    cv2.putText(preview, f'#{player.get("track_id", "?")} {player["team"]}',
                                (x1, max(16, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, team_color, 1, cv2.LINE_AA)
                    keypoints = player["keypoints"]
                    for start_index, end_index in POSE_CONNECTIONS:
                        start_point, end_point = keypoints[start_index], keypoints[end_index]
                        if start_point["visibility"] >= 0.35 and end_point["visibility"] >= 0.35:
                            start_xy = (int(start_point["x"] * sx), int(start_point["y"] * sy))
                            end_xy = (int(end_point["x"] * sx), int(end_point["y"] * sy))
                            cv2.line(preview, start_xy, end_xy, (40, 240, 240), 2, cv2.LINE_AA)
                    for point in keypoints:
                        if point["visibility"] >= 0.35:
                            px, py = int(point["x"] * sx), int(point["y"] * sy)
                            cv2.circle(preview, (px, py), 3, (20, 255, 255), -1)
                encoded_ok, encoded = cv2.imencode(
                    ".jpg", preview, [int(cv2.IMWRITE_JPEG_QUALITY), 82]
                )
                if encoded_ok:
                    keyframes.append({
                        "time_seconds": round(current_time, 2) if current_time is not None else None,
                        "frame_number": decoded_frames - 1,
                        "image_jpeg_base64": base64.b64encode(encoded.tobytes()).decode("ascii"),
                        "detections": detections,
                        "players": players,
                    })
                if fps > 0:
                    next_sample_time += SAMPLE_INTERVAL_SECONDS

        if decoded_frames == 0 or first_frame is None:
            raise HTTPException(
                status_code=422,
                detail="The file was opened, but no video frames could be decoded. Re-encode it as MP4 (H.264).",
            )
        if not keyframes:
            raise HTTPException(status_code=422, detail="Video decoded but no preview frames could be generated.")

        # Prefer the number actually decoded; container metadata can be absent or wrong.
        frame_count = decoded_frames
        duration = frame_count / fps if fps > 0 else 0
        duration_label = (
            f"{int(duration // 60):02d}:{int(duration % 60):02d}"
            if duration > 0 else "unknown"
        )

        return {
            "status": "inspected",
            "api_version": app.version,
            "filename": file.filename,
            "size_bytes": len(content),
            "language": language if language in {"cs", "en"} else "cs",
            "video": {
                "width": width,
                "height": height,
                "fps": round(fps, 3) if fps else None,
                "frame_count": frame_count,
                "container_reported_frame_count": reported_frames or None,
                "duration_seconds": round(duration, 2) if duration else None,
                "duration_label": duration_label,
            },
            "sampling": {
                "interval_seconds": SAMPLE_INTERVAL_SECONDS if fps else None,
                "frames_extracted": len(keyframes),
                "max_frames": MAX_KEYFRAMES,
            },
            "keyframes": keyframes,
            "object_detection": {
                "status": "available" if vision_frames else "unavailable",
                "model": vision_status(),
                "frames_analyzed": vision_frames,
                "detections": detection_totals,
                "players_detected_total": total_players,
                "pose_model": "MediaPipe Pose Landmarker Full",
                "team_classification": "jersey-color clustering (team_a/team_b/unknown)",
                "tracking": "sampled-frame IoU/center-distance tracker",
                "error": vision_error,
            },
            "incident_analysis": {
                "status": "not_implemented",
                "fouls_and_penalties": "not_assessed",
                "offside": "not_assessed",
                "handball": "not_assessed",
                "explanation": (
                    "Object boxes are visual evidence only. They are not sufficient to "
                    "establish contact, deliberate action, offside position at the exact "
                    "pass moment, handball criteria or an IFAB/VAR decision."
                ),
            },
            "ai_engine_connected": bool(vision_frames),
            "decision_engine_connected": False,
            "notice": (
                "The local vision pipeline detects people and sports-ball objects, estimates "
                "multi-person body landmarks, groups visible jersey colors and tracks "
                "players on sampled frames. It does not identify football incidents "
                "or make IFAB decisions."
            ),
        }
    finally:
        if capture is not None:
            capture.release()
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
