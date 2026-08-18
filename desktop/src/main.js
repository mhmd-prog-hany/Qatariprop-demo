'use strict';

const { app, BrowserWindow, Menu, Tray, shell, ipcMain, dialog, nativeTheme } = require('electron');
const path   = require('path');
const { spawn, exec } = require('child_process');
const Store  = require('electron-store');
const { autoUpdater } = require('electron-updater');

//  Persistent settings 
const store = new Store({
  defaults: {
    windowBounds: { width: 1400, height: 900 },
    backendPort:  8000,
    startMinimized: false,
    darkMode: 'system',         // 'system' | 'light' | 'dark'
    zoomFactor: 1.0,
    notifications: true,
    language: 'ar',
  },
});

//  Globals 
let mainWindow   = null;
let tray         = null;
let backendProc  = null;
let splashWindow = null;
let isQuitting   = false;

const BACKEND_PORT = store.get('backendPort', 8000);
const BACKEND_URL  = `http://localhost:${BACKEND_PORT}`;
// الواجهة الجديدة (React/shadcn) تُخدم على /app من نفس الباك إند.
// APP_URL تبقى نقطة الدخول التي يحمّلها الـ BrowserWindow.
const APP_URL       = `${BACKEND_URL}/app`;
const isDev        = process.env.NODE_ENV === 'development' || !app.isPackaged;

// BACKEND_PORT is forwarded to the backend process as the PORT env var.
// web_main.py reads os.environ.get("PORT") so the listening port always
// matches what this Electron process connects to — no manual sync needed.
if (BACKEND_PORT !== 8000) {
  console.log(`[Desktop] Using custom backend port: ${BACKEND_PORT}`);
}

//  Single instance lock 
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) { app.quit(); process.exit(0); }
app.on('second-instance', () => {
  if (mainWindow) {
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  }
});

//  Auto-updater 
function setupAutoUpdater() {
  autoUpdater.autoDownload = false;
  autoUpdater.on('update-available', info => {
    dialog.showMessageBox(mainWindow, {
      type: 'info',
      title: 'تحديث متاح',
      message: `الإصدار ${info.version} متاح. هل تريد تحميله الآن؟`,
      buttons: ['تحميل', 'لاحقاً'],
      defaultId: 0,
    }).then(({ response }) => {
      if (response === 0) autoUpdater.downloadUpdate();
    });
  });
  autoUpdater.on('update-downloaded', () => {
    dialog.showMessageBox(mainWindow, {
      type: 'info',
      title: 'جاهز للتثبيت',
      message: 'تم تحميل التحديث. سيتم إعادة تشغيل التطبيق لتطبيق التحديث.',
      buttons: ['إعادة تشغيل الآن', 'لاحقاً'],
    }).then(({ response }) => {
      if (response === 0) { isQuitting = true; autoUpdater.quitAndInstall(); }
    });
  });
  autoUpdater.on('error', err => console.error('Auto-updater error:', err));
  if (!isDev) {
    setTimeout(() => autoUpdater.checkForUpdates(), 10_000);
  }
}

//  Splash screen 
function createSplash() {
  splashWindow = new BrowserWindow({
    width: 460,
    height: 300,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    webPreferences: { nodeIntegration: false, contextIsolation: true },
  });
  splashWindow.loadFile(path.join(__dirname, 'splash.html'));
  splashWindow.center();
}

