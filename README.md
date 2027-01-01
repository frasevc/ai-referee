# AI Referee

Free, local-first Windows desktop app for football video review. The project is designed to avoid paid cloud APIs and subscriptions.

## Current status: 0.2.5 – local video inspection and screen-capture test

Implemented:
- Electron desktop app with Czech and English interface.
- Video selection, drag-and-drop and playback.
- Local FastAPI service starts automatically with the desktop app.
- OpenCV video decoding and metadata inspection.
- Sequential frame decoding (more reliable than timestamp seeking for variable-frame-rate and some phone recordings).
- Uses the actually decoded frame count instead of trusting potentially incorrect container metadata.
- Extracts up to 30 preview keyframes.
- Reports explicit decoder errors instead of showing an apparently completed report with empty data.
- Screen/window capture test: choose a monitor or window, view a live preview and manually save still frames. This is capture only, not automatic analysis.
- Windows installer bundles the local API runtime; users do not need Python or Node.js.
- Video processing is local; no paid cloud AI service is used.

Not implemented:
- AI detection of players, ball, contacts, offside, handball or fouls.
- Automated interpretation of IFAB Laws or an AI decision/VAR intervention engine.
- Multi-camera synchronisation or continuous live-stream analysis.
- A validated or certified VAR system.

**Important:** this version performs technical video inspection and screen capture only. It does not decide whether an incident is a foul, offside, handball or penalty. Do not use it to make real refereeing decisions.

## Why an objective AI referee is a larger engineering task

A reliable decision cannot be inferred from a few arbitrary frames. Offside, handball and foul decisions require different evidence, temporal tracking, camera geometry, occlusion handling, the relevant IFAB rule version and explicit uncertainty handling. The system must also distinguish the correct on-field decision from the separate VAR intervention threshold. It must be validated against independently reviewed footage before its output can be described as reliable.

## Privacy and cost

Video inspection runs locally. No paid API key or subscription is required. This build does not download AI models. Future local AI models may require a first-run download and several gigabytes of disk space; model choice will depend on hardware and licensing.

## Install on Windows

Download the latest successful `AI-Referee-Windows-Installer` artifact from the project's GitHub Actions build, extract the ZIP and run the Windows installer. The installer targets 64-bit Windows.

## Build locally

Requirements: Node.js 20+, Python 3.11+.

1. Install Python dependencies: `python -m pip install -r backend/requirements.txt`
2. Install Node dependencies: `npm install`
3. Build the standalone API executable with PyInstaller (see `.github/workflows/build-windows.yml`).
4. Run `npm run dist:win`.

## Roadmap

1. Reliable local video decoding, metadata and sampled frame previews. (implemented)
2. Screen/window capture and shared frame-inspection pipeline. (capture test implemented; no AI inference)
3. Hardware detection and a properly licensed, free local computer-vision model for player/ball detection and tracking.
4. Event-specific models and calibrated geometry for offside, contact and handball evidence.
5. A versioned IFAB rules corpus and evidence-linked decision protocol that separates the on-field decision from the VAR intervention threshold.
6. Blind validation against independently reviewed referee cases, calibration and uncertainty reporting before presenting decision support as reliable.

Never put API keys or secrets in source control.
