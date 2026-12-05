/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Electron shell: ek window, ek action registry. Renderer ke paas node ya store ka access nahi —
 * sab kuch IPC se registry.invoke() par jata hai.
 *
 * Ye module production aur test-harness dono entry points se use hota hai. Journey code yahan
 * import nahi hota; harness apne `JourneyHooks` pass karta hai, isliye packaged `main.cjs` me
 * seeding/assertions ka ek line bhi nahi jata.
 */
import { app, BrowserWindow, ipcMain, Menu, safeStorage } from "electron";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { createActionRegistry, type ActionRegistry } from "./index.js";
import { dataOf } from "./result.js";
import { AGENT_CHANNELS, INVOKE_CHANNEL, LIST_CHANNEL, READY_CHANNEL, isActionRequest, type AgentEnvelope } from "./ipc.js";
import { AgentConfigStore } from "./agent/config.js";
import { loadEnvDefaults, type EnvDefaults } from "./agent/env.js";
import { createPendingApprovals } from "./agent/pending.js";
import { AgentError } from "./agent/config.js";
import { createAgentService, type AgentService } from "./agent/service.js";
import type { NavScreen } from "./agent/catalog.js";
import type { Cipher } from "./agent/types.js";

export type Mode = "app" | "smoke" | "screenshot" | "journey";

export interface JourneyHooks {
  seed(registry: ActionRegistry): void;
  check(window: BrowserWindow, shoot: (path: string) => Promise<void>): Promise<string>;
}

export interface ShellOptions {
  /** Assets (migrations, preload, index.html, icon) ka folder; harness build dist ko point karta hai. */
  assetsDir?: string;
  /** Sirf `mode: "journey"` ke liye. */
  journey?: JourneyHooks;
  /** Harness ke liye explicit AI defaults; ephemeral modes khud `.env` kabhi nahi padhte. */
  envDefaults?: EnvDefaults | undefined;
}

const CAPTURE_DELAY_MS = 400;
const TIMEOUT_MS = 20_000;
const MAX_SHOT_WIDTH = 1280;

