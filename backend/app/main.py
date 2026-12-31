import base64
import os
import tempfile
from pathlib import Path

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="AI Referee API", version="0.2.4")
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
        "video_inspection": True,
        "ai_engine_connected": False,
        "decision_engine_connected": False,
    }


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
                frame_height, frame_width = frame.shape[:2]
                preview_width = min(640, frame_width)
                preview_height = max(1, int(frame_height * preview_width / frame_width))
                preview = cv2.resize(frame, (preview_width, preview_height))
                encoded_ok, encoded = cv2.imencode(
                    ".jpg", preview, [int(cv2.IMWRITE_JPEG_QUALITY), 78]
                )
                if encoded_ok:
                    keyframes.append({
                        "time_seconds": round(current_time, 2) if current_time is not None else None,
                        "frame_number": decoded_frames - 1,
                        "image_jpeg_base64": base64.b64encode(encoded.tobytes()).decode("ascii"),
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
            "ai_engine_connected": False,
            "decision_engine_connected": False,
            "notice": (
                "Technical video inspection only. No player, ball, contact, offside or "
                "foul detection and no IFAB verdict have been performed."
            ),
        }
    finally:
        if capture is not None:
            capture.release()
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