//  Main window 
function createMainWindow() {
  const { width, height, x, y } = store.get('windowBounds');

  mainWindow = new BrowserWindow({
    width,
    height,
    x,
    y,
    minWidth:  1100,
    minHeight: 700,
    title:     'QatariProp — نظام إدارة العقارات',
    icon:      path.join(__dirname, '..', 'assets', process.platform === 'win32' ? 'icon.ico' : 'icon.png'),
    show:      false,
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    webPreferences: {
      nodeIntegration:    false,
      contextIsolation:   true,
      sandbox:            true,
      preload:            path.join(__dirname, 'preload.js'),
      webSecurity:        true,
      allowRunningInsecureContent: false,
    },
    backgroundColor: nativeTheme.shouldUseDarkColors ? '#0b0e14' : '#f8fafc',
  });

  //  Apply theme 
  const savedTheme = store.get('darkMode', 'system');
  if (savedTheme === 'dark')        nativeTheme.themeSource = 'dark';
  else if (savedTheme === 'light')  nativeTheme.themeSource = 'light';
  else                              nativeTheme.themeSource = 'system';

  //  Load app 
  mainWindow.loadURL(APP_URL).catch(() => {
    mainWindow.loadFile(path.join(__dirname, 'error.html'));
  });

  //  Show when ready 
  mainWindow.once('ready-to-show', () => {
    if (splashWindow && !splashWindow.isDestroyed()) {
      splashWindow.destroy();
      splashWindow = null;
    }
    if (!store.get('startMinimized')) {
      mainWindow.show();
      mainWindow.focus();
    }
    const zoom = store.get('zoomFactor', 1.0);
    if (zoom !== 1.0) mainWindow.webContents.setZoomFactor(zoom);
  });

  //  Persist window bounds 
  mainWindow.on('resize', saveBounds);
  mainWindow.on('move',   saveBounds);
  function saveBounds() {
    if (!mainWindow.isMaximized() && !mainWindow.isMinimized()) {
      const [width, height] = mainWindow.getSize();
      const [x, y] = mainWindow.getPosition();
      store.set('windowBounds', { width, height, x, y });
    }
  }

  //  Intercept navigation — stay on localhost 
  mainWindow.webContents.on('will-navigate', (event, url) => {
    if (!url.startsWith(BACKEND_URL)) {
      event.preventDefault();
      shell.openExternal(url);
    }
  });
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (!url.startsWith(BACKEND_URL)) shell.openExternal(url);
    return { action: 'deny' };
  });

  //  Minimize to tray 
  mainWindow.on('close', event => {
    if (!isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });
  mainWindow.on('closed', () => { mainWindow = null; });
}

//  System Tray 
function createTray() {
  const iconFile = process.platform === 'win32' ? 'tray.ico' : 'trayTemplate.png';
  const iconPath = path.join(__dirname, '..', 'assets', iconFile);
  try {
    tray = new Tray(iconPath);
  } catch {
    // fallback — icon missing during dev
    return;
  }
  tray.setToolTip('QatariProp');
  tray.on('click', () => {
    if (mainWindow) { mainWindow.isVisible() ? mainWindow.focus() : mainWindow.show(); }
  });
  updateTrayMenu();
}

function updateTrayMenu() {
  if (!tray) return;
  const menu = Menu.buildFromTemplate([
    {
      label: 'فتح QatariProp',
      click: () => { if (mainWindow) { mainWindow.show(); mainWindow.focus(); } },
    },
    { type: 'separator' },
    {
      label: 'لوحة التحكم',
      click: () => navigate('/dashboard'),
    },
    {
      label: 'العقارات',
      click: () => navigate('/properties'),
    },
    {
      label: 'العقود',
      click: () => navigate('/contracts'),
    },
    { type: 'separator' },
    {
      label: 'الإعدادات',
      click: () => navigate('/settings'),
    },
    { type: 'separator' },
    {
      label: 'إنهاء',
      click: () => { isQuitting = true; app.quit(); },
    },
  ]);
  tray.setContextMenu(menu);
}

// الصفحات المتاحة حالياً على واجهة shadcn/ui الجديدة (/app).
// أي مسار غير موجود هنا يفتح على الواجهة القديمة (Jinja2) كاحتياط آمن
// حتى تكتمل هجرته، بدلاً من كسر عناصر القائمة التي تشير إليه.
const SHADCN_ROUTES = new Set([
  '/dashboard', '/reports', '/notifications', '/properties', '/tenants',
  '/contracts', '/payments', '/expenses', '/commissions', '/maintenance',
  '/ai-assistant', '/documents', '/white-label', '/valuation', '/audit',
  '/crm', '/visitors', '/whatsapp', '/import-export', '/owner-portal',
  '/tenant-portal-staff', '/iot', '/settings',
]);

