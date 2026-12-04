"use client";

import { useEffect, useState } from "react";

/** The visitor's current time, read after the page loads (pages are prerendered, so not during render). */
export function useNow(): number | null {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const timer = setTimeout(() => setNow(Date.now()), 0);
    return () => clearTimeout(timer);
  }, []);
  return now;
}
