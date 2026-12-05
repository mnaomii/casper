export const LAYER_ICON = {physical: "🚶", digital: "💻", radio: "📡", response: "🛡", system: "⚙"};
export const SEV_WORD = {info: "INFO", low: "LOW", medium: "MED", high: "HIGH", critical: "CRIT"};
const RANK = {info: 0, low: 1, medium: 2, high: 3, critical: 4};
export const layerOf = (ev) => ev.layer;
export const severityRank = (sev) => RANK[sev] ?? 0;
export const hhmmss = (ts) => new Date(ts * 1000).toTimeString().slice(0, 8);
export const modeClass = (mode) => `mode-${mode === "replay" || mode === "sim" ? mode : "live"}`;
export const sensingClass = (s) => (s === "uncalibrated" || s === "blinded" ? "bad" : s === "calibrating" || s === "replay" ? "warn" : "ok");
export const agentStatus = (a) => (!a.connected ? "disconnected" : a.isolated ? "isolated" : a.locked ? "locked" : "connected");
