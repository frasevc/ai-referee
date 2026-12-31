# AI Referee

Desktop prototype for football video review and decision support based on the IFAB Laws of the Game.

## Current status: 0.1.0 – upload and playback prototype

Implemented:
- Electron desktop shell for Windows, macOS and Linux.
- Czech and English interface.
- Local video selection, drag-and-drop and playback.
- FastAPI backend with upload validation and a health endpoint.
- Demo report clearly labelled as non-AI output.

Not implemented yet:
- Actual video understanding, player/contact/ball detection or event timestamps.
- AI decision engine and IFAB rules retrieval.
- Multi-camera synchronisation, live screen analysis or professional VAR integration.

**Important:** the current Analyze action only confirms that the video reached the backend. It does not assess the incident and must not be used to make real refereeing decisions.

## Requirements

- Node.js 20+ and npm
- Python 3.11+

## Run on Windows

Open two PowerShell windows in the project directory.

### 1. Start the API

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Keep this window running. The API health check is at http://127.0.0.1:8000/health.

### 2. Start the desktop app

In a second PowerShell window:

```powershell
npm install
npm start
```

Select a short football video and press **Analyze incident**. In this version the report is demonstration-only.

## Project structure

- `electron/` – Electron main process and preload
- `renderer/` – desktop interface and video player
- `backend/app/` – FastAPI service
- `backend/requirements.txt` – Python dependencies

## Development roadmap

1. Stabilise upload, playback and local API workflow.
2. Add video frame extraction and clip/timecode handling.
3. Integrate multimodal AI with explicit evidence references and uncertainty.
4. Build versioned IFAB rules retrieval and a tested decision protocol.
5. Validate against independently reviewed referee cases before presenting it as decision support.

Never place API keys in source code or commit a real `.env` file.
