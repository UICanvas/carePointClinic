import type { Flag } from "./types";

const dateTime = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });
const date = new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" });

export const formatDateTime = (iso: string): string => `${dateTime.format(new Date(iso))} UTC`;
export const formatDate = (iso: string): string => date.format(new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso));
export const formatTime = (iso: string): string => new Intl.DateTimeFormat("en-GB", { timeStyle: "short", timeZone: "UTC" }).format(new Date(iso));
export const toIsoDate = (d: Date): string => d.toISOString().slice(0, 10);

/** Status is always conveyed with a word and a symbol, never by colour alone. */
export const FLAG_LABEL: Record<Flag, { text: string; symbol: string }> = {
  normal: { text: "Normal", symbol: "✓" },
  low: { text: "Low", symbol: "▼" },
  high: { text: "High", symbol: "▲" },
  "critical-low": { text: "Critical low", symbol: "⚠" },
  "critical-high": { text: "Critical high", symbol: "⚠" },
};
