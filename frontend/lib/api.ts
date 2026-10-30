// NEXT_PUBLIC_SAME_ORIGIN=1 (public build): call /api on the same address the page came from.
export const API = process.env.NEXT_PUBLIC_SAME_ORIGIN === "1" ? "" : process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

export type Voice = { id: string; label: string; provider: string; natural: boolean };
export type AudioAsset = { id: string; label: string; kind: "music" | "effect"; category?: string; license: string; origin: string; source?: string; source_url?: string };
export type StyleResult = {
  id: string;
  name: string;
  music_id: string;
  effect_id?: string;
  recommended_music_ids?: string[];
  recommended_effect_ids?: string[];
  detected_cues?: string[];
  cue_reasons?: { cue: string; words: string[] }[];
  search_queries?: string[];
  recommended_speed?: number;
  confidence: string;
  explanation: string;
  voice_tone_controlled: boolean;
};
export type JobResult = { job_id: string; status: string; progress?: number; error?: string; duration_seconds?: number; segments?: number };
export type RemoteAudioItem = { id: string; title: string; url: string; mime: string; size_kb: number; license: string; source: string; page_url?: string; duration_seconds?: number | null };
export type ExternalLibraryInfo = { name: string; url: string; license: string; description: string; integrated: boolean };
export type LibrarySearchResponse = { query: string; translated_query: string; results: RemoteAudioItem[]; directories: ExternalLibraryInfo[] };

export async function callApi<T>(path: string, data?: unknown, options?: { signal?: AbortSignal }): Promise<T> {
  const init: RequestInit = data === undefined
    ? { signal: options?.signal }
    : {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
        signal: options?.signal,
      };
  const response = await fetch(`${API}${path}`, init);
  if (!response.ok) {
    const json = await response.json().catch(() => ({}));
    const detail = typeof json.detail === "string" ? json.detail : `فشل الطلب (${response.status})`;
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