export function createShell(mode: Mode, options: ShellOptions = {}): void {
  const assets = options.assetsDir ?? __dirname;
  const ephemeral = mode !== "app";
  // Smoke/screenshot/journey asli userData ko chhute nahi — temp root, exit par delete.
  const ephemeralRoot = join(tmpdir(), `opentally-shell-${process.pid}`);
  const screenshotPath = screenshotTarget(process.argv);

  app.disableHardwareAcceleration();
  app.setName("OpenTally");
  app.setAppUserModelId("org.opentally.desktop");

  const registry = createActionRegistry({
    dataRoot: ephemeral ? ephemeralRoot : join(app.getPath("userData"), "companies"),
    // Bundle ke saath copy hui SQL files; store ka default path bundle me resolve nahi hota.
    migrationsDir: join(assets, "migrations"),
  });

  // Agent harness: API key OS keychain (safeStorage) se encrypt hoti hai; cipher na mile to
  // service key sirf memory me rakhti hai aur status me saaf likha aata hai.
  const cipher: Cipher | undefined = safeStorage.isEncryptionAvailable()
    ? {
        encrypt: (text) => safeStorage.encryptString(text).toString("base64"),
        decrypt: (payload) => safeStorage.decryptString(Buffer.from(payload, "base64")),
      }
    : undefined;
  let mainWindow: BrowserWindow | null = null;
  const approvals = createPendingApprovals((prompt) => {
    if (mainWindow === null || mainWindow.isDestroyed()) return false;
    mainWindow.webContents.send(AGENT_CHANNELS.approval, prompt);
    return true;
  });
  const agent: AgentService = createAgentService({
    registry,
    config: new AgentConfigStore({
      filePath: join(ephemeral ? ephemeralRoot : app.getPath("userData"), "agent.json"),
      cipher,
    }),
    // `.env` sirf unpackaged dev app me; smoke/screenshot/journey asli key kabhi nahi uthate.
    envDefaults:
      options.envDefaults ??
      (!ephemeral && !app.isPackaged ? loadEnvDefaults(process.env, join(assets, "..", "..", "..", ".env")) : undefined),
    approve: approvals.approve,
    navigate: (screen: NavScreen) => {
      mainWindow?.webContents.send(AGENT_CHANNELS.navigate, screen);
    },
  });

  const envelope = async <T,>(work: () => T | Promise<T>): Promise<AgentEnvelope<T>> => {
    try {
      return { ok: true, data: await work() };
    } catch (error) {
      return {
        ok: false,
        error: {
          code: error instanceof AgentError ? error.code : "agent.error",
          message: messageOf(error),
        },
      };
    }
  };

  ipcMain.handle(AGENT_CHANNELS.status, () => envelope(() => agent.status()));
  ipcMain.handle(AGENT_CHANNELS.discover, (_event, input: unknown) =>
    envelope(() => agent.discover(asDiscoverInput(input))),
  );
  ipcMain.handle(AGENT_CHANNELS.connect, (_event, payload: unknown) =>
    envelope(() => agent.connect(textField(payload, "model"))),
  );
  ipcMain.handle(AGENT_CHANNELS.disconnect, () =>
    envelope(() => {
      agent.disconnect();
      return null;
    }),
  );
  ipcMain.handle(AGENT_CHANNELS.chat, (_event, payload: unknown) =>
    envelope(() => agent.chat(textField(payload, "prompt"), optionalTextField(payload, "view"))),
  );
  ipcMain.handle(AGENT_CHANNELS.respond, (event, payload: unknown) => {
    // Haan sirf usi window se maani jati hai jisko poochha gaya tha.
    if (event.sender !== mainWindow?.webContents) return;
    approvals.respond(textField(payload, "id"), booleanField(payload, "approved"));
  });
  ipcMain.handle(AGENT_CHANNELS.mcpList, () => envelope(() => agent.mcpList()));
  ipcMain.handle(AGENT_CHANNELS.mcpUpsert, (_event, input: unknown) =>
    envelope(() => agent.mcpUpsert(asMcpInput(input))),
  );
  ipcMain.handle(AGENT_CHANNELS.mcpRemove, (_event, payload: unknown) =>
    envelope(() => agent.mcpRemove(textField(payload, "id"))),
  );
  ipcMain.handle(AGENT_CHANNELS.mcpTest, (_event, payload: unknown) =>
    envelope(() => agent.mcpTest(textField(payload, "id"))),
  );
  ipcMain.handle(AGENT_CHANNELS.mcpToggle, (_event, payload: unknown) =>
    envelope(() => agent.mcpToggle(textField(payload, "id"), booleanField(payload, "enabled"))),
  );

  ipcMain.handle(INVOKE_CHANNEL, (_event, request: unknown) => {
    if (!isActionRequest(request)) {
      return { ok: false, traceId: "ipc", error: { code: "ipc.request", message: "malformed action request" } };
    }
    return registry.invoke(request.action, request.input);
  });

  ipcMain.handle(LIST_CHANNEL, () => registry.list());

  function createWindow(): BrowserWindow {
    const window = new BrowserWindow({
      width: 1100,
      height: 760,
      // Ephemeral modes me window dikhti hai par focus nahi chhinti; app mode me normal.
      show: !ephemeral,
      title: "OpenTally",
      icon: join(assets, "icon.png"),
      backgroundColor: "#1B365D",
      autoHideMenuBar: true,
      webPreferences: {
        preload: join(assets, "preload.cjs"),
        contextIsolation: true,
        nodeIntegration: false,
        sandbox: true,
      },
    });

    // Shell ko sirf apna local page dekhna hai: koi navigation ya naya window nahi.
    window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    window.webContents.on("will-navigate", (event) => event.preventDefault());
    // Reload ya close par dialog gayab ho jata hai; latke hue approvals na maane jayein.
    window.webContents.on("did-start-loading", () => approvals.rejectAll());
    window.on("closed", () => approvals.rejectAll());
    window.webContents.on("render-process-gone", (_event, details) => {
      approvals.rejectAll();
      console.error(`renderer gone: ${details.reason}`);
      if (ephemeral) finish(1);
    });

    mainWindow = window;
    void window.loadFile(join(assets, "index.html"));
    return window;
  }

  /** Smoke: asli store chalta hai — migration SQL, sqlite, registry, seed — sab ek saath. */
  function smokeData(): boolean {
    try {
      const company = dataOf<{ id: string }>(
        registry.invoke("company.create", { name: "Smoke Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" }),
        "company.create",
      );
      const groups = dataOf<unknown[]>(registry.invoke("masters.groups.list"), "masters.groups.list");
      registry.invoke("company.close");
      if (groups.length !== 28) {
        console.error(`smoke: expected 28 seeded groups after create, got ${groups.length}`);
        return false;
      }
      console.log(`SMOKE_OK groups=${groups.length} company=${company.id}`);
      return true;
    } catch (error) {
      console.error(`smoke: ${messageOf(error)}`);
      return false;
    }
  }

  async function shotPng(window: BrowserWindow): Promise<{ png: Buffer; width: number; height: number }> {
    // Pehla frame kabhi khali aata hai (window abhi paint hui ho); kuch retry ke baad hi fail karo.
    let shot = await window.webContents.capturePage();
    for (let attempt = 0; attempt < 5 && shot.getSize().width === 0; attempt += 1) {
      await new Promise((done) => setTimeout(done, 250));
      shot = await window.webContents.capturePage();
    }
    // HiDPI par capture physical pixels deta hai; file ko 1280 px par cap karte hain.
    const image = shot.getSize().width > MAX_SHOT_WIDTH ? shot.resize({ width: MAX_SHOT_WIDTH, quality: "best" }) : shot;
    const { width, height } = image.getSize();
    if (width === 0 || height === 0) throw new Error("captured an empty image");
    return { png: image.toPNG(), width, height };
  }

  async function writeScreenshot(window: BrowserWindow, path: string): Promise<void> {
    const { png, width, height } = await shotPng(window);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, png);
    console.log(`SCREENSHOT ${resolve(path)} ${width}x${height}`);
  }

  /** Ephemeral modes ka ek hi exit: company band, windows band, temp data root delete, exit code. */
  function finish(code: number): void {
    // Khula SQLite handle Windows par folder ko lock rakhta hai; close pehle, warna cleanup fail hoti.
    try {
      registry.invoke("company.close");
    } catch (error) {
      console.error(`cleanup: company.close failed: ${messageOf(error)}`);
    }
    agent.close();
    for (const window of BrowserWindow.getAllWindows()) window.destroy();
    try {
      rmSync(ephemeralRoot, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
    } catch (error) {
      // Cleanup fail hone par bhi exit code sahi rehna chahiye.
      console.error(`cleanup: cannot remove ${ephemeralRoot}: ${messageOf(error)}`);
    }
    app.exit(code);
  }

  void app.whenReady().then(() => {
    // Default OS menu (File/Edit/View…) Tally jaisi chrome me nahi chahiye.
    Menu.setApplicationMenu(null);

    if (mode === "app") {
      createWindow();
      app.on("activate", () => {
        if (BrowserWindow.getAllWindows().length === 0) createWindow();
      });
      return;
    }

    if (mode === "journey" && options.journey === undefined) {
      console.error("journey mode needs hooks; use the harness entry (npm run desktop:journey)");
      finish(1);
      return;
    }

    try {
      if (mode === "smoke" && !smokeData()) {
        finish(1);
        return;
      }
      // Seed window se pehle: renderer ka pehla refresh open company ke saath hi chale.
      if (mode === "journey") options.journey!.seed(registry);
    } catch (error) {
      console.error(`${mode}: ${messageOf(error)}`);
      finish(1);
      return;
    }

    const window = createWindow();
    // Smoke hidden hi rehta hai; screenshot/journey ko paint ke liye dikhna chahiye (bina focus).
    if (mode !== "smoke") window.showInactive();

    const timer = setTimeout(() => {
      console.error("shell: renderer did not become ready in time");
      finish(1);
    }, TIMEOUT_MS);

    ipcMain.once(READY_CHANNEL, () => {
      clearTimeout(timer);

      if (mode === "screenshot") {
        // Ek frame paint hone do, phir capture.
        setTimeout(() => {
          void writeScreenshot(window, screenshotPath).then(
            () => finish(0),
            (error: unknown) => {
              console.error(`screenshot failed: ${messageOf(error)}`);
              finish(1);
            },
          );
        }, CAPTURE_DELAY_MS);
        return;
      }

      if (mode === "journey") {
        void options
          .journey!.check(window, (path) => writeScreenshot(window, path))
          .then(
            (screens) => {
              console.log(`JOURNEY_OK screens=${screens}`);
              finish(0);
            },
            (error: unknown) => {
              console.error(`journey failed: ${messageOf(error)}`);
              finish(1);
            },
          );
        return;
      }

      console.log(`WINDOW_READY actions=${registry.list().length}`);
      finish(0);
    });
  });

  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") app.quit();
  });
}

