import { useSyncExternalStore } from "react";

export const DAILY_LIMIT = 5; // keep equal to per_user_per_day in api/limits.yaml

// The API enforces the limit and sends the real count; this copy only drives the display.
const KEY = "courtside-quota";
const CHANGED = "courtside-quota-changed";
let memory = ""; // used when localStorage is blocked

const today = () => new Date().toDateString();

export function readUsed(): number {
  let raw = memory;
  try {
    raw = localStorage.getItem(KEY) ?? memory;
  } catch {}
  try {
    const saved = JSON.parse(raw);
    if (saved.day === today()) return Number(saved.used) || 0;
  } catch {}
  return 0;
}

export function writeUsed(used: number) {
  memory = JSON.stringify({ day: today(), used: Math.max(0, used) });
  try {
    localStorage.setItem(KEY, memory);
  } catch {}
  window.dispatchEvent(new Event(CHANGED));
}

function subscribe(update: () => void) {
  window.addEventListener("storage", update); // other tabs
  window.addEventListener(CHANGED, update);
  const timer = setInterval(update, 20_000); // midnight reset
  return () => {
    window.removeEventListener("storage", update);
    window.removeEventListener(CHANGED, update);
    clearInterval(timer);
  };
}

export const useUsed = () => useSyncExternalStore(subscribe, readUsed, () => 0);
