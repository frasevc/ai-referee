# AI Referee

Free, local-first Windows desktop prototype for football video review. Designed to avoid paid cloud APIs and subscriptions.

## Current status: 0.2.1 – robust local video inspection and screen-capture test

Implemented:
- Electron desktop app with Czech and English interface.
- Video selection, drag-and-drop and playback.
- Local FastAPI service starts automatically with the desktop app.
- OpenCV inspection: video decode check, resolution, frame rate, frame count and duration.
- Sequentially decodes video frames (more reliable than timestamp seeking for variable-frame-rate and phone recordings) and extracts up to 30 preview keyframes.\n- Uses the actually decoded frame count instead of trusting potentially incorrect container metadata.\n- Reports explicit decoder errors instead of showing an apparently completed report with empty data.\n- Screen/window capture test: choose a monitor or window, view a live preview and manually save still frames. This is capture only, not automatic analysis.
- Windows installer bundles the local API runtime; users do not need Python or Node.js.
- No video is sent to a paid cloud AI service.

Not implemented yet:
- AI detection of players, ball, contact, offside, handball or fouls.
- Automated interpretation of IFAB Laws or an AI decision/VAR intervention engine.
- Screen/window capture, multi-camera synchronisation or live-stream analysis.
- A validated or certified VAR system.

**Important:** current analysis is technical video inspection and sampled frame previews only. It does not decide whether an incident is a foul, offside, handball or penalty. Do not use it to make real refereeing decisions.

## Privacy and cost

Video inspection runs locally. No paid API key or subscription is required. This build does not download AI models. Future local AI models may require a first-run download and several gigabytes of disk space; model choice will depend on hardware.

## Install on Windows

Download the latest successful AI-Referee-Windows-Installer artifact from GitHub Actions, run the installer and start AI Referee. The installer currently targets 64-bit Windows.

## Build locally

Requirements: Node.js 20+, Python 3.11+.

1. Install Python dependencies: python -m pip install -r backend/requirements.txt
2. Install Node dependencies: npm install
3. Build the standalone API executable:
   pyinstaller --noconfirm --clean --onefile --name ai-referee-api --paths backend --hidden-import app --hidden-import app.main --collect-all cv2 --collect-all numpy --collect-all fastapi --collect-all starlette --collect-all uvicorn --collect-all multipart backend/launcher.py
4. Copy dist/ai-referee-api.exe to backend/dist/ai-referee-api.exe.
5. Run npm run dist:win.

## Project structure

- electron/ – Electron main process and preload
- renderer/ – desktop interface and video player
- backend/app/ – FastAPI service and local video inspection
- .github/workflows/build-windows.yml – automatic Windows installer build

## Roadmap

1. Local video decoding, metadata and sampled frame previews. (implemented)
2. Screen/window capture and shared frame-inspection pipeline.
3. Hardware detection and optional free local computer-vision models.
4. Versioned IFAB rules corpus and evidence-linked decision protocol.
5. Validation against independently reviewed referee cases before presenting decision support as reliable.

Never put API keys or secrets in source control.
