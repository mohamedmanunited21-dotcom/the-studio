"use client";
import { useEffect, useRef, useState } from "react";
import {
  AudioLines, BookOpenText, Check, ChevronDown, ChevronUp, Download, FolderUp, Globe, Headphones,
  Library, LoaderCircle, MicVocal, Moon, Music2, PauseCircle, Play, Search, SlidersHorizontal,
  Sparkles, Square, Sun, Trash2, Upload, Volume2, WandSparkles
} from "lucide-react";
import { API, AudioAsset, JobResult, StyleResult, Voice, callApi } from "../lib/api";
import { firstSeconds, formatDuration, useScriptAnalysis } from "../lib/analysis";
import { Book, BatchItem, BookChapter, MergedBook, parseBookFile } from "../lib/books";
import { INITIAL_TEXT, SCRIPT_TEMPLATES } from "../lib/content";
import PauseField from "../components/PauseField";
import SoundLibraryDrawer, { DrawerRequest, DrawerSeed, LibraryMode } from "../components/SoundLibraryDrawer";

type AppMode = "idle" | "working" | "ready" | "error";




export default function Studio() {
  const [darkMode, setDarkMode] = useState(false);
  const [original, setOriginal] = useState(INITIAL_TEXT);
  const [edited, setEdited] = useState(INITIAL_TEXT);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [assets, setAssets] = useState<AudioAsset[]>([]);
  const [voice, setVoice] = useState("edge:ar-SA-HamedNeural");
  const [speed, setSpeed] = useState(1);
  const [sentencePause, setSentencePause] = useState(380);
  const [commaPause, setCommaPause] = useState(180);
  const [paragraphPause, setParagraphPause] = useState(850);
  const [musicId, setMusicId] = useState("none");
  const [effectId, setEffectId] = useState("none");
  const [musicGain, setMusicGain] = useState(0.18);
  const [maxChars, setMaxChars] = useState(6000);
  const [providers, setProviders] = useState<Record<string, boolean>>({});
  const [musicIntro, setMusicIntro] = useState(0);
  const [musicOutro, setMusicOutro] = useState(2.5);
  const [loudness, setLoudness] = useState<"podcast" | "youtube" | "broadcast" | "off">("podcast");
  const [effectGain, setEffectGain] = useState(0.1);
  const [effectOffset, setEffectOffset] = useState(0);
  const [exactPauses, setExactPauses] = useState(false);
  const [isPublicMode, setIsPublicMode] = useState(false);
  const [glossaryText, setGlossaryText] = useState("");
  const [showGlossary, setShowGlossary] = useState(false);
  const [style, setStyle] = useState<StyleResult | null>(null);
  const [notice, setNotice] = useState("");
  const [job, setJob] = useState<JobResult | null>(null);
  const [mode, setMode] = useState<AppMode>("idle");
  const [busyAction, setBusyAction] = useState("");
  const [health, setHealth] = useState("");
  const [previewState, setPreviewState] = useState<"idle" | "loading" | "playing">("idle");
  const [previewError, setPreviewError] = useState("");
  const [wideLayout, setWideLayout] = useState(false);
  const [previewKind, setPreviewKind] = useState<"voice" | "mix">("voice");
  const [previewClip, setPreviewClip] = useState<{ kind: "voice" | "mix"; url: string; key: string } | null>(null);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [book, setBook] = useState<Book | null>(null);
  const [chapterIndex, setChapterIndex] = useState(0);
  const importInputRef = useRef<HTMLInputElement | null>(null);

  // On wide screens the export panel sits under the text editor; on narrow ones it stays at the end.
  useEffect(() => {
    const query = window.matchMedia("(min-width: 1041px)");
    const update = () => setWideLayout(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  const [batch, setBatch] = useState<BatchItem[] | null>(null);
  const [batchRunning, setBatchRunning] = useState(false);
  const [merged, setMerged] = useState<MergedBook | null>(null);
  const batchCancelRef = useRef(false);
  const previewAudio = useRef<HTMLAudioElement | null>(null);
  const previewCancelledRef = useRef<boolean>(false);

  const analysis = useScriptAnalysis(edited, speed, commaPause, sentencePause, paragraphPause);

  // Proposal 4: Slide-Over Sound Library Drawer State
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [drawerRequest, setDrawerRequest] = useState<DrawerRequest | null>(null);
  const [drawerSeed, setDrawerSeed] = useState<DrawerSeed | null>(null);
  const [libraryMode, setLibraryMode] = useState<LibraryMode>("local");

  // Restore draft and settings from localStorage on initial load
  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      const savedText = localStorage.getItem("studio_draft_text");
      if (savedText && savedText.trim()) {
        setOriginal(savedText);
        setEdited(savedText);
      }
      const savedVoice = localStorage.getItem("studio_voice");
      if (savedVoice) setVoice(savedVoice);
      const savedSpeed = localStorage.getItem("studio_speed");
      if (savedSpeed) setSpeed(Number(savedSpeed));
      const savedExact = localStorage.getItem("studio_exact_pauses");
      if (savedExact !== null) setExactPauses(savedExact === "true");
      const savedSent = localStorage.getItem("studio_sentence_pause");
      if (savedSent) setSentencePause(Number(savedSent));
      const savedComma = localStorage.getItem("studio_comma_pause");
      if (savedComma) setCommaPause(Number(savedComma));
      const savedPara = localStorage.getItem("studio_paragraph_pause");
      if (savedPara) setParagraphPause(Number(savedPara));
    } catch {}
  }, []);

  // Save changes to localStorage
  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      localStorage.setItem("studio_draft_text", edited);
      localStorage.setItem("studio_voice", voice);
      localStorage.setItem("studio_speed", String(speed));
      localStorage.setItem("studio_sentence_pause", String(sentencePause));
      localStorage.setItem("studio_comma_pause", String(commaPause));
      localStorage.setItem("studio_paragraph_pause", String(paragraphPause));
      localStorage.setItem("studio_exact_pauses", String(exactPauses));
    } catch {}
  }, [edited, voice, speed, sentencePause, commaPause, paragraphPause, exactPauses]);

  // Keyboard accessibility: Close slide-over drawer on Escape key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isDrawerOpen) {
        setIsDrawerOpen(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isDrawerOpen]);

  useEffect(() => {
    async function init() {
      try {
        const [v, a, h, cfg, initialStyle] = await Promise.all([
          callApi<{ voices: Voice[] }>("/api/voices"),
          callApi<{ assets: AudioAsset[] }>("/api/assets"),
          callApi<{ status: string; espeak_ng: boolean }>("/api/health"),
          callApi<{ public_mode: boolean; exact_pauses_supported: boolean; max_text_chars?: number; providers?: Record<string, boolean> }>("/api/config").catch(() => ({ public_mode: false, exact_pauses_supported: true, max_text_chars: 6000 })),
          callApi<StyleResult>("/api/style", { text: INITIAL_TEXT }).catch(() => null),
        ]);
        setVoices(v.voices);
        setAssets(a.assets);
        setIsPublicMode(cfg.public_mode);
        if (cfg.max_text_chars) setMaxChars(cfg.max_text_chars);
        if ("providers" in cfg && cfg.providers) setProviders(cfg.providers);
        const preferred = v.voices.find(item => item.natural) || v.voices[0];
        if (preferred) {
          const savedVoice = localStorage.getItem("studio_voice");
          if (!savedVoice) setVoice(preferred.id);
        }
        if (initialStyle) {
          setStyle(initialStyle);
          if (initialStyle.search_queries?.[0]) setDrawerSeed({ query: initialStyle.search_queries[0], search: false, nonce: Date.now() });
        }
        setHealth(
          v.voices.some(item => item.natural)
            ? "الأصوات العصبية الطبيعية متاحة"
            : h.espeak_ng
            ? "محرك الصوت المحلي متاح"
            : "تحقق من اتصال الخادم"
        );
      } catch (error) {
        setNotice(`تعذر الاتصال بالخادم: ${error instanceof Error ? error.message : "خطأ"}`);
        setHealth("الخادم غير متصل");
      }
    }
    void init();
  }, []);

  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed" || job.status === "cancelled") return;
    let cancelled = false;
    const poll = async () => {
      try {
        const next = await callApi<JobResult>(`/api/jobs/${job.job_id}`);
        if (cancelled) return;
        setJob(next);
        if (next.status === "completed") {
          setMode("ready");
          setNotice(`تم توليد ${next.segments ?? 0} مقاطع صوتية، المدة ${next.duration_seconds ?? 0} ثانية.`);
        }
        if (next.status === "failed") {
          setMode("error");
          setNotice(next.error || "فشل التوليد");
        }
        if (next.status === "cancelled") {
          setMode("idle");
          setNotice("أُلغي التوليد.");
        }
      } catch (e) {
        if (!cancelled) {
          setMode("error");
          setNotice(e instanceof Error ? e.message : "خطأ");
        }
      }
    };
    const handle = window.setInterval(() => void poll(), 1200);
    void poll();
    return () => {
      cancelled = true;
      window.clearInterval(handle);
    };
  }, [job?.job_id, job?.status]);

  function parseGlossary(): Record<string, string> | undefined {
    const pairs = glossaryText
      .split("\n")
      .map(line => line.split("=").map(part => part.trim()))
      .filter(p => p.length === 2 && p[0] && p[1]);
    return pairs.length ? Object.fromEntries(pairs) : undefined;
  }

  function stopPreview() {
    previewCancelledRef.current = true;
    previewAudio.current?.pause();
    previewAudio.current = null;
    setPreviewState("idle");
  }

  async function runPreview(kind: "voice" | "mix") {
    if (previewState !== "idle") {
      stopPreview();
      return;
    }
    previewCancelledRef.current = false;
    setPreviewKind(kind);
    setPreviewClip(null);
    setPreviewState("loading");
    setPreviewError("");
    try {
      const fallback = "مرحبًا بكم في استوديو الصوت العربي";
      const sample =
        kind === "mix"
          ? firstSeconds(analysis?.spoken_text ?? "", 10, speed, commaPause, sentencePause) || fallback
          : ((analysis?.spoken_text ?? edited).trim().split(/[.؟!\n]/)[0] || "").slice(0, 140) || fallback;
      const started = await callApi<JobResult>("/api/generate", {
        text: sample,
        voice,
        speed,
        exact_pauses: exactPauses,
        comma_pause_ms: commaPause,
        sentence_pause_ms: sentencePause,
        paragraph_pause_ms: paragraphPause,
        music_id: kind === "mix" ? musicId : "none",
        effect_id: kind === "mix" ? effectId : "none",
        music_gain: kind === "mix" ? musicGain : 0,
        effect_gain: kind === "mix" ? effectGain : 0,
        effect_offset_ms: kind === "mix" ? Math.round(effectOffset * 1000) : 0,
        music_intro_ms: kind === "mix" ? Math.round(musicIntro * 1000) : 0,
        music_outro_ms: kind === "mix" ? Math.round(musicOutro * 1000) : 0,
        loudness,
        glossary: parseGlossary(),
      });
      let result = started;
      for (let i = 0; i < 170 && result.status !== "completed" && result.status !== "failed"; i++) {
        if (previewCancelledRef.current) return;
        await new Promise(r => setTimeout(r, 700));
        if (previewCancelledRef.current) return;
        result = await callApi<JobResult>(`/api/jobs/${started.job_id}`);
      }
      if (previewCancelledRef.current) return;
      if (result.status === "failed") throw new Error(result.error || "تعذرت تجربة الصوت");
      if (result.status !== "completed") throw new Error("التجهيز يستغرق وقتًا أطول من المعتاد (الاتصال بخدمة الصوت بطيء). جرّب مرة أخرى بعد قليل.");
      if (previewCancelledRef.current) return;
      // A visible player stays on screen (and tries to start by itself), so the result is never silent.
      setPreviewClip({ kind, url: `${API}/api/jobs/${started.job_id}/preview`, key: started.job_id });
      setPreviewState("idle");
    } catch (e) {
      if (!previewCancelledRef.current) {
        setPreviewState("idle");
        setPreviewError(e instanceof Error ? e.message : "تعذرت تجربة الصوت");
      }
    }
  }

  const onPreviewVoice = () => runPreview("voice");

  // ---- Whole-book generation: one chapter after another, then merged into one file ----
  function patchBatch(index: number, patch: Partial<BatchItem>) {
    setBatch(prev => (prev ? prev.map(item => (item.index === index ? { ...item, ...patch } : item)) : prev));
  }

  async function generateChapterJob(index: number, chapter: BookChapter): Promise<{ jobId: string; seconds: number }> {
    const wait = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));
    let started: JobResult | null = null;
    for (let attempt = 0; attempt < 40 && !started; attempt++) {
      if (batchCancelRef.current) throw new Error("أُوقف التوليد");
      try {
        started = await callApi<JobResult>("/api/generate", {
          text: chapter.text,
          voice,
          speed,
          exact_pauses: exactPauses,
          comma_pause_ms: commaPause,
          sentence_pause_ms: sentencePause,
          paragraph_pause_ms: paragraphPause,
          music_id: musicId,
          effect_id: effectId,
          music_gain: musicGain,
          effect_gain: effectGain,
          effect_offset_ms: Math.round(effectOffset * 1000),
          music_intro_ms: Math.round(musicIntro * 1000),
          music_outro_ms: Math.round(musicOutro * 1000),
          loudness,
          glossary: parseGlossary(),
        });
      } catch (e) {
        const message = e instanceof Error ? e.message : "";
        if (!message.includes("عمليتان")) throw e; // server busy with two jobs: wait and try again
        await wait(10000);
      }
    }
    if (!started) throw new Error("الخادم مشغول، حاول لاحقًا");
    patchBatch(index, { jobId: started.job_id });
    while (true) {
      if (batchCancelRef.current) throw new Error("أُوقف التوليد");
      await wait(2500);
      const job = await callApi<JobResult & { progress?: number }>(`/api/jobs/${started.job_id}`);
      patchBatch(index, { progress: job.progress });
      if (job.status === "completed") return { jobId: started.job_id, seconds: job.duration_seconds ?? 0 };
      if (job.status === "failed") throw new Error(job.error || "فشل التوليد");
    }
  }

  async function mergeChapters(items: BatchItem[]) {
    const ready = items.filter(item => item.status === "done" && item.jobId).sort((a, b) => a.index - b.index);
    if (!ready.length) return;
    try {
      const res = await callApi<{ job_id: string; duration_seconds: number; chapters: { index: number; start_seconds: number }[] }>(
        "/api/merge",
        { job_ids: ready.map(item => item.jobId), gap_ms: 2000 }
      );
      setMerged({
        jobId: res.job_id,
        seconds: res.duration_seconds,
        chapters: res.chapters.map((c, k) => ({ index: ready[k].index, start_seconds: c.start_seconds })),
      });
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "تعذّر دمج الفصول");
    }
  }

  async function onGenerateAll() {
    if (!book || batchRunning) return;
    batchCancelRef.current = false;
    setMerged(null);
    setBatchRunning(true);
    const items: BatchItem[] = book.chapters.map((c, i) => ({ index: i, title: c.title, status: "waiting" }));
    setBatch(items);
    for (let i = 0; i < book.chapters.length; i++) {
      if (batchCancelRef.current) break;
      items[i] = { ...items[i], status: "working", progress: 0 };
      patchBatch(i, { status: "working", progress: 0 });
      try {
        const result = await generateChapterJob(i, book.chapters[i]);
        items[i] = { ...items[i], status: "done", jobId: result.jobId, seconds: result.seconds, progress: 1 };
        patchBatch(i, { status: "done", jobId: result.jobId, seconds: result.seconds, progress: 1 });
      } catch (e) {
        const message = e instanceof Error ? e.message : "فشل التوليد";
        items[i] = { ...items[i], status: "failed", error: message };
        patchBatch(i, { status: "failed", error: message });
        if (batchCancelRef.current) break;
      }
    }
    setBatchRunning(false);
    if (!batchCancelRef.current) await mergeChapters(items);
  }

  async function retryChapter(i: number) {
    if (!book || !batch || batchRunning) return;
    batchCancelRef.current = false;
    setBatchRunning(true);
    const updated = batch.map(item => ({ ...item }));
    patchBatch(i, { status: "working", progress: 0, error: undefined });
    try {
      const result = await generateChapterJob(i, book.chapters[i]);
      updated[i] = { ...updated[i], status: "done", jobId: result.jobId, seconds: result.seconds, progress: 1, error: undefined };
      patchBatch(i, { status: "done", jobId: result.jobId, seconds: result.seconds, progress: 1, error: undefined });
    } catch (e) {
      const message = e instanceof Error ? e.message : "فشل التوليد";
      updated[i] = { ...updated[i], status: "failed", error: message };
      patchBatch(i, { status: "failed", error: message });
    }
    setBatchRunning(false);
    await mergeChapters(updated);
  }

  function loadChapter(index: number, from: Book | null = book) {
    const chapter = from?.chapters[index];
    if (!chapter) return;
    setChapterIndex(index);
    setOriginal(chapter.text);
    setEdited(chapter.text);
    setMode("idle");
    setJob(null);
    setPreviewError("");
    if (chapter.text.length > maxChars) {
      setNotice(`هذا الفصل ${chapter.text.length} حرفًا والحد ${maxChars} حرف للتسجيل الواحد. قسّمه إلى جزأين.`);
    } else {
      setNotice(`تم تحميل: ${chapter.title} (${chapter.text.length} حرفًا).`);
    }
  }

  async function onImportFile(file: File | undefined) {
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      setNotice("الملف أكبر من 5 ميغابايت. اختر ملف نص أو HTML أصغر.");
      return;
    }
    try {
      const parsed = parseBookFile(file.name, await file.text());
      if (!parsed.chapters.length) {
        setNotice("لم أجد نصًا داخل هذا الملف.");
        return;
      }
      setBook(parsed);
      loadChapter(0, parsed);
    } catch {
      setNotice("تعذّرت قراءة الملف. استخدم ملف HTML أو TXT بترميز UTF-8.");
    }
  }

  async function onDiacritize() {
    setBusyAction("diacritize");
    try {
      const result = await callApi<{ text: string; mode: string; warning: string }>("/api/diacritize", {
        text: original,
        glossary: parseGlossary(),
      });
      setEdited(result.text);
      setNotice(result.warning);
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "تعذر التشكيل");
    } finally {
      setBusyAction("");
    }
  }

  async function onAnalyze(textOverride?: string) {
    const targetText = (textOverride ?? edited).trim();
    if (!targetText) return;
    setBusyAction("analyze");
    try {
      const result = await callApi<StyleResult>("/api/style", { text: targetText });
      setStyle(result);
      if (result.recommended_speed) setSpeed(result.recommended_speed);
      if (result.search_queries?.length) {
        const topQuery = result.search_queries[0];
        setDrawerSeed({ query: topQuery, search: true, nonce: Date.now() });
      }
      setNotice(result.explanation);
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "فشل التحليل");
    } finally {
      setBusyAction("");
    }
  }

  async function onGenerate() {
    setBusyAction("generate");
    setMode("working");
    setNotice("");
    setJob(null);
    try {
      const result = await callApi<JobResult>("/api/generate", {
        text: edited,
        voice,
        speed,
        exact_pauses: exactPauses,
        comma_pause_ms: commaPause,
        sentence_pause_ms: sentencePause,
        paragraph_pause_ms: paragraphPause,
        music_id: musicId,
        effect_id: effectId,
        music_gain: musicGain,
        effect_gain: effectGain,
        effect_offset_ms: Math.round(effectOffset * 1000),
        music_intro_ms: Math.round(musicIntro * 1000),
        music_outro_ms: Math.round(musicOutro * 1000),
        loudness,
        glossary: parseGlossary(),
      });
      setJob(result);
      setNotice("بدأ الخادم توليد التسجيل الحقيقي ومزج الموسيقى والمؤثرات...");
    } catch (e) {
      setMode("error");
      setNotice(e instanceof Error ? e.message : "تعذر التوليد");
    } finally {
      setBusyAction("");
    }
  }

  async function onCancelGenerate() {
    if (!job?.job_id) return;
    try {
      await callApi(`/api/jobs/${job.job_id}/cancel`, {});
      setJob({ ...job, status: "cancelled" });
      setMode("idle");
      setNotice("أُلغي التوليد.");
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "تعذر الإلغاء");
    }
  }

  function openSoundDrawer(modeToOpen: LibraryMode = "local", searchSeed?: string) {
    setDrawerRequest({ mode: modeToOpen, query: searchSeed, nonce: Date.now() });
    setIsDrawerOpen(true);
  }

  const done = mode === "ready" && job?.job_id;
  const disabled = mode === "working" || busyAction !== "";
  const music = assets.filter(a => a.kind === "music");
  const effects = assets.filter(a => a.kind === "effect");


  const activeMusicAsset = music.find(m => m.id === musicId);
  const activeEffectAsset = effects.find(f => f.id === effectId);
  const renderPreviewClip = (kind: "voice" | "mix") =>
    previewClip && previewClip.kind === kind ? (
      <div className="preview-result" role="status">
        <span>
          <Check size={14} /> {kind === "mix" ? "معاينة أول 10 ثوانٍ جاهزة" : "معاينة الصوت جاهزة"}. اضغط تشغيل إن لم تبدأ وحدها.
        </span>
        <audio key={previewClip.key} controls autoPlay src={previewClip.url} />
      </div>
    ) : null;
  const cueInfo = { pauses: analysis?.pauses ?? 0, notes: analysis?.notes ?? 0, pauseSeconds: analysis?.pause_seconds ?? 0 };
  const estSeconds = analysis?.estimated_seconds ?? 0;

  const recommendedMusicObjects = (style?.recommended_music_ids || [])
    .map(id => music.find(m => m.id === id))
    .filter((m): m is AudioAsset => Boolean(m));

  const recommendedEffectObjects = (style?.recommended_effect_ids || [])
    .map(id => effects.find(f => f.id === id))
    .filter((f): f is AudioAsset => Boolean(f));

  const productionPanel = (
    <section className="panel production-panel">
          <div className="panel-header" style={{ marginBottom: "12px" }}>
            <div className="panel-title-group">
              <div className="panel-icon">
                <Headphones size={18} />
              </div>
              <div>
                <h3>الإنتاج والتصدير النهائي</h3>
                <div className="panel-subtitle">
                  {activeMusicAsset || activeEffectAsset
                    ? `سيتم مزج المعلّق مع: ${[activeMusicAsset?.label, activeEffectAsset?.label].filter(Boolean).join(" + ")}`
                    : "توليد صوت المعلّق الصافي بجودة استوديو (WAV & MP3)"}
                </div>
              </div>
            </div>
          </div>
    
          <div className="estimate-row">
            <span className="estimate-chip" title="تقدير تقريبي حسب عدد الكلمات والسرعة والوقفات">
              ⏱️ المدة التقديرية ≈ {formatDuration(estSeconds)}
            </span>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              disabled={!voices.length || !edited.trim() || (previewState === "idle" && busyAction !== "")}
              onClick={() => void runPreview("mix")}
            >
              {previewState === "loading" && previewKind === "mix" ? (
                <LoaderCircle size={15} className="spin" />
              ) : previewState === "playing" && previewKind === "mix" ? (
                <PauseCircle size={15} />
              ) : (
                <Headphones size={15} />
              )}
              {previewState === "loading" && previewKind === "mix"
                ? "جاري التحضير..."
                : previewState === "playing" && previewKind === "mix"
                ? "إيقاف المعاينة"
                : "استمع إلى أول 10 ثوانٍ"}
            </button>
          </div>
          {previewError && previewKind === "mix" && (
            <small className="preview-error" role="alert">
              {previewError}
            </small>
          )}
          {renderPreviewClip("mix")}
    
          <button
            className="btn btn-primary render-button"
            type="button"
            onClick={() => void onGenerate()}
            disabled={disabled || !edited.trim() || !voices.length}
          >
            {mode === "working" || busyAction === "generate" ? (
              <LoaderCircle size={19} className="spin" />
            ) : (
              <Play size={19} />
            )}
            {mode === "working" ? "جاري إنشاء التسجيل ومزج المسارات..." : "إنشاء الصوت النهائي"}
          </button>
          {mode === "working" && job?.job_id && (
            <button className="btn btn-outline" type="button" onClick={() => void onCancelGenerate()}>
              <Square size={16} /> إيقاف التوليد
            </button>
          )}
    
          {notice && (
            <div role="status" className={`notice ${mode === "error" ? "notice-error" : ""}`}>
              {notice}
            </div>
          )}
    
          {done && (
            <div className="result">
              <div className="success-label">
                <Check size={16} /> التسجيل النهائي جاهز — المدة {job?.duration_seconds} ثانية
              </div>
              <audio
                controls
                className="output-player"
                src={`${API}/api/jobs/${job.job_id}/preview`}
              />
              <div className="download-actions">
                <a className="btn btn-primary" href={`${API}/api/download/${job.job_id}/mp3`}>
                  <Download size={15} /> تحميل MP3
                </a>
                <a className="btn btn-outline" href={`${API}/api/download/${job.job_id}/wav`}>
                  <Download size={15} /> تحميل WAV
                </a>
                <a className="btn btn-outline" href={`${API}/api/download/${job.job_id}/credits`}>
                  <Download size={15} /> ملف الحقوق
                </a>
              </div>
            </div>
          )}
        </section>
  );

  return (
    <div className="app-shell" data-theme={darkMode ? "dark" : "light"}>
      {/* Compact Side Navigation Rail */}
      <aside className="rail">
        <div className="brand-mark" title="استوديو الصوت العربي">
          <AudioLines size={22} />
        </div>
        <button
          type="button"
          className={`rail-icon ${!isDrawerOpen ? "rail-selected" : ""}`}
          title="مساحة العمل الرئيسية"
          onClick={() => setIsDrawerOpen(false)}
        >
          <MicVocal size={20} />
        </button>
        <button
          type="button"
          className={`rail-icon ${isDrawerOpen && libraryMode === "local" ? "rail-selected" : ""}`}
          title="مكتبة المؤثرات والموسيقى المدمجة"
          onClick={() => openSoundDrawer("local")}
        >
          <Music2 size={20} />
          <span className="rail-badge">{assets.length}</span>
        </button>
        <button
          type="button"
          className={`rail-icon ${isDrawerOpen && libraryMode === "online" ? "rail-selected" : ""}`}
          title="البحث في المنصات الصوتية العالمية"
          onClick={() => openSoundDrawer("online")}
        >
          <Globe size={20} />
        </button>
        <button
          type="button"
          className={`rail-icon ${isDrawerOpen && libraryMode === "upload" ? "rail-selected" : ""}`}
          title="رفع ملف صوتي أو استيراد رابط"
          onClick={() => openSoundDrawer("upload")}
        >
          <FolderUp size={20} />
        </button>
        <div className="rail-spacer" />
        <button
          type="button"
          className="rail-icon"
          title={darkMode ? "التبديل للوضع النهاري النظيف" : "التبديل للوضع الداكن"}
          onClick={() => setDarkMode(!darkMode)}
        >
          {darkMode ? <Sun size={19} /> : <Moon size={19} />}
        </button>
      </aside>

      {/* Main Studio Content */}
      <div className="app-main">
        {/* Clean Streamlined Topbar */}
        <header className="topbar">
          <div className="topbar-brand">
            <div className="topbar-title">
              <h1>
                استوديو الصوت العربي <span>الذكي</span>
              </h1>
              <div className="topbar-subtitle hide-sm">
                تحرير وتشكيل النصوص • أصوات Google HD & Edge • تحليل المشاهد الصوتية ومزج المؤثرات
              </div>
            </div>
          </div>

          <div className="topbar-actions">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => openSoundDrawer("local")}
            >
              <Library size={15} />
              <span>المكتبة</span>
              <span className="hide-sm">&nbsp;({assets.length} مدمج + منصات عالمية)</span>
            </button>

            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => setDarkMode(!darkMode)}
              title="تبديل نمط الألوان"
            >
              {darkMode ? <Sun size={15} /> : <Moon size={15} />}
              <span className="hide-sm">{darkMode ? "نهاري" : "داكن"}</span>
            </button>

            <div className="server-tag">
              <span className="server-dot" />
              <span className="server-text">{health || "جاري فحص الخادم"}</span>
            </div>
          </div>
        </header>

        {/* Balanced 2-Column Split Workspace */}
        <main className="workspace">
          <div className="columns">
            {/* RIGHT COLUMN: Arabic Script & Diacritization Studio */}
            <div className="editor-column">
              <section className="panel">
                <div className="panel-header">
                  <div className="panel-title-group">
                    <div className="panel-icon">
                      <BookOpenText size={18} />
                    </div>
                    <div>
                      <h3>محرر النص والتشكيل الذكي</h3>
                      <div className="panel-subtitle">اكتب النص العربي، شكّله تلقائياً، وحلّل مشاهده لاختيار المؤثرات المناسبة</div>
                    </div>
                  </div>
                  <span className="mini-stat">{edited.length} حرف</span>
                </div>

                <div className="import-bar">
                  <input
                    ref={importInputRef}
                    type="file"
                    accept=".html,.htm,.txt,.md,text/html,text/plain"
                    hidden
                    onChange={e => {
                      void onImportFile(e.target.files?.[0]);
                      e.target.value = "";
                    }}
                  />
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => importInputRef.current?.click()}>
                    <Upload size={14} /> استيراد نص أو كتاب
                  </button>
                  {book && (
                    <>
                      <span className="import-title" title={book.title}>📚 {book.title}</span>
                      <button type="button" className="btn btn-outline btn-sm" disabled={chapterIndex <= 0} onClick={() => loadChapter(chapterIndex - 1)}>
                        السابق
                      </button>
                      <select aria-label="الفصل" value={chapterIndex} onChange={e => loadChapter(Number(e.target.value))}>
                        {book.chapters.map((c, i) => (
                          <option key={i} value={i}>
                            {`${i + 1}. ${c.title}${c.minutes ? ` (≈ ${c.minutes} د)` : ""}`}
                          </option>
                        ))}
                      </select>
                      <button type="button" className="btn btn-outline btn-sm" disabled={chapterIndex >= book.chapters.length - 1} onClick={() => loadChapter(chapterIndex + 1)}>
                        التالي
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={batchRunning || !voices.length}
                        onClick={() => void onGenerateAll()}
                      >
                        {batchRunning ? <LoaderCircle size={14} className="spin" /> : <Headphones size={14} />}
                        {batchRunning ? "جاري توليد الكتاب..." : `ولّد كل الفصول (${book.chapters.length})`}
                      </button>
                    </>
                  )}
                </div>
                {batch && (
                  <div className="batch-panel">
                    <div className="batch-head">
                      <strong>
                        توليد الكتاب: {batch.filter(item => item.status === "done").length} / {batch.length} فصلًا
                      </strong>
                      {batchRunning && (
                        <button type="button" className="btn btn-outline btn-sm" onClick={() => { batchCancelRef.current = true; }}>
                          إيقاف
                        </button>
                      )}
                    </div>
                    <ul className="batch-list">
                      {batch.map(item => (
                        <li key={item.index} className={`batch-row ${item.status}`}>
                          <span className="batch-name">
                            {item.index + 1}. {item.title}
                          </span>
                          <span className="batch-state">
                            {item.status === "waiting" && "في الانتظار"}
                            {item.status === "working" && `جارٍ… ${Math.round((item.progress ?? 0) * 100)}%`}
                            {item.status === "done" && `✓ ${formatDuration(item.seconds ?? 0)}`}
                            {item.status === "failed" && <span title={item.error}>✗ {item.error ? item.error.slice(0, 40) : "فشل"}</span>}
                          </span>
                          {item.status === "done" && item.jobId && (
                            <a className="btn btn-outline btn-sm" href={`${API}/api/download/${item.jobId}/mp3`}>
                              MP3
                            </a>
                          )}
                          {item.status === "failed" && !batchRunning && (
                            <button type="button" className="btn btn-outline btn-sm" onClick={() => void retryChapter(item.index)}>
                              إعادة
                            </button>
                          )}
                        </li>
                      ))}
                    </ul>
                    {merged && (
                      <div className="batch-merged">
                        <div className="success-label">
                          <Check size={16} /> الكتاب كاملًا جاهز، مدته {formatDuration(merged.seconds)}
                        </div>
                        <audio controls className="output-player" src={`${API}/api/jobs/${merged.jobId}/preview`} />
                        <div className="download-actions">
                          <a className="btn btn-primary" href={`${API}/api/download/${merged.jobId}/mp3`}>
                            <Download size={15} /> الكتاب MP3
                          </a>
                          <a className="btn btn-outline" href={`${API}/api/download/${merged.jobId}/wav`}>
                            <Download size={15} /> الكتاب WAV
                          </a>
                        </div>
                        <details className="batch-chapters">
                          <summary>أوقات بداية الفصول</summary>
                          <ol>
                            {merged.chapters.map(c => (
                              <li key={c.index}>
                                {formatDuration(c.start_seconds)} — {book?.chapters[c.index]?.title}
                              </li>
                            ))}
                          </ol>
                        </details>
                      </div>
                    )}
                  </div>
                )}
                {(cueInfo.pauses > 0 || cueInfo.notes > 0) && (
                  <div className="help" style={{ marginTop: "8px" }}>
                    <Check size={15} />
                    <span>
                      توجيهات الأداء بين الأقواس لا تُقرأ. الوقفات: {cueInfo.pauses} (تتحول إلى صمت نحو {Math.round(cueInfo.pauseSeconds)} ثانية)
                      {cueInfo.notes > 0 ? `، وتوجيهات النبرة: ${cueInfo.notes} (تُتجاهل)` : ""}.
                    </span>
                  </div>
                )}

                {/* Quick Sample Templates (Automatically analyzes template scene on click!) */}
                <div className="template-bar">
                  <span>قوالب جاهزة:</span>
                  {SCRIPT_TEMPLATES.map(tpl => (
                    <button
                      key={tpl.label}
                      type="button"
                      className="template-pill"
                      onClick={() => {
                        setOriginal(tpl.text);
                        setEdited(tpl.text);
                        setMode("idle");
                        setJob(null);
                        void onAnalyze(tpl.text);
                      }}
                    >
                      {tpl.label}
                    </button>
                  ))}
                </div>

                <div className="editor-grid">
                  {/* Original Script Box */}
                  <div className="editor-box">
                    <div className="editor-box-header">
                      <label htmlFor="original" className="field-label">
                        1. النص الأصلي (مسودة الكتابة)
                      </label>
                      <span className="badge-soft">{original.trim().split(/\s+/).filter(Boolean).length} كلمة</span>
                    </div>
                    <textarea
                      id="original"
                      className="text-editor"
                      value={original}
                      maxLength={maxChars}
                      onChange={e => {
                        const value = e.target.value;
                        setEdited(prev => (prev === original ? value : prev));
                        setOriginal(value);
                        setMode("idle");
                        setJob(null);
                      }}
                      placeholder="اكتب أو الصق النص العربي هنا..."
                    />
                  </div>

                  {/* Quick Diacritize & Scene Analysis Actions */}
                  <div className="action-row">
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={disabled || !original.trim()}
                      onClick={() => void onDiacritize()}
                    >
                      <WandSparkles size={15} />
                      {busyAction === "diacritize" ? "جاري التشكيل..." : "اقتراح التشكيل التلقائي"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={disabled || !edited.trim()}
                      onClick={() => void onAnalyze()}
                    >
                      <Sparkles size={15} />
                      {busyAction === "analyze"
                        ? "جاري تحليل مشاهد النص..."
                        : "تحليل النص وترشيح الخلفية والمؤثرات المناسبة"}
                    </button>
                  </div>

                  {/* Final Vocalized Script Box */}
                  <div className="editor-box">
                    <div className="editor-box-header">
                      <label htmlFor="edited" className="field-label">
                        2. النص النهائي الذي سيُقرأ (مشْكُول وقابل للتعديل اليدوي)
                      </label>
                      <span className="badge-soft">يُقرأ مباشرةً</span>
                    </div>
                    <textarea
                      id="edited"
                      className="text-editor vocalized"
                      value={edited}
                      maxLength={maxChars}
                      onChange={e => {
                        setEdited(e.target.value);
                        setMode("idle");
                        setJob(null);
                      }}
                      placeholder="راجع التشكيل النهائي هنا قبل التوليد..."
                    />
                  </div>
                </div>

                {/* Collapsible Custom Pronunciation Glossary */}
                <div style={{ marginTop: "12px" }}>
                  <button
                    type="button"
                    className="glossary-toggle"
                    onClick={() => setShowGlossary(!showGlossary)}
                  >
                    <span>📖 قاموس النطق المخصص (لتثبيت نطق أسماء الأعلام والمصطلحات)</span>
                    {showGlossary ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                  </button>
                  {showGlossary && (
                    <div className="glossary-box">
                      <label htmlFor="glossary" className="field-label" style={{ display: "block", marginBottom: "6px" }}>
                        اكتب كل كلمة في سطر بالصيغة: الكلمة = النطق المشكول
                      </label>
                      <textarea
                        id="glossary"
                        className="text-editor"
                        style={{ minHeight: "74px", background: "var(--panel)", borderRadius: "8px", padding: "8px 10px" }}
                        rows={3}
                        value={glossaryText}
                        onChange={e => setGlossaryText(e.target.value)}
                        placeholder="سمسم=سِمْسِم"
                      />
                    </div>
                  )}
                </div>

                <div className="help">
                  <Check size={15} />
                  <span>
                    علامات التشكيل المكتوبة يدوياً تبقى محفوظة، والأرقام تُحوَّل تلقائياً إلى كلمات عربية صحيحة عند التشكيل والتوليد.
                  </span>
                </div>
              </section>
              {wideLayout && productionPanel}
            </div>

            {/* LEFT COLUMN: Voice, Prosody, Multi-Track Audio Mixer & Export */}
            <div className="controls-column">
              {/* Panel 1: Voice & Prosody */}
              <section className="panel">
                <div className="panel-header">
                  <div className="panel-title-group">
                    <div className="panel-icon">
                      <SlidersHorizontal size={18} />
                    </div>
                    <div>
                      <h3>المعلّق الصوتي وضبط الإلقاء</h3>
                      <div className="panel-subtitle">اختر المعلّق وجرّب صوته واضبط السرعة والوقفات</div>
                    </div>
                  </div>
                  <div className="action-row" style={{ gap: "4px" }}>
                    <button
                      type="button"
                      className="template-pill"
                      onClick={() => { setSpeed(1.0); setCommaPause(180); setSentencePause(380); setParagraphPause(850); }}
                    >
                      طبيعي
                    </button>
                    <button
                      type="button"
                      className="template-pill"
                      onClick={() => { setSpeed(0.95); setCommaPause(250); setSentencePause(550); setParagraphPause(1100); }}
                    >
                      وثائقي متأنٍّ
                    </button>
                    <button
                      type="button"
                      className="template-pill"
                      onClick={() => { setSpeed(1.1); setCommaPause(120); setSentencePause(260); setParagraphPause(600); }}
                    >
                      إعلاني نشط
                    </button>
                  </div>
                </div>

                <div className="field">
                  <label htmlFor="voice">صوت المعلّق ({voices.length} صوت متاح)</label>
                  <div className="voice-selector-row">
                    <select
                      id="voice"
                      value={voice}
                      onChange={e => {
                        stopPreview();
                        setVoice(e.target.value);
                      }}
                    >
                      {voices.length ? (
                        voices.map(v => (
                          <option key={v.id} value={v.id}>
                            {v.label}
                          </option>
                        ))
                      ) : (
                        <option value="">لا تتوفر أصوات</option>
                      )}
                    </select>
                    <button
                      type="button"
                      className="btn btn-secondary voice-preview"
                      style={{ whiteSpace: "nowrap", width: "auto" }}
                      disabled={!voices.length || (previewState === "idle" && busyAction !== "")}
                      onClick={() => void onPreviewVoice()}
                    >
                      {previewState === "loading" && previewKind === "voice" ? (
                        <LoaderCircle size={15} className="spin" />
                      ) : previewState === "playing" && previewKind === "voice" ? (
                        <PauseCircle size={15} />
                      ) : (
                        <Volume2 size={15} />
                      )}
                      {previewState === "loading"
                        ? "جاري التحضير..."
                        : previewState === "playing"
                        ? "إيقاف المعاينة"
                        : "تجربة صوت المعلّق"}
                    </button>
                  </div>
                  {previewError && previewKind === "voice" && <small className="preview-error">{previewError}</small>}
                  {renderPreviewClip("voice")}
                </div>

                <div className="field" style={{ marginTop: "4px" }}>
                  <label htmlFor="speed">
                    سرعة الإلقاء <strong>{speed.toFixed(2)}×</strong>
                  </label>
                  <input
                    id="speed"
                    type="range"
                    min="0.7"
                    max="1.4"
                    step="0.05"
                    value={speed}
                    onChange={e => setSpeed(Number(e.target.value))}
                  />
                </div>

                <button
                  type="button"
                  className="glossary-toggle"
                  aria-expanded={showAdvanced}
                  aria-controls="advanced-pauses"
                  onClick={() => setShowAdvanced(!showAdvanced)}
                >
                  <span>
                    ⚙️ إعدادات متقدمة: الوقفات ({commaPause} / {sentencePause} / {paragraphPause} ms)
                  </span>
                  {showAdvanced ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                </button>
                {showAdvanced && (
                  <div id="advanced-pauses" className="glossary-box">
                    <PauseField id="commaPause" label="وقفات الفواصل" value={commaPause} min={0} max={1200} step={5} onChange={setCommaPause} />
                    <PauseField id="sentencePause" label="وقفات الجمل" value={sentencePause} min={0} max={2000} step={10} onChange={setSentencePause} />
                    <PauseField id="paragraphPause" label="وقفات الفقرات" value={paragraphPause} min={0} max={4000} step={25} onChange={setParagraphPause} />
                <div style={{ marginTop: "6px", display: "flex", alignItems: "center", justifyContent: "space-between", background: "var(--panel2)", padding: "10px 14px", borderRadius: "10px", border: "1px solid var(--border)" }}>
                  <div>
                    <strong style={{ fontSize: "13px", display: "block" }}>وضع الوقفات الدقيقة (Exact Pauses)</strong>
                    <span style={{ fontSize: "11px", color: "var(--muted)" }}>
                      {exactPauses ? "صمت زمني حقيقي بالمللي ثانية بين المقاطع" : "دمج الجمل ذكيًا للحفاظ على الأداء الإلقائي الطبيعي"}
                    </span>
                  </div>
                  <button
                    type="button"
                    className={`btn btn-sm ${exactPauses ? "btn-primary" : "btn-secondary"}`}
                    onClick={() => setExactPauses(!exactPauses)}
                    style={{ minWidth: "110px", fontSize: "12px" }}
                  >
                    {exactPauses ? "مفعّل (دقيق)" : "طبيعي (مستحسن)"}
                  </button>
                </div>
                  </div>
                )}
              </section>

              {/* Panel 2: Smart Script-Matched Sound Engineering + Multi-Track Mixer */}
              <section className="panel">
                <div className="panel-header">
                  <div className="panel-title-group">
                    <div className="panel-icon">
                      <Music2 size={18} />
                    </div>
                    <div>
                      <h3>هندسة الخلفية والمؤثرات الصوتية</h3>
                      <div className="panel-subtitle">تحليل سياق النص أولاً ثم اختيار الموسيقى والمؤثرات الملائمة</div>
                    </div>
                  </div>
                  <div className="action-row" style={{ gap: "6px" }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={disabled || !edited.trim()}
                      onClick={() => void onAnalyze()}
                    >
                      <Sparkles size={14} />
                      {busyAction === "analyze" ? "جاري التحليل..." : "تحليل النص وترشيح المؤثرات"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => openSoundDrawer("local")}
                    >
                      <Library size={14} />
                      المكتبة ({assets.length}+)
                    </button>
                  </div>
                </div>

                {/* Smart Script Analysis & Tailored Audio Recommendations Box */}
                {style && (
                  <div className="style-result" style={{ flexDirection: "column", alignItems: "stretch", gap: "10px", marginBottom: "14px", marginTop: 0 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                        <Sparkles size={16} />
                        <b>تحليل المشهد الصوتي للنص: «{style.name}»</b>
                      </div>
                      {style.detected_cues && style.detected_cues.length > 0 && (
                        <div style={{ display: "flex", gap: "4px", flexWrap: "wrap" }}>
                          {style.detected_cues.map(cue => (
                            <span key={cue} className="sound-badge cc0">
                              {cue}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    {style.cue_reasons && style.cue_reasons.length > 0 && (
                      <ul className="cue-reasons">
                        {style.cue_reasons.map(reason => (
                          <li key={reason.cue}>
                            <b>{reason.cue}</b> لأن النص يذكر: {reason.words.map(w => w.replace(/[،.؛:!؟"«»]/g, "")).join("، ")}
                          </li>
                        ))}
                      </ul>
                    )}

                    {/* Recommended Music for this Script */}
                    {recommendedMusicObjects.length > 0 && (
                      <div>
                        <small style={{ fontWeight: 600, color: "var(--text-secondary)", marginBottom: "5px", display: "block" }}>
                          🎵 خلفيات موسيقية مرشّحة لهذا النص (اضغط للتفعيل):
                        </small>
                        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                          {recommendedMusicObjects.map(m => (
                            <button
                              key={m.id}
                              type="button"
                              className={`cat-pill ${musicId === m.id ? "active" : ""}`}
                              onClick={() => setMusicId(m.id)}
                            >
                              {musicId === m.id ? "✓ " : "+ "}
                              {m.label}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Recommended Sound Effects for this Script */}
                    {recommendedEffectObjects.length > 0 && (
                      <div>
                        <small style={{ fontWeight: 600, color: "var(--text-secondary)", marginBottom: "5px", display: "block" }}>
                          🔊 مؤثرات وأجواء صوتية متوافقة مع كلمات النص (اضغط للتفعيل):
                        </small>
                        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                          {recommendedEffectObjects.map(fx => (
                            <button
                              key={fx.id}
                              type="button"
                              className={`cat-pill ${effectId === fx.id ? "active" : ""}`}
                              onClick={() => setEffectId(fx.id)}
                            >
                              {effectId === fx.id ? "✓ " : "+ "}
                              {fx.label}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Tailored Online Library Search Triggers for this Script */}
                    {style.search_queries && style.search_queries.length > 0 && (
                      <div>
                        <small style={{ fontWeight: 600, color: "var(--text-secondary)", marginBottom: "5px", display: "block" }}>
                          🌐 جلب مؤثرات إضافية من المنصات العالمية حسب مشاهد النص:
                        </small>
                        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                          {style.search_queries.map(sq => (
                            <button
                              key={sq}
                              type="button"
                              className="tag-pill"
                              onClick={() => openSoundDrawer("local", sq)}
                            >
                              🔍 ابحث عن «{sq}»
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Slot 1: Background Music */}
                <div className={`mixer-slot ${musicId !== "none" ? "active-slot" : ""}`}>
                  <div className="mixer-slot-header">
                    <div className="mixer-slot-title">
                      <Music2 size={15} />
                      <span>مسار الخلفية الموسيقية ({music.length} متاح)</span>
                    </div>
                    <div className="action-row" style={{ gap: "6px" }}>
                      {musicId !== "none" && (
                        <button
                          type="button"
                          className="btn btn-outline btn-sm"
                          onClick={() => setMusicId("none")}
                          title="إلغاء الموسيقى"
                        >
                          <Trash2 size={13} />
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => openSoundDrawer("local", style?.search_queries?.[0] || "موسيقى هادئة")}
                      >
                        <Search size={13} />
                        تصفّح واختيار موسيقى
                      </button>
                    </div>
                  </div>

                  <div className="mixer-slot-controls">
                    <select id="music" value={musicId} onChange={e => setMusicId(e.target.value)}>
                      <option value="none">بدون موسيقى خلفية</option>
                      {music.map(a => (
                        <option key={a.id} value={a.id}>
                          {a.label} — ({a.category || "موسيقى"})
                        </option>
                      ))}
                    </select>
                  </div>

                  {musicId !== "none" && (
                    <>
                      <div className="field" style={{ marginTop: "10px" }}>
                        <label htmlFor="musicGain">
                          مستوى صوت الموسيقى <strong>{Math.round(musicGain * 100)}%</strong>
                        </label>
                        <input
                          id="musicGain"
                          type="range"
                          min="0"
                          max="0.6"
                          step="0.02"
                          value={musicGain}
                          onChange={e => setMusicGain(Number(e.target.value))}
                        />
                      </div>
                      <div className="field" style={{ marginTop: "10px" }}>
                        <label htmlFor="musicIntro">
                          مقدمة موسيقية قبل الكلام <strong>{musicIntro.toFixed(1)} ث</strong>
                        </label>
                        <input
                          id="musicIntro"
                          type="range"
                          min="0"
                          max="8"
                          step="0.5"
                          value={musicIntro}
                          onChange={e => setMusicIntro(Number(e.target.value))}
                        />
                      </div>
                      <div className="field" style={{ marginTop: "10px" }}>
                        <label htmlFor="musicOutro">
                          ذيل الموسيقى بعد آخر كلمة (يتلاشى تدريجيًا) <strong>{musicOutro.toFixed(1)} ث</strong>
                        </label>
                        <input
                          id="musicOutro"
                          type="range"
                          min="0"
                          max="8"
                          step="0.5"
                          value={musicOutro}
                          onChange={e => setMusicOutro(Number(e.target.value))}
                        />
                      </div>
                      <audio
                        className="asset-player"
                        controls
                        src={`${API}/api/assets/${musicId}/preview`}
                      />
                    </>
                  )}
                </div>

                <div className="field" style={{ margin: "12px 0" }}>
                  <label htmlFor="loudness">مستوى الصوت النهائي</label>
                  <select id="loudness" value={loudness} onChange={e => setLoudness(e.target.value as typeof loudness)}>
                    <option value="podcast">بودكاست وكتب صوتية (-16 LUFS)</option>
                    <option value="youtube">يوتيوب ومنصات التواصل (-14 LUFS)</option>
                    <option value="broadcast">إذاعة وتلفزيون (-23 LUFS)</option>
                    <option value="off">بدون توحيد (مستوى المحرك كما هو)</option>
                  </select>
                </div>

                {/* Slot 2: Sound Effect / Ambience */}
                <div className={`mixer-slot ${effectId !== "none" ? "active-slot" : ""}`} style={{ marginBottom: 0 }}>
                  <div className="mixer-slot-header">
                    <div className="mixer-slot-title">
                      <Volume2 size={15} />
                      <span>مسار المؤثرات والأجواء ({effects.length} متاح)</span>
                    </div>
                    <div className="action-row" style={{ gap: "6px" }}>
                      {effectId !== "none" && (
                        <button
                          type="button"
                          className="btn btn-outline btn-sm"
                          onClick={() => setEffectId("none")}
                          title="إلغاء المؤثر"
                        >
                          <Trash2 size={13} />
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => openSoundDrawer("local", style?.search_queries?.[0] || "")}
                      >
                        <Globe size={13} />
                        تصفّح المؤثرات والمنصات
                      </button>
                    </div>
                  </div>

                  <div className="mixer-slot-controls">
                    <select id="effect" value={effectId} onChange={e => setEffectId(e.target.value)}>
                      <option value="none">بدون مؤثر صوتي</option>
                      {effects.map(a => (
                        <option key={a.id} value={a.id}>
                          {a.label} — ({a.category || "مؤثرات"})
                        </option>
                      ))}
                    </select>
                  </div>

                  {effectId !== "none" && (
                    <>
                      <div className="two-fields" style={{ marginTop: "10px" }}>
                        <div className="field">
                          <label htmlFor="effectGain">
                            مستوى المؤثر <strong>{Math.round(effectGain * 100)}%</strong>
                          </label>
                          <input
                            id="effectGain"
                            type="range"
                            min="0"
                            max="0.4"
                            step="0.02"
                            value={effectGain}
                            onChange={e => setEffectGain(Number(e.target.value))}
                          />
                        </div>
                        <div className="field">
                          <label htmlFor="effectOffset">
                            بداية الدخول <strong>{effectOffset.toFixed(1)} ث</strong>
                          </label>
                          <input
                            id="effectOffset"
                            type="range"
                            min="0"
                            max="120"
                            step="0.5"
                            value={effectOffset}
                            onChange={e => setEffectOffset(Number(e.target.value))}
                          />
                        </div>
                      </div>
                      <audio
                        className="asset-player"
                        controls
                        src={`${API}/api/assets/${effectId}/preview`}
                      />
                    </>
                  )}
                </div>
              </section>

              {!wideLayout && productionPanel}
            </div>
          </div>
        </main>
      </div>

      <div className="mobile-generate-bar">
        <button
          className="btn btn-primary"
          type="button"
          onClick={() => void onGenerate()}
          disabled={disabled || !edited.trim() || !voices.length}
        >
          {mode === "working" || busyAction === "generate" ? (
            <LoaderCircle size={19} className="spin" />
          ) : (
            <Play size={19} />
          )}
          {mode === "working" ? "جاري إنشاء التسجيل..." : `إنشاء الصوت النهائي · ≈ ${formatDuration(estSeconds)}`}
        </button>
        {mode === "working" && job?.job_id && (
          <button className="btn btn-outline" type="button" onClick={() => void onCancelGenerate()}>
            <Square size={16} /> إيقاف التوليد
          </button>
        )}
      </div>

      <SoundLibraryDrawer
        open={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        request={drawerRequest}
        seed={drawerSeed}
        assets={assets}
        onAssetsChanged={setAssets}
        musicId={musicId}
        effectId={effectId}
        onSelectMusic={setMusicId}
        onSelectEffect={setEffectId}
        notify={setNotice}
        style={style}
        isPublicMode={isPublicMode}
        providers={providers}
        onModeChange={setLibraryMode}
      />
    </div>
  );
}
