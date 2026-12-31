const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("backendApi", {\n  getUrl: () => ipcRenderer.invoke("backend:get-url")\n});\n\ncontextBridge.exposeInMainWorld("screenCapture", {
  listSources: () => ipcRenderer.invoke("screen:list-sources"),
  setSource: sourceId => ipcRenderer.invoke("screen:set-source", sourceId)
});