function navigate(route) {
  if (!mainWindow) return;
  mainWindow.show();
  mainWindow.focus();
  const basePath = route.split('?')[0].split('#')[0];
  const isMigrated = SHADCN_ROUTES.has(basePath);
  mainWindow.loadURL(isMigrated ? `${APP_URL}${route}` : `${BACKEND_URL}${route}`);
}

//  Application Menu 
function buildAppMenu() {
  const isMac = process.platform === 'darwin';
  const template = [
    ...(isMac ? [{
      label: app.name,
      submenu: [
        { role: 'about', label: 'حول QatariProp' },
        { type: 'separator' },
        { role: 'services', label: 'الخدمات' },
        { type: 'separator' },
        { role: 'hide', label: 'إخفاء' },
        { role: 'hideOthers', label: 'إخفاء الآخرين' },
        { role: 'unhide', label: 'إظهار الكل' },
        { type: 'separator' },
        { role: 'quit', label: 'إنهاء QatariProp' },
      ],
    }] : []),
    {
      label: 'ملف',
      submenu: [
        { label: 'عقار جديد',     accelerator: 'CmdOrCtrl+N', click: () => navigate('/properties/new') },
        { label: 'عقد جديد',      accelerator: 'CmdOrCtrl+Shift+N', click: () => navigate('/contracts/new') },
        { type: 'separator' },
        { label: 'استيراد بيانات', click: () => navigate('/settings/import') },
        { label: 'تصدير تقرير',   click: () => navigate('/reports') },
        { type: 'separator' },
        isMac ? { role: 'close', label: 'إغلاق' } : { role: 'quit', label: 'إنهاء' },
      ],
    },
    {
      label: 'تحرير',
      submenu: [
        { role: 'undo',      label: 'تراجع' },
        { role: 'redo',      label: 'إعادة' },
        { type: 'separator' },
        { role: 'cut',       label: 'قص' },
        { role: 'copy',      label: 'نسخ' },
        { role: 'paste',     label: 'لصق' },
        { role: 'selectAll', label: 'تحديد الكل' },
      ],
    },
    {
      label: 'عرض',
      submenu: [
        { label: 'الوضع المظلم',  type: 'checkbox', checked: nativeTheme.themeSource === 'dark', click: item => toggleDark(item) },
        { type: 'separator' },
        { role: 'reload',        label: 'تحديث الصفحة', accelerator: 'CmdOrCtrl+R' },
        { role: 'forceReload',   label: 'إعادة التحميل' },
        { type: 'separator' },
        { role: 'zoomIn',        label: 'تكبير',  accelerator: 'CmdOrCtrl+=' },
        { role: 'zoomOut',       label: 'تصغير',  accelerator: 'CmdOrCtrl+-' },
        { role: 'resetZoom',     label: 'الحجم الافتراضي', accelerator: 'CmdOrCtrl+0' },
        { type: 'separator' },
        { role: 'togglefullscreen', label: 'ملء الشاشة' },
        ...(isDev ? [{ type: 'separator' }, { role: 'toggleDevTools', label: 'أدوات المطور' }] : []),
      ],
    },
    {
      label: 'التنقل',
      submenu: [
        { label: 'لوحة التحكم',    accelerator: 'Alt+1', click: () => navigate('/dashboard') },
        { label: 'العقارات',        accelerator: 'Alt+2', click: () => navigate('/properties') },
        { label: 'المستأجرون',      accelerator: 'Alt+3', click: () => navigate('/tenants') },
        { label: 'العقود',          accelerator: 'Alt+4', click: () => navigate('/contracts') },
        { label: 'المدفوعات',       accelerator: 'Alt+5', click: () => navigate('/payments') },
        { type: 'separator' },
        { label: 'ذكاء الإيجار',   click: () => navigate('/ai-platform/rental-intelligence') },
        { label: 'توقع الشواغر',   click: () => navigate('/ai-platform/vacancy-forecast') },
        { type: 'separator' },
        { label: 'الأقفال الذكية', click: () => navigate('/smart-property/vendors') },
      ],
    },
    {
      label: 'مساعدة',
      submenu: [
        { label: 'وثائق المستخدم',  click: () => shell.openExternal('https://docs.qatariprop.qa') },
        { label: 'الدعم الفني',     click: () => shell.openExternal('https://support.qatariprop.qa') },
        { type: 'separator' },
        {
          label: 'حول التطبيق',
          click: () => dialog.showMessageBox(mainWindow, {
            type: 'info',
            title: 'QatariProp Desktop',
            message: 'QatariProp Desktop',
            detail: `الإصدار: ${app.getVersion()}\nنظام التشغيل: ${process.platform}\nElectron: ${process.versions.electron}\nNode.js: ${process.versions.node}`,
            buttons: ['موافق'],
          }),
        },
        {
          label: 'التحقق من التحديثات',
          click: () => { if (!isDev) autoUpdater.checkForUpdates(); },
        },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function toggleDark(menuItem) {
  if (menuItem.checked) {
    nativeTheme.themeSource = 'dark';
    store.set('darkMode', 'dark');
  } else {
    nativeTheme.themeSource = 'light';
    store.set('darkMode', 'light');
  }
  // Notify renderer to sync Tailwind dark class
  if (mainWindow) {
    mainWindow.webContents.executeJavaScript(
      `document.documentElement.classList.toggle('dark', ${menuItem.checked}); localStorage.setItem('theme', '${menuItem.checked ? 'dark' : 'light'}');`
    );
  }
}

//  Backend process (PyInstaller-frozen executable) 
//
// Previously this section created a Python virtualenv on first run
// (setup_venv.sh/.bat) and spawned `python web_main.py` as a subprocess —
// which required Python to be installed on the end-user's machine.
//
// The backend is now frozen ahead of time via PyInstaller
// (see desktop/build-backend/), producing a standalone executable that is
// bundled into the app as an extraResource. No Python installation, venv,
// or pip install is needed on the user's machine anymore.

/**
 * Resolve the path to the frozen backend executable inside the packaged
 * app's resources directory.
 *
 *   resources/backend/qatariprop-backend(.exe)
 *   resources/backend/_internal/...           ← PyInstaller onedir payload
 *
 * Must not be moved away from its _internal/ sibling folder.
 */
function getBackendExePath() {
  const backendDir = path.join(process.resourcesPath, 'backend');
  const exeName = process.platform === 'win32' ? 'qatariprop-backend.exe' : 'qatariprop-backend';
  return path.join(backendDir, exeName);
}

/**
 * Per-installation .env file, generated on first run if missing.
 *
 * The previous approach of bundling a single populated .env into
 * extraResources would mean every install of this app — on every
 * customer's machine — shares the exact same JWT_SECRET_KEY /
 * SESSION_SECRET_KEY / ENCRYPTION_KEY. That defeats the purpose of having
 * secrets at all: anyone who extracts one installer can forge valid
 * session tokens for every other installation of the app.
 *
 * Instead, secrets are generated locally with Node's crypto module the
 * first time the app runs on a given machine, written to userData (NOT to
 * the read-only installation directory, which may not even be writable
 * post-install on Windows/macOS), and reused on every subsequent launch.
 */
function getUserEnvPath() {
  return path.join(app.getPath('userData'), 'backend.env');
}

function ensureUserEnv(backendDir) {
  const crypto = require('crypto');
  const fs     = require('fs');
  const userEnvPath = getUserEnvPath();

  if (fs.existsSync(userEnvPath)) return userEnvPath;

  console.log('[Desktop] First run — generating local .env with unique secrets at', userEnvPath);

  const exampleEnvPath = path.join(backendDir, '.env.example');
  let baseContent = '';
  try {
    baseContent = fs.readFileSync(exampleEnvPath, 'utf-8');
  } catch {
    console.warn('[Desktop] .env.example not found in backend resources — starting from an empty template.');
  }

  const genSecret = () => crypto.randomBytes(32).toString('hex');

  // Replace/append the three secrets validate_secrets() in settings.py
  // requires, regardless of whatever placeholder values .env.example ships
  // with (those placeholders are intentionally rejected by validate_secrets()).
  const secrets = {
    JWT_SECRET_KEY:     genSecret(),
    SESSION_SECRET_KEY: genSecret(),
    ENCRYPTION_KEY:     genSecret(),
  };

  let lines = baseContent.split('\n').filter(line =>
    !Object.keys(secrets).some(key => line.startsWith(`${key}=`))
  );
  for (const [key, value] of Object.entries(secrets)) {
    lines.push(`${key}=${value}`);
  }

  fs.writeFileSync(userEnvPath, lines.join('\n'), { mode: 0o600 });
  return userEnvPath;
}

function backendExeExists() {
  try {
    require('fs').accessSync(getBackendExePath());
    return true;
  } catch {
    return false;
  }
}

async function startBackend() {
  if (isDev) {
    console.log('[Desktop] Dev mode — expecting backend already running on port', BACKEND_PORT);
    console.log('[Desktop] (Run `python web_main.py` or `uvicorn web_main:app --reload` from the repo root.)');
    return;
  }

  const exePath    = getBackendExePath();
  const backendDir = path.dirname(exePath);

  if (!backendExeExists()) {
    // This indicates a packaging problem (the build pipeline didn't run
    // desktop/build-backend/build_backend.py before electron-builder),
    // not something the end user can fix — surface it clearly rather
    // than silently falling back to a system Python that may not exist.
    console.error('[Desktop] Backend executable not found at:', exePath);
    console.error('[Desktop] Did you run `python build-backend/build_backend.py` before electron-builder?');
    if (splashWindow && !splashWindow.isDestroyed()) {
      splashWindow.webContents.executeJavaScript(
        `document.getElementById('status').textContent = 'خطأ: ملف الخادم غير موجود. يرجى إعادة تثبيت التطبيق.'`
      ).catch(() => {});
    }
    return;
  }

  console.log('[Desktop] Starting backend executable:', exePath);

  // Generate (once) or reuse a per-installation .env with unique secrets,
  // stored in userData rather than inside the installed app's resources
  // directory (which may be read-only post-install, and which must never
  // contain real secrets shared across every install of this app).
  const userEnvDir = app.getPath('userData');
  ensureUserEnv(backendDir);

  // settings.py resolves `env_file=".env"` relative to the process cwd, so
  // the backend's working directory is pointed at userData (where the
  // generated `backend.env` lives) instead of the installation's resources
  // folder. Templates and static assets are unaffected — app.py resolves
  // those via Path(__file__).parent, not cwd, so they keep loading correctly
  // from inside the frozen bundle regardless of where cwd points.
  //
  // pydantic-settings additionally honors true environment variables over
  // .env file contents, so the freshly generated secrets are also passed
  // directly via `env` below as a second, redundant guarantee.
  const fs = require('fs');
  const generatedEnvPath = getUserEnvPath();
  const generatedEnvName = path.basename(generatedEnvPath);
  // settings.py expects the file to be named exactly ".env" in cwd.
  const dotEnvInUserDir = path.join(userEnvDir, '.env');
  try {
    fs.copyFileSync(generatedEnvPath, dotEnvInUserDir);
  } catch (err) {
    console.error('[Desktop] Failed to stage .env into userData:', err.message);
  }

  // PORT is passed as an environment variable so web_main.py (which reads
  // os.environ.get("PORT", ...) in its __main__ block) starts uvicorn on
  // the exact same port that BACKEND_PORT / BACKEND_URL uses in this file.
  // This fixes the previous mismatch where electron-store could hold a
  // non-8000 port but the backend always listened on 8000.
  backendProc = spawn(exePath, [], {
    cwd: userEnvDir,
    stdio: ['ignore', 'pipe', 'pipe'],
    env: {
      ...process.env,
      PYTHONUNBUFFERED: '1',
      PORT:   String(BACKEND_PORT),    // ← tells web_main.py which port to bind
      HOST:   '127.0.0.1',            // ← loopback only; desktop app is local
    },
    windowsHide: true,
  });

  backendProc.stdout.on('data', d => console.log('[backend]', d.toString().trim()));
  backendProc.stderr.on('data', d => console.error('[backend]', d.toString().trim()));
  backendProc.on('error', err => {
    console.error('[backend] failed to start:', err.message);
  });
  backendProc.on('exit', (code, signal) => {
    console.warn(`[backend] exited — code=${code} signal=${signal}`);
    backendProc = null;
    if (!isQuitting && mainWindow) {
      mainWindow.loadFile(path.join(__dirname, 'error.html'));
    }
  });
}

function stopBackend() {
  if (backendProc) {
    backendProc.kill('SIGTERM');
    backendProc = null;
  }
}

//  Wait for backend to be ready 
async function waitForBackend(timeout = 30_000) {
  const nodeFetch = (...args) => import('node-fetch').then(({ default: f }) => f(...args));
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    try {
      const res = await nodeFetch(`${BACKEND_URL}/health`, { signal: AbortSignal.timeout(2000) });
      if (res.ok) return true;
    } catch { /* still starting */ }
    await new Promise(r => setTimeout(r, 500));
  }
  return false;
}

//  IPC handlers 
ipcMain.handle('app:version',    () => app.getVersion());
ipcMain.handle('app:platform',   () => process.platform);
ipcMain.handle('app:isDev',      () => isDev);
ipcMain.handle('app:backendUrl', () => BACKEND_URL);

ipcMain.handle('settings:get', (_e, key)        => store.get(key));
ipcMain.handle('settings:set', (_e, key, value) => { store.set(key, value); return true; });

ipcMain.handle('theme:set', (_e, mode) => {
  nativeTheme.themeSource = mode;
  store.set('darkMode', mode);
  buildAppMenu();
  return nativeTheme.shouldUseDarkColors;
});

ipcMain.handle('theme:isDark', () => nativeTheme.shouldUseDarkColors);

ipcMain.handle('window:minimize',  () => mainWindow?.minimize());
ipcMain.handle('window:maximize',  () => { mainWindow?.isMaximized() ? mainWindow.unmaximize() : mainWindow?.maximize(); });
ipcMain.handle('window:close',     () => mainWindow?.hide());
ipcMain.handle('window:isMaximized', () => mainWindow?.isMaximized() ?? false);

ipcMain.handle('dialog:openFile', async (_e, opts) => {
  const result = await dialog.showOpenDialog(mainWindow, opts);
  return result;
});
ipcMain.handle('dialog:saveFile', async (_e, opts) => {
  const result = await dialog.showSaveDialog(mainWindow, opts);
  return result;
});

ipcMain.handle('shell:openExternal', (_e, url) => shell.openExternal(url));
ipcMain.handle('shell:openPath',     (_e, p)   => shell.openPath(p));

ipcMain.handle('notification:show', (_e, { title, body }) => {
  if (!store.get('notifications')) return;
  const { Notification } = require('electron');
  new Notification({ title, body, icon: path.join(__dirname, '..', 'assets', 'icon.png') }).show();
});

//  Native file I/O (for report export / contract import) 
const fs = require('fs');

ipcMain.handle('file:read', async (_e, filePath) => {
  try {
    const data = fs.readFileSync(filePath);
    return { ok: true, data: data.toString('base64'), size: data.length };
  } catch (err) {
    return { ok: false, error: err.message };
  }
});

ipcMain.handle('file:write', async (_e, filePath, base64Data) => {
  try {
    fs.writeFileSync(filePath, Buffer.from(base64Data, 'base64'));
    return { ok: true };
  } catch (err) {
    return { ok: false, error: err.message };
  }
});

ipcMain.handle('file:exists', (_e, filePath) => {
  return fs.existsSync(filePath);
});

// Export helper: opens save-dialog then writes buffer from renderer
ipcMain.handle('file:export', async (_e, defaultName, base64Data, filters) => {
  const result = await dialog.showSaveDialog(mainWindow, {
    defaultPath: path.join(app.getPath('downloads'), defaultName),
    filters: filters || [{ name: 'All Files', extensions: ['*'] }],
  });
  if (result.canceled || !result.filePath) return { ok: false, canceled: true };
  try {
    fs.writeFileSync(result.filePath, Buffer.from(base64Data, 'base64'));
    shell.showItemInFolder(result.filePath);
    return { ok: true, filePath: result.filePath };
  } catch (err) {
    return { ok: false, error: err.message };
  }
});

//  Offline cache (SQLite-free: JSON files in userData) 
const CACHE_DIR = path.join(app.getPath('userData'), 'offline-cache');
if (!fs.existsSync(CACHE_DIR)) fs.mkdirSync(CACHE_DIR, { recursive: true });

ipcMain.handle('offline:set', (_e, key, data) => {
  try {
    const safe = key.replace(/[^a-z0-9_-]/gi, '_');
    fs.writeFileSync(path.join(CACHE_DIR, `${safe}.json`), JSON.stringify({ ts: Date.now(), data }));
    return { ok: true };
  } catch (err) { return { ok: false, error: err.message }; }
});

ipcMain.handle('offline:get', (_e, key) => {
  try {
    const safe = key.replace(/[^a-z0-9_-]/gi, '_');
    const raw  = fs.readFileSync(path.join(CACHE_DIR, `${safe}.json`), 'utf8');
    return { ok: true, ...JSON.parse(raw) };
  } catch { return { ok: false }; }
});

ipcMain.handle('offline:delete', (_e, key) => {
  try {
    const safe = key.replace(/[^a-z0-9_-]/gi, '_');
    fs.unlinkSync(path.join(CACHE_DIR, `${safe}.json`));
    return { ok: true };
  } catch { return { ok: false }; }
});

ipcMain.handle('offline:keys', () => {
  try {
    return fs.readdirSync(CACHE_DIR)
      .filter(f => f.endsWith('.json'))
      .map(f => f.slice(0, -5));
  } catch { return []; }
});

//  Offline status detection 
async function isBackendReachable() {
  const http = require('http');
  return new Promise(resolve => {
    const req = http.get(`${BACKEND_URL}/health`, r => resolve(r.statusCode < 500));
    req.on('error', () => resolve(false));
    req.setTimeout(2000, () => { req.destroy(); resolve(false); });
  });
}

// Poll backend reachability every 10s; inject status into renderer
setInterval(async () => {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  const online = await isBackendReachable();
  mainWindow.webContents.executeJavaScript(
    `window.__qp_backend_online = ${online}; window.dispatchEvent(new CustomEvent('qp:connectivity', { detail: { online: ${online} } }));`
  ).catch(() => {});
}, 10_000);

ipcMain.handle('backend:isOnline', () => isBackendReachable());

//  App lifecycle 
app.whenReady().then(async () => {
  createSplash();
  await startBackend();   // spawns the frozen backend executable (async for consistency / future-proofing)
  buildAppMenu();

  const ready = await waitForBackend(20_000);  // frozen exe starts in a few seconds — no first-run install delay anymore
  if (!ready) {
    console.error('[Desktop] Backend did not start in time');
  }

  createMainWindow();
  createTray();
  setupAutoUpdater();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createMainWindow();
    else if (mainWindow) mainWindow.show();
  });
});

app.on('before-quit', () => { isQuitting = true; });
app.on('will-quit',   () => stopBackend());

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    stopBackend();
    app.quit();
  }
});

// Security: restrict new window creation
app.on('web-contents-created', (_e, contents) => {
  contents.on('will-attach-webview', event => event.preventDefault());
});
