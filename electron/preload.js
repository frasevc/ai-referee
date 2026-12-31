const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("backendApi", {
  getUrl: () => ipcRenderer.invoke("backend:get-url")
});

contextBridge.exposeInMainWorld("screenCapture", {
  listSources: () => ipcRenderer.invoke("screen:list-sources"),
  setSource: sourceId => ipcRenderer.invoke("screen:set-source", sourceId)
});
