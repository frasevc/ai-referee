import argparse
import os
import sys
from pathlib import Path

# PyInstaller one-file builds extract bundled modules into _MEIPASS.
# Add every plausible bundle root before importing the local "app" package.
_bundle_roots = [
    getattr(sys, "_MEIPASS", None),
    str(Path(__file__).resolve().parent),
    str(Path(sys.executable).resolve().parent),
]
for _root in reversed([p for p in _bundle_roots if p]):
    if _root not in sys.path:
        sys.path.insert(0, _root)

import uvicorn

try:
    from app.main import app
except Exception as exc:
    print("FATAL: could not import bundled backend package 'app.main'.", flush=True)
    print(f"Executable: {sys.executable}", flush=True)
    print(f"Frozen: {getattr(sys, 'frozen', False)}", flush=True)
    print(f"Bundle root: {getattr(sys, '_MEIPASS', '<none>')}", flush=True)
    print(f"Search path: {sys.path}", flush=True)
    raise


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
