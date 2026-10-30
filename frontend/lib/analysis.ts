"use client";
import { useEffect, useState } from "react";
import { callApi } from "./api";

// What the server will do with the script. The cue rules ("(وقفة قصيرة)" lines and the like) live only in the
// backend (app/nlp.py); the editor asks for this summary instead of re-implementing them.
export type ScriptAnalysis = {
  pauses: number;
  notes: number;
  pause_seconds: number;
  spoken_text: string;
  passages: number;
  estimated_seconds: number;
};

const SECONDS_PER_WORD = 0.5; // same pace as the server's estimate

export function useScriptAnalysis(
  text: string,
  speed: number,
  commaMs: number,
  sentenceMs: number,
  paragraphMs: number
): ScriptAnalysis | null {
  const [analysis, setAnalysis] = useState<ScriptAnalysis | null>(null);
  useEffect(() => {
    if (!text.trim()) {
      setAnalysis(null);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      callApi<ScriptAnalysis>(
        "/api/analyze",
        { text, speed, comma_pause_ms: commaMs, sentence_pause_ms: sentenceMs, paragraph_pause_ms: paragraphMs },
        { signal: controller.signal }
      )
        .then(setAnalysis)
        .catch(() => undefined); // the estimate is a convenience; keep the last one on errors
    }, 350);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [text, speed, commaMs, sentenceMs, paragraphMs]);
  return analysis;
}

export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

// The opening of the spoken text that should last about `seconds`.
export function firstSeconds(spokenText: string, seconds: number, speed: number, commaMs: number, sentenceMs: number): string {
  const out: string[] = [];
  let elapsed = 0;
  for (const word of spokenText.trim().split(/\s+/).filter(Boolean)) {
    out.push(word);
    elapsed += SECONDS_PER_WORD / speed;
    if (/[،,؛;]$/.test(word)) elapsed += commaMs / 1000;
    if (/[.؟!?]$/.test(word)) elapsed += sentenceMs / 1000;
    if (elapsed >= seconds) break;
  }
  return out.join(" ");
}
