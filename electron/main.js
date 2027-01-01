const { app, BrowserWindow, dialog, desktopCapturer, ipcMain, session } = require("electron");
const { spawn } = require("node:child_process");
const http = require("node:http");
const net = require("node:net");
const fs = require("node:fs");
const path = require("node:path");

let API_URL = null;
let mainWindow = null;
let backendProcess = null;
let backendLog = null;
let shuttingDown = false;
let selectedDisplaySourceId = null;

async function allocateBackendPort() {
  return await new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const port = server.address().port;
      server.close(error => error ? reject(error) : resolve(port));
    });
  });
}

async function startBackend() {
  const port = await allocateBackendPort();
  API_URL = `http://127.0.0.1:${port}`;
  const logPath = path.join(app.getPath("userData"), "backend.log");
  backendLog = fs.createWriteStream(logPath, { flags: "w" });
  backendLog.write(`AI Referee desktop 0.2.7 startup\\nPackaged: ${app.isPackaged}\\nBackend URL: ${API_URL}\\nStarted: ${new Date().toISOString()}\\n`);

  if (app.isPackaged) {
    const executable = path.join(process.resourcesPath, "backend", "ai-referee-api-0.2.7-build1.exe");
    backendLog.write("Backend executable: " + executable + "\\n");
    if (!fs.existsSync(executable)) throw new Error("Chybí součást backendu: " + executable);
    backendProcess = spawn(executable, ["--port", String(port)], {
      cwd: path.dirname(executable), windowsHide: true, stdio: ["ignore", "pipe", "pipe"],
      env: { ...process.env, AI_REFEREE_PORT: String(port) }
    });
  } else {
    const python = process.platform === "win32" ? "py" : "python3";
    const args = ["-3", "-m", "uvicorn", "app.main:app", "--app-dir",
      path.join(__dirname, "..", "backend"), "--host", "127.0.0.1", "--port", String(port)];
    backendProcess = spawn(python, args, {
      cwd: path.join(__dirname, ".."), windowsHide: true, stdio: ["ignore", "pipe", "pipe"],
      env: { ...process.env, AI_REFEREE_PORT: String(port) }
    });
  }

  backendProcess.on("spawn", () => backendLog?.write("Backend process spawned successfully.\\n"));
  backendProcess.stdout?.pipe(backendLog, { end: false });
  backendProcess.stderr?.pipe(backendLog, { end: false });
  backendProcess.on("error", error => backendLog?.write("\nBackend process error: " + error.message + "\n"));
  backendProcess.on("exit", (code, signal) => {
    if (!shuttingDown) backendLog?.write(`
Backend exited unexpectedly (code=${code}, signal=${signal})
`);
  });
}

function requestBackendHealth(timeoutMs = 2500) {
  return new Promise((resolve, reject) => {
    const request = http.get(API_URL + "/health", { timeout: timeoutMs }, response => {
      let body = "";
      response.setEncoding("utf8");
      response.on("data", chunk => { body += chunk; });
      response.on("end", () => {
        try { resolve({ statusCode: response.statusCode, health: JSON.parse(body) }); }
        catch { reject(new Error("Neplatná odpověď /health: " + body.slice(0, 500))); }
      });
    });
    request.on("timeout", () => request.destroy(new Error("Timeout při požadavku /health")));
    request.on("error", reject);
  });
}

async function waitForBackend(timeoutMs = 60000) {
  const deadline = Date.now() + timeoutMs;
  let lastError = "Zatím bez odpovědi";
  while (Date.now() < deadline) {
    if (shuttingDown || !backendProcess || backendProcess.exitCode !== null) {
      throw new Error("Backend se nepodařilo spustit. Poslední kontrola: " + lastError + ". Podrobnosti jsou v backend.log.");
    }
    try {
      const result = await requestBackendHealth();
      backendLog?.write("Health check HTTP " + result.statusCode + ": " + JSON.stringify(result.health) + "\\n");
      if (result.statusCode === 200 && result.health.status === "ok" &&
          result.health.mode === "local-video-inspection" && result.health.api_version === "0.2.7" && result.health.build_id === "0.2.7-build-1") return;
      lastError = "Neočekávaná odpověď /health (HTTP " + result.statusCode + ")";
      throw new Error(lastError);
    } catch (error) {
      lastError = error.message || String(error);
      if (lastError.startsWith("Neočekávaná odpověď") || lastError.startsWith("Neplatná odpověď")) throw error;
    }
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  backendLog?.write("Backend health check timed out. Last error: " + lastError + "\\n");
  throw new Error("Backend se nespustil v časovém limitu. Poslední kontrola: " + lastError + ". Zkontroluj backend.log.");
}

ipcMain.handle("backend:get-url", () => API_URL);
ipcMain.handle("screen:list-sources", async () => {
  const sources = await desktopCapturer.getSources({ types: ["screen", "window"], fetchWindowIcons: false });
  return sources.map(source => ({ id: source.id, name: source.name, kind: source.id.startsWith("screen:") ? "screen" : "window" }));
});
ipcMain.handle("screen:set-source", (_event, sourceId) => {
  if (typeof sourceId !== "string" || sourceId.length > 512) return false;
  selectedDisplaySourceId = sourceId;
  return true;
});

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
    await startBackend();
    await waitForBackend();
    session.defaultSession.setDisplayMediaRequestHandler(async (_request, callback) => {
      try {
        const sources = await desktopCapturer.getSources({ types: ["screen", "window"] });
        const source = sources.find(item => item.id === selectedDisplaySourceId);
        if (!source) return callback({});
        callback({ video: source, audio: false });
      } catch { callback({}); }
    });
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
