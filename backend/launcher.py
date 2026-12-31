from app.main import app
import os\nimport uvicorn


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(os.environ.get("AI_REFEREE_PORT", "8000")),
        log_level="warning",
        access_log=False,
    )
