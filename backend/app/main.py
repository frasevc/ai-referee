import base64
import os
import tempfile
from pathlib import Path

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="AI Referee API", version="0.2.0")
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
    return {"status": "ok", "mode": "local-video-inspection",
            "video_inspection": True, "ai_engine_connected": False,
            "decision_engine_connected": False}


@app.post("/api/analyze")
async def analyze_video(file: UploadFile = File(...), language: str = Form("cs")):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported video format")
    content = await file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Video exceeds 200 MB limit")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    temp_path = None
    capture = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
            temp.write(content)
            temp_path = temp.name
        capture = cv2.VideoCapture(temp_path)
        if not capture.isOpened():
            raise HTTPException(status_code=422, detail="The video could not be decoded")

        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = frame_count / fps if fps > 0 and frame_count > 0 else 0
        if width <= 0 or height <= 0 or frame_count <= 0:
            raise HTTPException(status_code=422, detail="Video metadata is incomplete or unsupported")

        interval_frames = max(1, int(round(fps * SAMPLE_INTERVAL_SECONDS))) if fps > 0 else max(1, frame_count // MAX_KEYFRAMES)
        keyframes = []
        for index in list(range(0, frame_count, interval_frames))[:MAX_KEYFRAMES]:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok:
                continue
            preview_width = min(480, width)
            preview_height = max(1, int(height * preview_width / width))
            preview = cv2.resize(frame, (preview_width, preview_height))
            encoded_ok, encoded = cv2.imencode(".jpg", preview, [int(cv2.IMWRITE_JPEG_QUALITY), 72])
            if encoded_ok:
                keyframes.append({
                    "time_seconds": round(index / fps, 2) if fps > 0 else None,
                    "frame_number": index,
                    "image_jpeg_base64": base64.b64encode(encoded.tobytes()).decode("ascii"),
                })

        return {
            "status": "inspected", "filename": file.filename, "size_bytes": len(content),
            "language": language if language in {"cs", "en"} else "cs",
            "video": {"width": width, "height": height, "fps": round(fps, 3),
                      "frame_count": frame_count, "duration_seconds": round(duration, 2),
                      "duration_label": f"{int(duration // 60):02d}:{int(duration % 60):02d}" if duration else "unknown"},
            "sampling": {"interval_seconds": SAMPLE_INTERVAL_SECONDS,
                         "frames_extracted": len(keyframes), "max_frames": MAX_KEYFRAMES},
            "keyframes": keyframes, "ai_engine_connected": False,
            "decision_engine_connected": False,
            "notice": "Technical video inspection only. No player, ball, contact, offside or foul detection and no IFAB verdict have been performed.",
        }
    finally:
        if capture is not None:
            capture.release()
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
