from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="AI Referee API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["null", "file://", "http://localhost", "http://127.0.0.1"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

MAX_FILE_SIZE = 200 * 1024 * 1024
ALLOWED_TYPES = {"video/mp4", "video/quicktime", "video/webm", "video/x-matroska"}


@app.get("/health")
async def health():
    return {"status": "ok", "mode": "demo", "ai_engine_connected": False}


@app.post("/api/analyze")
async def analyze_video(
    file: UploadFile = File(...),
    language: str = Form("cs"),
):
    if file.content_type not in ALLOWED_TYPES and not (file.filename or "").lower().endswith((".mp4", ".mov", ".webm", ".mkv")):
        raise HTTPException(status_code=415, detail="Unsupported video format")

    content = await file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Video exceeds 200 MB limit")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    # Deliberately honest demo response: no video understanding or AI verdict yet.
    return {
        "status": "demo",
        "filename": file.filename,
        "size_bytes": len(content),
        "language": language if language in {"cs", "en"} else "cs",
        "ai_engine_connected": False,
        "report": {
            "mode": "demo",
            "message": "The video was received. AI analysis is not implemented yet."
        },
    }
