# AI Referee

Desktop prototype for football video review and decision support based on the IFAB Laws of the Game.

## Current status: 0.1.0 – Windows desktop prototype

Implemented:
- Electron desktop application with Czech and English interface.
- Video selection, drag-and-drop and playback.
- Local FastAPI service starts automatically with the desktop app.
- The Windows installer bundles the API runtime; end users do not need to install Python or Node.js.
- Installer creates Start menu and optional desktop shortcuts.

Not implemented yet:
- Actual video understanding, player/contact/ball detection or event timestamps.
- AI decision engine and IFAB rules retrieval.
- Multi-camera synchronisation, live screen analysis or professional VAR integration.

**Important:** the current Analyze action only confirms that the video reached the backend. It does not assess the incident and must not be used to make real refereeing decisions.

## Install on Windows

Download the latest successful AI-Referee-Windows-Installer artifact from the repository's GitHub Actions run, open the downloaded installer, and complete the setup. Start AI Referee from the desktop shortcut or Start menu. The local API starts and stops automatically with the app.

The installer is currently built for 64-bit Windows. The first launch may take a little longer while Windows checks the installer.

## Build locally (development)

Requirements: Node.js 20+, Python 3.11+.

1. Install Python dependencies: python -m pip install -r backend/requirements.txt
2. Install Node dependencies: npm install
3. Build the standalone API executable with PyInstaller:
   pyinstaller --noconfirm --clean --onefile --name ai-referee-api --paths backend --collect-all fastapi --collect-all starlette --collect-all uvicorn --collect-all multipart backend/launcher.py
4. Copy dist/ai-referee-api.exe to backend/dist/ai-referee-api.exe.
5. Run npm run dist:win.

For development, npm start launches Electron and starts the API using the local Python installation.

## Project structure

- electron/ – Electron main process and preload
- renderer/ – desktop interface and video player
- backend/app/ – FastAPI service
- backend/launcher.py – standalone API entry point
- .github/workflows/build-windows.yml – automatic Windows installer build

## Development roadmap

1. Stabilise upload, playback and packaged Windows startup.
2. Add video frame extraction and clip/timecode handling.
3. Integrate multimodal AI with explicit evidence references and uncertainty.
4. Build versioned IFAB rules retrieval and a tested decision protocol.
5. Validate against independently reviewed referee cases before presenting it as decision support.

Never place API keys in source code or commit a real .env file.
