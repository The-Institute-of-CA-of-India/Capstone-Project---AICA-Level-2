// Merch Visits desktop shell: serves the built web app from inside the installer.
const { app, BrowserWindow, protocol, net, shell, session, Menu } = require("electron");
const path = require("path");
const fs = require("fs");
const { pathToFileURL } = require("url");

const WEB = path.join(__dirname, "web");
protocol.registerSchemesAsPrivileged([
  { scheme: "app", privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, stream: true } },
]);

function resolveFile(urlPath) {
  let p = decodeURIComponent(urlPath.split("?")[0]);
  let f = path.normalize(path.join(WEB, p));
  if (!f.startsWith(WEB)) return path.join(WEB, "404.html");
  if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, "index.html");
  if (!fs.existsSync(f) && fs.existsSync(f + ".html")) f += ".html";
  if (!fs.existsSync(f)) f = path.join(WEB, "404.html");
  return f;
}

if (!app.requestSingleInstanceLock()) app.quit();

function createWindow() {
  const win = new BrowserWindow({
    width: 1400, height: 900, minWidth: 380, minHeight: 600,
    title: "Merch Visits", backgroundColor: "#0b2f2c", autoHideMenuBar: true,
    icon: path.join(__dirname, "icon.png"),
    webPreferences: { contextIsolation: true, sandbox: true },
  });
  win.loadURL("app://local/");
  // Maps / external links open in the normal browser
  win.webContents.setWindowOpenHandler(({ url }) => { if (/^https?:/.test(url)) shell.openExternal(url); return { action: "deny" }; });
  win.webContents.on("will-navigate", (e, url) => { if (/^https?:/.test(url)) { e.preventDefault(); shell.openExternal(url); } });
  return win;
}

app.whenReady().then(() => {
  protocol.handle("app", (req) => net.fetch(pathToFileURL(resolveFile(new URL(req.url).pathname)).toString()));
  session.defaultSession.setPermissionRequestHandler((_wc, perm, cb) => cb(["geolocation", "notifications", "media", "clipboard-sanitized-write"].includes(perm)));
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: "View", submenu: [{ role: "reload" }, { role: "togglefullscreen" }, { role: "zoomIn" }, { role: "zoomOut" }, { role: "resetZoom" }, { type: "separator" }, { label: "Phone size (salesman view)", click: (_m, w) => w && w.setSize(420, 860) }, { label: "Desktop size", click: (_m, w) => w && w.setSize(1400, 900) }] },
    { label: "Window", submenu: [{ label: "New window", accelerator: "CmdOrCtrl+N", click: () => createWindow() }, { role: "close" }] },
  ]));
  createWindow();
});
app.on("second-instance", () => { const w = BrowserWindow.getAllWindows()[0]; if (w) { if (w.isMinimized()) w.restore(); w.focus(); } });
app.on("window-all-closed", () => app.quit());
