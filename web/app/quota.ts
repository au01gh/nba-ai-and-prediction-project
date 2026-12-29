import { useSyncExternalStore } from "react";

export const QUESTIONS_PER_USER = 5; // same as questions_per_user in api/limits.yaml

const QUOTA_KEY = "courtside-quota";
const QUOTA_CHANGED = "courtside-quota-changed";
let memory = ""; // used when localStorage is blocked

const today = () => new Date().toDateString();

export function readQuestionsUsed(): number {
  let raw = memory;

  try {
    raw = localStorage.getItem(QUOTA_KEY) ?? memory;
  } catch {}

  try {
    const saved = JSON.parse(raw);

    if (saved.day === today()) return Number(saved.used) || 0;
  } catch {}

  return 0;
}

export function writeQuestionsUsed(questionsUsed: number) {
  memory = JSON.stringify({ day: today(), used: Math.max(0, questionsUsed) });

  try {
    localStorage.setItem(QUOTA_KEY, memory);
  } catch {}

  window.dispatchEvent(new Event(QUOTA_CHANGED));
}

function subscribe(update: () => void) {
  window.addEventListener("storage", update); // other tabs
  window.addEventListener(QUOTA_CHANGED, update);
  const timer = setInterval(update, 20_000); // midnight reset

  return () => {
    window.removeEventListener("storage", update);
    window.removeEventListener(QUOTA_CHANGED, update);
    clearInterval(timer);
  };
}

export const useQuestionsUsed = () => useSyncExternalStore(subscribe, readQuestionsUsed, () => 0);