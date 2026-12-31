import argparse
import os

import uvicorn
from app.main import app


def get_port():
    parser = argparse.ArgumentParser(description="AI Referee local API")
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("AI_REFEREE_PORT", "8000")),
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    return args.port


if __name__ == "__main__":
    port = get_port()
    print(f"Starting AI Referee API on 127.0.0.1:{port}", flush=True)
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        log_level="info",
        access_log=False,
    )
