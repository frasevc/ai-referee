const { app, BrowserWindow, dialog } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const API_URL = "http://127.0.0.1:8000";
let mainWindow = null;
let backendProcess = null;
let backendLog = null;
let shuttingDown = false;

function startBackend() {
  const logPath = path.join(app.getPath("userData"), "backend.log");
  backendLog = fs.createWriteStream(logPath, { flags: "a" });

  if (app.isPackaged) {
    const executable = path.join(process.resourcesPath, "backend", "ai-referee-api.exe");
    if (!fs.existsSync(executable)) throw new Error("Chybí součást backendu: " + executable);
    backendProcess = spawn(executable, [], {
      cwd: path.dirname(executable), windowsHide: true, stdio: ["ignore", "pipe", "pipe"]
    });
  } else {
    const python = process.platform === "win32" ? "py" : "python3";
    const args = ["-3", "-m", "uvicorn", "app.main:app", "--app-dir",
      path.join(__dirname, "..", "backend"), "--host", "127.0.0.1", "--port", "8000"];
    backendProcess = spawn(python, args, {
      cwd: path.join(__dirname, ".."), windowsHide: true, stdio: ["ignore", "pipe", "pipe"]
    });
  }

  backendProcess.stdout?.pipe(backendLog, { end: false });
  backendProcess.stderr?.pipe(backendLog, { end: false });
  backendProcess.on("error", error => backendLog?.write("\nBackend process error: " + error.message + "\n"));
  backendProcess.on("exit", (code, signal) => {
    if (!shuttingDown) backendLog?.write(`\nBackend exited unexpectedly (code=${code}, signal=${signal})\n`);
  });
}

async function waitForBackend(timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (shuttingDown || !backendProcess || backendProcess.exitCode !== null) {
      throw new Error("Backend se nepodařilo spustit. Podrobnosti jsou v backend.log.");
    }
    try {
      const response = await fetch(API_URL + "/health", { signal: AbortSignal.timeout(1000) });
      if (response.ok) return;
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 400));
  }
  throw new Error("Backend se nespustil v časovém limitu. Zkontroluj backend.log.");
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280, height: 850, minWidth: 900, minHeight: 650, show: false,
    backgroundColor: "#0b1220", title: "AI Referee",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true, nodeIntegration: false, sandbox: true
    }
  });
  mainWindow.loadFile(path.join(__dirname, "..", "renderer", "index.html"));
  mainWindow.once("ready-to-show", () => mainWindow?.show());
  mainWindow.on("closed", () => { mainWindow = null; });
}

function stopBackend() {
  shuttingDown = true;
  if (backendProcess && backendProcess.exitCode === null) backendProcess.kill();
  backendLog?.end();
}

app.whenReady().then(async () => {
  try {
    startBackend();
    await waitForBackend();
    createWindow();
  } catch (error) {
    dialog.showErrorBox("AI Referee – spuštění se nezdařilo",
      error.message + "\n\nLog backendu: " + path.join(app.getPath("userData"), "backend.log"));
    app.quit();
  }
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0 && backendProcess) createWindow();
  });
});

app.on("before-quit", stopBackend);
app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
