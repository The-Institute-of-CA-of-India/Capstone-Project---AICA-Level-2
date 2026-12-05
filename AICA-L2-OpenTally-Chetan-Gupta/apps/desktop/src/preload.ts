/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** Preload: renderer ko sirf invoke/list/ready aur agent bridge milta hai. Node kuch nahi. */
import { contextBridge, ipcRenderer } from "electron";
import { AGENT_CHANNELS, INVOKE_CHANNEL, LIST_CHANNEL, READY_CHANNEL, type ApprovalPrompt, type OpenTallyBridge } from "./ipc.js";

const bridge: OpenTallyBridge = {
  invoke: (action, input) => ipcRenderer.invoke(INVOKE_CHANNEL, { action, input }),
  list: () => ipcRenderer.invoke(LIST_CHANNEL),
  ready: () => ipcRenderer.send(READY_CHANNEL),
  agent: {
    status: () => ipcRenderer.invoke(AGENT_CHANNELS.status),
    discover: (input) => ipcRenderer.invoke(AGENT_CHANNELS.discover, input),
    connect: (model) => ipcRenderer.invoke(AGENT_CHANNELS.connect, { model }),
    disconnect: () => ipcRenderer.invoke(AGENT_CHANNELS.disconnect),
    chat: (prompt, view) => ipcRenderer.invoke(AGENT_CHANNELS.chat, { prompt, view }),
    mcpList: () => ipcRenderer.invoke(AGENT_CHANNELS.mcpList),
    mcpUpsert: (input) => ipcRenderer.invoke(AGENT_CHANNELS.mcpUpsert, input),
    mcpRemove: (id) => ipcRenderer.invoke(AGENT_CHANNELS.mcpRemove, { id }),
    mcpTest: (id) => ipcRenderer.invoke(AGENT_CHANNELS.mcpTest, { id }),
    mcpToggle: (id, enabled) => ipcRenderer.invoke(AGENT_CHANNELS.mcpToggle, { id, enabled }),
    onApproval: (handler) => {
      const listener = (_event: unknown, prompt: ApprovalPrompt): void => handler(prompt);
      ipcRenderer.on(AGENT_CHANNELS.approval, listener);
      return () => {
        ipcRenderer.removeListener(AGENT_CHANNELS.approval, listener);
      };
    },
    respondApproval: (id, approved) => ipcRenderer.invoke(AGENT_CHANNELS.respond, { id, approved }),
    onNavigate: (handler) => {
      const listener = (_event: unknown, screen: unknown): void => {
        if (typeof screen === "string") handler(screen);
      };
      ipcRenderer.on(AGENT_CHANNELS.navigate, listener);
      return () => {
        ipcRenderer.removeListener(AGENT_CHANNELS.navigate, listener);
      };
    },
  },
};

contextBridge.exposeInMainWorld("opentally", bridge);
