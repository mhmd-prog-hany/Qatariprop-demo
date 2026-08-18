'use strict';

const { contextBridge, ipcRenderer } = require('electron');

//  Expose a secure, minimal API to the renderer (web app) 
contextBridge.exposeInMainWorld('electronAPI', {

  // App info
  getVersion:    ()         => ipcRenderer.invoke('app:version'),
  getPlatform:   ()         => ipcRenderer.invoke('app:platform'),
  isDev:         ()         => ipcRenderer.invoke('app:isDev'),
  getBackendUrl: ()         => ipcRenderer.invoke('app:backendUrl'),

  // Settings
  getSetting:    (key)            => ipcRenderer.invoke('settings:get', key),
  setSetting:    (key, value)     => ipcRenderer.invoke('settings:set', key, value),

  // Theme
  setTheme:      (mode)           => ipcRenderer.invoke('theme:set', mode),
  isDarkMode:    ()               => ipcRenderer.invoke('theme:isDark'),
  onThemeChange: (callback) => {
    ipcRenderer.on('theme:changed', (_e, isDark) => callback(isDark));
    return () => ipcRenderer.removeAllListeners('theme:changed');
  },

  // Window controls (custom titlebar)
  minimizeWindow:   ()  => ipcRenderer.invoke('window:minimize'),
  maximizeWindow:   ()  => ipcRenderer.invoke('window:maximize'),
  closeWindow:      ()  => ipcRenderer.invoke('window:close'),
  isMaximized:      ()  => ipcRenderer.invoke('window:isMaximized'),

  // Dialogs
  openFileDialog: (options) => ipcRenderer.invoke('dialog:openFile', options),
  saveFileDialog: (options) => ipcRenderer.invoke('dialog:saveFile', options),

  // Shell
  openExternal: (url)  => ipcRenderer.invoke('shell:openExternal', url),
  openPath:     (path) => ipcRenderer.invoke('shell:openPath', path),

  // Notifications
  showNotification: (title, body) => ipcRenderer.invoke('notification:show', { title, body }),

  // Native file I/O
  readFile:    (filePath)                      => ipcRenderer.invoke('file:read', filePath),
  writeFile:   (filePath, base64Data)          => ipcRenderer.invoke('file:write', filePath, base64Data),
  fileExists:  (filePath)                      => ipcRenderer.invoke('file:exists', filePath),
  exportFile:  (defaultName, base64Data, filters) => ipcRenderer.invoke('file:export', defaultName, base64Data, filters),

  // Offline cache (persistent JSON store, survives app restart)
  offlineSet:    (key, data)  => ipcRenderer.invoke('offline:set', key, data),
  offlineGet:    (key)        => ipcRenderer.invoke('offline:get', key),
  offlineDelete: (key)        => ipcRenderer.invoke('offline:delete', key),
  offlineKeys:   ()           => ipcRenderer.invoke('offline:keys'),

  // Backend connectivity
  isBackendOnline: ()         => ipcRenderer.invoke('backend:isOnline'),
  onConnectivityChange: (callback) => {
    // Also fires when the 10s polling interval fires from main process
    const handler = (_e, online) => callback(online);
    ipcRenderer.on('backend:connectivity', handler);
    return () => ipcRenderer.removeListener('backend:connectivity', handler);
  },

  // Utility
  isElectron: true,
});

//  Inject desktop-mode class and theme synchronisation 
document.addEventListener('DOMContentLoaded', () => {
  document.documentElement.classList.add('electron-app');

  // Sync OS theme → Tailwind dark class
  ipcRenderer.invoke('theme:isDark').then(isDark => {
    if (isDark) document.documentElement.classList.add('dark');
    else        document.documentElement.classList.remove('dark');
  });

  ipcRenderer.on('theme:changed', (_e, isDark) => {
    document.documentElement.classList.toggle('dark', isDark);
  });
});