function screenshotTarget(argv: string[]): string {
  const index = argv.indexOf("--screenshot");
  const candidate = argv[index + 1];
  return resolve(candidate && !candidate.startsWith("--") ? candidate : "Target/screenshots/shell.png");
}

function record(value: unknown, label: string): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new AgentError("agent.input", `${label} must be an object`);
  }
  return value as Record<string, unknown>;
}

function textField(value: unknown, key: string): string {
  const input = record(value, "agent request");
  const field = input[key];
  if (typeof field !== "string" || field.trim() === "") throw new AgentError("agent.input", `${key} is required`);
  return field;
}

function optionalTextField(value: unknown, key: string): string | undefined {
  const input = record(value, "agent request");
  const field = input[key];
  if (field === undefined) return undefined;
  if (typeof field !== "string") throw new AgentError("agent.input", `${key} must be text`);
  return field;
}

function booleanField(value: unknown, key: string): boolean {
  const input = record(value, "agent request");
  const field = input[key];
  if (typeof field !== "boolean") throw new AgentError("agent.input", `${key} must be true or false`);
  return field;
}

function asDiscoverInput(value: unknown) {
  const input = record(value, "discover request");
  const provider = input.provider === "anthropic" ? "anthropic" : input.provider === "openai" ? "openai" : undefined;
  if (provider === undefined) throw new AgentError("agent.input", "provider must be openai or anthropic");
  const baseUrl = input.baseUrl;
  if (typeof baseUrl !== "string" || baseUrl.trim() === "") throw new AgentError("agent.input", "baseUrl is required");
  const apiKey = input.apiKey;
  if (apiKey !== undefined && typeof apiKey !== "string") throw new AgentError("agent.input", "apiKey must be text");
  return { provider, baseUrl, ...(apiKey !== undefined ? { apiKey } : {}) } as const;
}

function asMcpInput(value: unknown) {
  const input = record(value, "MCP server");
  const id = textField(input, "id");
  const name = typeof input.name === "string" ? input.name : id;
  const transport: "stdio" | "http" | undefined =
    input.transport === "http" ? "http" : input.transport === "stdio" ? "stdio" : undefined;
  if (transport === undefined) throw new AgentError("agent.input", "transport must be stdio or http");
  const command = optionalTextField(input, "command");
  const url = optionalTextField(input, "url");
  const enabled = typeof input.enabled === "boolean" ? input.enabled : undefined;
  const args = Array.isArray(input.args) ? input.args.filter((item): item is string => typeof item === "string") : undefined;
  const headers =
    typeof input.headers === "object" && input.headers !== null
      ? Object.fromEntries(
          Object.entries(input.headers as Record<string, unknown>).filter(
            (entry): entry is [string, string] => typeof entry[1] === "string",
          ),
        )
      : undefined;
  return {
    id,
    name,
    transport,
    ...(command !== undefined ? { command } : {}),
    ...(args !== undefined ? { args } : {}),
    ...(url !== undefined ? { url } : {}),
    ...(headers !== undefined ? { headers } : {}),
    ...(enabled !== undefined ? { enabled } : {}),
  };
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
