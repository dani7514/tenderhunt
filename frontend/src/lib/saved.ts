"use client";

import { useMemo, useSyncExternalStore } from "react";

/** Profiles made in this browser, with their edit keys. Kept only in this browser's storage. */
export interface SavedProfile {
  id: string;
  name: string;
  key: string;
}

const STORAGE_KEY = "tenderhunt.profiles";
const CHANGED = "tenderhunt-profiles-changed";

function read(raw: string | null): SavedProfile[] {
  try {
    const list = JSON.parse(raw ?? "[]");
    return Array.isArray(list) ? list.filter((p) => p && typeof p.id === "string" && typeof p.key === "string") : [];
  } catch {
    return [];
  }
}

function write(list: SavedProfile[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
  window.dispatchEvent(new Event(CHANGED));
}

export function saveProfile(profile: SavedProfile) {
  const list = read(localStorage.getItem(STORAGE_KEY)).filter((p) => p.id !== profile.id);
  write([profile, ...list]);
}

export function forgetProfile(id: string) {
  write(read(localStorage.getItem(STORAGE_KEY)).filter((p) => p.id !== id));
}

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGED, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGED, onChange);
  };
}

export function useSavedProfiles(): SavedProfile[] {
  const raw = useSyncExternalStore(subscribe, () => localStorage.getItem(STORAGE_KEY), () => null);
  return useMemo(() => read(raw), [raw]);
}

function subscribeHash(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

/** The part after # in the address: never sent to the server, so it can carry the edit key. */
export function useHashParams(): URLSearchParams {
  const hash = useSyncExternalStore(subscribeHash, () => window.location.hash, () => "");
  return useMemo(() => new URLSearchParams(hash.replace(/^#/, "")), [hash]);
}

export function profileLink(id: string, key?: string): string {
  const params = new URLSearchParams({ id });
  if (key) params.set("key", key);
  return `/profile#${params}`;
}
