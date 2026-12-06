"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { CreatorScript, LanguageCode, ScriptHint, ScriptHintsResult } from "@/lib/types";

const DEBOUNCE_MS = 350;

/**
 * Show API-provided hints at once, then the result of a debounced check of each edit.
 * While a check is pending, or when one fails (for example a scene is briefly empty and the
 * server answers 422), the last successful hints stay on screen instead of disappearing.
 */
export function useScriptHints(script: CreatorScript | null, duration: number, language: LanguageCode,
                               initialHints: ScriptHint[]): ScriptHint[] {
  const body = script ? { ...script, duration, language } : null;
  const requestKey = JSON.stringify(body);
  // Checked hints belong to the draft or split that produced `initialHints`; a new one resets them.
  // Compared by content, so callers may pass a fresh array on every render.
  const initialKey = JSON.stringify(initialHints);
  const [checked, setChecked] = useState<{ from: string; hints: ScriptHint[] } | null>(null);
  const sequence = useRef(0);
  const latestInitial = useRef(initialKey);
  useEffect(() => { latestInitial.current = initialKey; }, [initialKey]);

  useEffect(() => {
    if (requestKey === "null") return;
    const current = ++sequence.current;
    const timer = window.setTimeout(async () => {
      try {
        const result = await api<ScriptHintsResult>("/scripts/check", {
          method: "POST",
          body: requestKey,
        });
        if (sequence.current === current) setChecked({ from: latestInitial.current, hints: result.hints ?? [] });
      } catch {
        // Hints are advisory: a failed check keeps the last hints and never blocks the creator.
      }
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      sequence.current += 1;
    };
  }, [requestKey]);

  return checked && checked.from === initialKey ? checked.hints : initialHints;
}
