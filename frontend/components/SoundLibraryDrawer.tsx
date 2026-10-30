"use client";
import { useEffect, useRef, useState } from "react";
import {
  Check, CloudDownload, Compass, ExternalLink, Globe, Library, LoaderCircle, PlusCircle, Search,
  Upload, X
} from "lucide-react";
import { API, AudioAsset, ExternalLibraryInfo, LibrarySearchResponse, RemoteAudioItem, StyleResult, callApi } from "../lib/api";
import { LOCAL_SYNONYMS, QUICK_SEARCH_TAGS } from "../lib/content";

export type LibraryMode = "local" | "online" | "upload";
type Provider = "all" | "openverse" | "pixabay" | "freesound" | "bbc" | "mixkit" | "zapsplat" | "ende" | "chosic" | "wikimedia";
type ImportOrigin = { license?: string; source?: string; page_url?: string };
type ImportFn = (url: string, label: string, kind: "music" | "effect", idKey: string, origin?: ImportOrigin) => Promise<void>;

/** A request from the studio: open the drawer on a tab, optionally searching for `query`. `nonce` makes repeats count. */
export type DrawerRequest = { mode: LibraryMode; query?: string; nonce: number };
/** A suggestion from the script analysis: preset the search to `query`, and run it when `search` is true. */
export type DrawerSeed = { query: string; search: boolean; nonce: number };

type Props = {
  open: boolean;
  onClose: () => void;
  request: DrawerRequest | null;
  seed: DrawerSeed | null;
  assets: AudioAsset[];
  onAssetsChanged: (assets: AudioAsset[]) => void;
  musicId: string;
  effectId: string;
  onSelectMusic: (id: string) => void;
  onSelectEffect: (id: string) => void;
  notify: (message: string) => void;
  style: StyleResult | null;
  isPublicMode: boolean;
  providers: Record<string, boolean>;
  /** Tells the studio which tab is showing (the side rail highlights it). */
  onModeChange?: (mode: LibraryMode) => void;
};

function RemoteSoundCard(props: { item: RemoteAudioItem; importingId: string; compact?: boolean; onImport: ImportFn }) {
  const { item, importingId, compact, onImport } = props;
  const streamSrc = item.url.startsWith("/") ? `${API}${item.url}` : item.url;
  return (
    <div className="sound-card">
      <div className="sound-card-top">
        <div>
          <div className="sound-card-title">{item.title}</div>
          <small style={{ color: "var(--muted)", fontSize: "11px" }}>
            {item.source} {!compact && item.size_kb ? `• ${item.size_kb} KB ` : ""}
            {item.duration_seconds ? `• ${item.duration_seconds}s` : ""}
          </small>
        </div>
      </div>
      <div className="license-line" title={item.license}>
        الرخصة: {item.license}
        {item.page_url && (
          <>
            {" • "}
            <a href={item.page_url} target="_blank" rel="noreferrer">صفحة المصدر</a>
          </>
        )}
      </div>
      <audio className="asset-player" controls preload="none" src={streamSrc} />
      <div className="sound-actions">
        <button
          type="button"
          className="btn btn-secondary"
          disabled={importingId !== ""}
          onClick={() => void onImport(item.url, item.title, "effect", item.id + "_fx", item)}
        >
          {importingId === item.id + "_fx" ? <LoaderCircle size={13} className="spin" /> : <CloudDownload size={13} />}
          {compact ? "+ كمؤثر" : "استيراد كمؤثر"}
        </button>
        <button
          type="button"
          className="btn btn-outline"
          disabled={importingId !== ""}
          onClick={() => void onImport(item.url, item.title, "music", item.id + "_bg", item)}
        >
          {importingId === item.id + "_bg" ? <LoaderCircle size={13} className="spin" /> : <PlusCircle size={13} />}
          {compact ? "+ كموسيقى" : "استيراد كموسيقى"}
        </button>
      </div>
    </div>
  );
}

export default function SoundLibraryDrawer(props: Props) {
  const {
    open, onClose, request, seed, assets, onAssetsChanged, musicId, effectId,
    onSelectMusic, onSelectEffect, notify, style, isPublicMode, providers, onModeChange,
  } = props;
  // Names kept from the studio page so the markup below reads the same as before the split.
  const setMusicId = onSelectMusic;
  const setEffectId = onSelectEffect;
  const setNotice = notify;
  const setAssets = onAssetsChanged;
  const searchAbortRef = useRef<AbortController | null>(null);

  const [libraryMode, setLibraryMode] = useState<"local" | "online" | "upload">("local");
  const [selectedCategory, setSelectedCategory] = useState<string>("الكل");
  const [localFilter, setLocalFilter] = useState<string>("");
  const [onlineQuery, setOnlineQuery] = useState<string>("سرد قصصي");
  const [onlineProvider, setOnlineProvider] = useState<
    "all" | "openverse" | "pixabay" | "freesound" | "bbc" | "mixkit" | "zapsplat" | "ende" | "chosic" | "wikimedia"
  >("all");
  const [onlineResults, setOnlineResults] = useState<RemoteAudioItem[]>([]);
  const [externalDirs, setExternalDirs] = useState<ExternalLibraryInfo[]>([]);
  const [searchingOnline, setSearchingOnline] = useState<boolean>(false);
  const [importingId, setImportingId] = useState<string>("");
  const [customUrl, setCustomUrl] = useState<string>("");
  const [customLabel, setCustomLabel] = useState<string>("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadLabel, setUploadLabel] = useState<string>("");
  async function onSearchOnline(
    queryOverride?: string,
    providerOverride?: "all" | "openverse" | "pixabay" | "freesound" | "bbc" | "mixkit" | "zapsplat" | "ende" | "chosic" | "wikimedia"
  ) {
    const q = (queryOverride ?? onlineQuery).trim();
    const prov = providerOverride ?? onlineProvider;
    if (queryOverride !== undefined) setOnlineQuery(queryOverride);
    if (providerOverride !== undefined) setOnlineProvider(providerOverride);

    if (searchAbortRef.current) {
      searchAbortRef.current.abort();
    }
    const abortCtrl = new AbortController();
    searchAbortRef.current = abortCtrl;

    setSearchingOnline(true);
    try {
      const res = await callApi<LibrarySearchResponse>(
        `/api/library/search?q=${encodeURIComponent(q || "موسيقى هادئة")}&provider=${encodeURIComponent(prov)}`,
        undefined,
        { signal: abortCtrl.signal }
      );
      setOnlineResults(res.results);
      if (res.directories?.length) setExternalDirs(res.directories);
    } catch (e) {
      if (e instanceof Error && e.name === "AbortError") {
        return;
      }
      setNotice(e instanceof Error ? e.message : "تعذر البحث في المكتبة العالمية");
    } finally {
      if (searchAbortRef.current === abortCtrl) {
        setSearchingOnline(false);
      }
    }
  }

  async function onImportRemote(
    url: string, label: string, kind: "music" | "effect", idKey: string,
    origin?: { license?: string; source?: string; page_url?: string }
  ) {
    setImportingId(idKey);
    try {
      const res = await callApi<{ status: string; asset: AudioAsset }>("/api/library/import", {
        url,
        label,
        kind,
        category: origin?.source ? `مستوردة (${origin.source})` : "مستوردة",
        license: origin?.license ?? "",
        source: origin?.source ?? "",
        source_url: origin?.page_url ?? url,
      });
      const updated = await callApi<{ assets: AudioAsset[] }>("/api/assets");
      setAssets(updated.assets);
      if (kind === "music") setMusicId(res.asset.id);
      else setEffectId(res.asset.id);
      setNotice(`تم استيراد «${res.asset.label}» وتفعيله بنجاح في مشروعك.`);
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "فشل استيراد الملف الصوتي");
    } finally {
      setImportingId("");
    }
  }

  async function onUploadLocalFile(kind: "music" | "effect") {
    if (!uploadFile) return;
    const idKey = `upload_${kind}`;
    setImportingId(idKey);
    try {
      const defaultTitle = uploadFile.name.replace(/\.[^/.]+$/, "");
      const form = new FormData();
      form.append("file", uploadFile);
      form.append("label", uploadLabel.trim() || defaultTitle);
      form.append("kind", kind);
      form.append("category", "ملفات مرفوعة");
      const response = await fetch(`${API}/api/library/upload-file`, { method: "POST", body: form });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : `فشل الرفع (${response.status})`);
      }
      const res = (await response.json()) as { status: string; asset: AudioAsset };
      const updated = await callApi<{ assets: AudioAsset[] }>("/api/assets");
      setAssets(updated.assets);
      if (kind === "music") setMusicId(res.asset.id);
      else setEffectId(res.asset.id);
      setUploadFile(null);
      setUploadLabel("");
      setNotice(`تم رفع واستيراد «${res.asset.label}» وتفعيله بنجاح في مشروعك.`);
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "فشل رفع الملف الصوتي");
    } finally {
      setImportingId("");
    }
  }

  useEffect(() => {
    onModeChange?.(libraryMode);
  }, [libraryMode, onModeChange]);

  // The studio asked to open the drawer (button, recommendation chip ...).
  useEffect(() => {
    if (!request) return;
    setLibraryMode(request.mode);
    if (request.query !== undefined) {
      setLocalFilter(request.query);
      setOnlineQuery(request.query);
      void onSearchOnline(request.query, onlineProvider);
    } else if (onlineResults.length === 0) {
      const defaultQ = style?.search_queries?.[0] || onlineQuery;
      void onSearchOnline(defaultQ, onlineProvider);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [request?.nonce]);

  // The script analysis suggested a search: preset it (and prefetch results so the drawer opens ready).
  useEffect(() => {
    if (!seed) return;
    setOnlineQuery(seed.query);
    if (seed.search) {
      setLocalFilter(seed.query);
      void onSearchOnline(seed.query, onlineProvider);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seed?.nonce]);

  useEffect(() => {
    const q = localFilter.trim();
    if (q.length < 2) return;
    const timer = window.setTimeout(() => {
      void onSearchOnline(q, onlineProvider);
    }, 450);
    return () => window.clearTimeout(timer);
  }, [localFilter]);
  const music = assets.filter(a => a.kind === "music");
  const effects = assets.filter(a => a.kind === "effect");
  const categories = ["الكل", ...Array.from(new Set(assets.map(a => a.category || "عام")))];
  const filteredLocalAssets = assets.filter(a => {
    const matchesCat = selectedCategory === "الكل" || (a.category || "عام") === selectedCategory;
    const q = localFilter.trim();
    if (!q) return matchesCat;
    const wordParts = q.split(/\s+/).filter(w => w.length >= 2);
    const terms = [
      q,
      ...(LOCAL_SYNONYMS[q] || []),
      ...wordParts,
      ...wordParts.flatMap(w => LOCAL_SYNONYMS[w] || []),
    ];
    const blob = `${a.label} ${a.category || ""}`;
    const matchesSearch = terms.some(t => blob.includes(t));
    return matchesCat && matchesSearch;
  });
  const activeMusicAsset = music.find(m => m.id === musicId);
  const activeEffectAsset = effects.find(f => f.id === effectId);

  if (!open) return null;
  return (
    <div
      className="drawer-backdrop"
      onClick={e => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside className="drawer-panel" aria-label="مكتبة المؤثرات الصوتية والموسيقى المجانية">
        {/* Drawer Header */}
        <div className="drawer-header">
          <div>
            <h2>
              <Library size={20} style={{ color: "var(--primary)" }} />
              مكتبة المؤثرات الصوتية والموسيقى
            </h2>
            <div className="panel-subtitle">
              بحث بالعربية أو الإنجليزية في المكتبات العالمية، مع رخصة كل مقطع ومصدره
            </div>
          </div>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => onClose()}
          >
            <X size={16} /> إغلاق
          </button>
        </div>

        {/* Drawer Mode Tabs */}
        <div className="drawer-tabs">
          <button
            type="button"
            className={`chip-btn ${libraryMode === "local" ? "active" : ""}`}
            onClick={() => setLibraryMode("local")}
          >
            <Search size={14} />
            البحث الشامل السريع ({assets.length} مدمج + المنصات العالمية)
          </button>
          <button
            type="button"
            className={`chip-btn ${libraryMode === "online" ? "active" : ""}`}
            onClick={() => {
              setLibraryMode("online");
              if (onlineResults.length === 0) void onSearchOnline(onlineQuery);
            }}
          >
            <Globe size={14} />
            تصفّح حسب المنصة (Openverse / BBC / Wikimedia / Freesound...)
          </button>
          <button
            type="button"
            className={`chip-btn ${libraryMode === "upload" ? "active" : ""}`}
            onClick={() => {
              if (isPublicMode) {
                setNotice("ميزة الرفع والاستيراد المباشر معطّلة في وضع المشاركة العامة لحماية موارد الخادم.");
                return;
              }
              setLibraryMode("upload");
            }}
            title={isPublicMode ? "معطّل في النسخة العامة" : ""}
            style={isPublicMode ? { opacity: 0.6 } : undefined}
          >
            <Upload size={14} />
            {isPublicMode ? "رفع واستيراد (معطّل في النسخة العامة)" : "رفع ملف من جهازك أو استيراد رابط"}
          </button>
        </div>

        {/* Drawer Scrollable Body */}
        <div className="drawer-body">
          {libraryMode === "local" && (
            <>
              <div className="search-bar">
                <input
                  type="text"
                  className="search-input"
                  value={localFilter}
                  onChange={e => setLocalFilter(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === "Enter" && localFilter.trim()) {
                      void onSearchOnline(localFilter.trim(), onlineProvider);
                    }
                  }}
                  placeholder="ابحث بالعربية أو الإنجليزية (مثال: سرد قصصي، وثائقي، مطر، رعد، أمواج، مقهى، بيانو، عود...)"
                />
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={searchingOnline}
                  onClick={() => {
                    const q = localFilter.trim() || onlineQuery;
                    void onSearchOnline(q, onlineProvider);
                  }}
                >
                  {searchingOnline ? <LoaderCircle size={15} className="spin" /> : <Search size={15} />}
                  {searchingOnline ? "جاري البحث..." : "بحث شامل"}
                </button>
              </div>

              {/* Script-specific suggested searches */}
              {style?.search_queries && style.search_queries.length > 0 && (
                <div className="quick-tags" style={{ marginBottom: "8px" }}>
                  <span style={{ fontSize: "11.5px", color: "var(--primary)", fontWeight: 600 }}>
                    ✨ مقترح لنصك الحالي:
                  </span>
                  {style.search_queries.map(sq => (
                    <button
                      key={sq}
                      type="button"
                      className={`cat-pill ${localFilter === sq ? "active" : ""}`}
                      onClick={() => {
                        setLocalFilter(sq);
                        void onSearchOnline(sq, onlineProvider);
                      }}
                    >
                      {sq}
                    </button>
                  ))}
                </div>
              )}

              {/* Quick Search Tags */}
              <div className="quick-tags">
                <span style={{ fontSize: "11.5px", color: "var(--muted)" }}>بحث فوري:</span>
                {QUICK_SEARCH_TAGS.map(tag => (
                  <button
                    key={tag}
                    type="button"
                    className="tag-pill"
                    onClick={() => {
                      setLocalFilter(tag);
                      void onSearchOnline(tag, onlineProvider);
                    }}
                  >
                    {tag}
                  </button>
                ))}
              </div>

              {/* Category Filter Pills */}
              <div className="library-tabs">
                {categories.map(cat => (
                  <button
                    key={cat}
                    type="button"
                    className={`cat-pill ${selectedCategory === cat ? "active" : ""}`}
                    onClick={() => setSelectedCategory(cat)}
                  >
                    {cat}
                  </button>
                ))}
              </div>

              {/* Built-in & Imported Assets Grid */}
              {filteredLocalAssets.length > 0 && (
                <div className="library-grid">
                  {filteredLocalAssets.map(item => {
                    const isSelected =
                      (item.kind === "music" && musicId === item.id) ||
                      (item.kind === "effect" && effectId === item.id);
                    return (
                      <div key={item.id} className={`sound-card ${isSelected ? "selected-card" : ""}`}>
                        <div className="sound-card-top">
                          <div>
                            <div className="sound-card-title">{item.label}</div>
                            <small style={{ color: "var(--muted)", fontSize: "11px" }}>
                              {item.category || (item.kind === "music" ? "موسيقى" : "مؤثر")}
                            </small>
                          </div>
                          <span
                            className={`sound-badge ${item.origin === "procedural" ? "cc0" : "license-check"}`}
                            title={item.license}
                          >
                            {item.origin === "procedural" ? "مدمج CC0" : "راجع الرخصة"}
                          </span>
                        </div>
                        <audio
                          className="asset-player"
                          controls
                          preload="none"
                          src={`${API}/api/assets/${item.id}/preview`}
                        />
                        <div className="sound-actions">
                          <button
                            type="button"
                            className={`btn ${isSelected ? "btn-primary" : "btn-secondary"}`}
                            onClick={() => {
                              if (item.kind === "music") {
                                setMusicId(isSelected ? "none" : item.id);
                                setNotice(
                                  isSelected
                                    ? "تم إلغاء الخلفية الموسيقية."
                                    : `تم اختيار الخلفية الموسيقية: ${item.label}`
                                );
                              } else {
                                setEffectId(isSelected ? "none" : item.id);
                                setNotice(
                                  isSelected
                                    ? "تم إلغاء المؤثر الصوتي."
                                    : `تم اختيار المؤثر الصوتي: ${item.label}`
                                );
                              }
                            }}
                          >
                            <Check size={13} />
                            {isSelected
                              ? "مُفعّل حالياً (إلغاء)"
                              : item.kind === "music"
                              ? "+ تعيين كخلفية موسيقية"
                              : "+ تعيين كمؤثر صوتي"}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Live Online Results when searching */}
              {(localFilter.trim().length >= 2 || onlineResults.length > 0) && (
                <div style={{ marginTop: "20px" }}>
                  <div className="editor-box-header" style={{ marginBottom: "10px" }}>
                    <label className="field-label">
                      🌐 نتائج المنصات العالمية المباشرة ({onlineResults.length} مقطع صوتي مطابق)
                    </label>
                    <span className="badge-soft">
                      {searchingOnline ? "جاري الجلب..." : "استماع واستيراد بضغطة زر"}
                    </span>
                  </div>
                  {searchingOnline && onlineResults.length === 0 ? (
                    <div className="help">
                      <LoaderCircle size={15} className="spin" />
                      <span>جاري البحث في المنصات الصوتية العالمية...</span>
                    </div>
                  ) : (
                    <div className="library-grid">
                      {onlineResults.map(item => (
                        <RemoteSoundCard key={item.id} item={item} importingId={importingId} compact onImport={onImportRemote} />
                      ))}
                    </div>
                  )}
                </div>
              )}
            </>
          )}

          {libraryMode === "online" && (
            <>
              <div className="cat-pills">
                {(
                  [
                    { id: "all", label: `🌐 كل المنصات المتاحة (${Object.values(providers).filter(Boolean).length || 9})` },
                    { id: "openverse", label: "🆓 Openverse" },
                    { id: "pixabay", label: "🔊 Pixabay" },
                    { id: "freesound", label: "🎧 Freesound" },
                    { id: "bbc", label: "🎙️ BBC Sound Effects" },
                    { id: "mixkit", label: "🎚️ Mixkit" },
                    { id: "zapsplat", label: "⚡ ZapSplat" },
                    { id: "ende", label: "🎬 Ende.app" },
                    { id: "chosic", label: "🎵 Chosic" },
                    { id: "wikimedia", label: "📚 Wikimedia Commons" },
                  ] as const
                ).map(p => (
                  <button
                    key={p.id}
                    type="button"
                    className={`cat-pill ${onlineProvider === p.id ? "active" : ""}`}
                    disabled={p.id !== "all" && providers[p.id] === false}
                    title={
                      p.id !== "all" && providers[p.id] === false
                        ? "معطّلة: لا توجد واجهة برمجية رسمية. فعّلها بإضافة ALLOW_SCRAPING=1 إلى backend/.env"
                        : undefined
                    }
                    onClick={() => void onSearchOnline(onlineQuery, p.id)}
                  >
                    {p.label}
                  </button>
                ))}
              </div>

              <div className="search-bar">
                <input
                  type="text"
                  className="search-input"
                  value={onlineQuery}
                  onChange={e => setOnlineQuery(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === "Enter") void onSearchOnline();
                  }}
                  placeholder="ابحث بالعربية أو الإنجليزية في المنصات العالمية..."
                />
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={searchingOnline}
                  onClick={() => void onSearchOnline()}
                >
                  {searchingOnline ? <LoaderCircle size={15} className="spin" /> : <Search size={15} />}
                  {searchingOnline ? "جاري البحث..." : "بحث"}
                </button>
              </div>

              <div className="quick-tags">
                <span style={{ fontSize: "11.5px", color: "var(--muted)" }}>وسوم سريعة:</span>
                {QUICK_SEARCH_TAGS.map(tag => (
                  <button
                    key={tag}
                    type="button"
                    className="tag-pill"
                    onClick={() => void onSearchOnline(tag)}
                  >
                    {tag}
                  </button>
                ))}
              </div>

              {onlineResults.length > 0 ? (
                <div className="library-grid">
                  {onlineResults.map(item => (
                    <RemoteSoundCard key={item.id} item={item} importingId={importingId} onImport={onImportRemote} />
                  ))}
                </div>
              ) : (
                <div className="help">
                  <Compass size={16} />
                  <span>اختر أحد الوسوم السريعة أعلاه أو اكتب كلمة البحث لاستعراض آلاف المؤثرات المجانية.</span>
                </div>
              )}
            </>
          )}

          {libraryMode === "upload" && (
            <>
              <div className="editor-box" style={{ marginBottom: "16px" }}>
                <div className="editor-box-header">
                  <label className="field-label">1. رفع ملف صوتي من جهازك (MP3 / WAV / OGG / M4A / FLAC)</label>
                  <span className="badge-soft">يُدمج بدقة 24kHz WAV</span>
                </div>
                <div className="search-bar" style={{ marginTop: "10px", marginBottom: 0 }}>
                  <input
                    type="text"
                    className="search-input"
                    value={uploadLabel}
                    onChange={e => setUploadLabel(e.target.value)}
                    placeholder="اسم المؤثر أو الموسيقى (اختياري)"
                  />
                  <input
                    type="file"
                    accept="audio/*,.mp3,.wav,.ogg,.m4a,.flac"
                    className="search-input"
                    onChange={e => setUploadFile(e.target.files?.[0] || null)}
                    style={{ padding: "7px 10px" }}
                  />
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={!uploadFile || importingId !== ""}
                    onClick={() => void onUploadLocalFile("effect")}
                  >
                    {importingId === "upload_effect" ? <LoaderCircle size={14} className="spin" /> : <Upload size={14} />}
                    رفع كمؤثر
                  </button>
                  <button
                    type="button"
                    className="btn btn-outline"
                    disabled={!uploadFile || importingId !== ""}
                    onClick={() => void onUploadLocalFile("music")}
                  >
                    {importingId === "upload_music" ? <LoaderCircle size={14} className="spin" /> : <PlusCircle size={14} />}
                    رفع كموسيقى
                  </button>
                </div>
              </div>

              <div className="editor-box" style={{ marginBottom: "18px" }}>
                <div className="editor-box-header">
                  <label className="field-label">2. استيراد مباشر عبر رابط صوتي أو رابط صفحة (Chosic / Ende / MP3)</label>
                  <span className="badge-soft">استيراد فوري</span>
                </div>
                <div className="search-bar" style={{ marginTop: "10px", marginBottom: 0 }}>
                  <input
                    type="text"
                    className="search-input"
                    value={customLabel}
                    onChange={e => setCustomLabel(e.target.value)}
                    placeholder="اسم المقطع (مثال: صوت رياح)"
                  />
                  <input
                    type="url"
                    className="search-input"
                    value={customUrl}
                    onChange={e => setCustomUrl(e.target.value)}
                    placeholder="https://..."
                  />
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={!customUrl.trim() || importingId !== ""}
                    onClick={() =>
                      void onImportRemote(customUrl.trim(), customLabel.trim() || "مؤثر خارجي", "effect", "custom_fx")
                    }
                  >
                    {importingId === "custom_fx" ? <LoaderCircle size={14} className="spin" /> : <CloudDownload size={14} />}
                    إضافة كمؤثر
                  </button>
                  <button
                    type="button"
                    className="btn btn-outline"
                    disabled={!customUrl.trim() || importingId !== ""}
                    onClick={() =>
                      void onImportRemote(customUrl.trim(), customLabel.trim() || "موسيقى خارجية", "music", "custom_bg")
                    }
                  >
                    {importingId === "custom_bg" ? <LoaderCircle size={14} className="spin" /> : <PlusCircle size={14} />}
                    إضافة كموسيقى
                  </button>
                </div>
              </div>

              {externalDirs.length > 0 && (
                <>
                  <label className="field-label" style={{ display: "block", marginBottom: "8px" }}>
                    دليل المكتبات الصوتية العالمية المربوطة ({externalDirs.length} منصة)
                  </label>
                  <div className="ext-dirs">
                    {externalDirs.map(dir => (
                      <div key={dir.name} className="ext-card">
                        <b>
                          <span>{dir.name}</span>
                          <span className="sound-badge cc0">{dir.license}</span>
                        </b>
                        <small>{dir.description}</small>
                        <a href={dir.url} target="_blank" rel="noreferrer">
                          فتح الموقع <ExternalLink size={12} />
                        </a>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </>
          )}
        </div>

        {/* Drawer Footer */}
        <div className="drawer-footer">
          <div>
            الخلفية المفعّلة: <strong>{activeMusicAsset ? activeMusicAsset.label : "بدون موسيقى"}</strong> • المؤثر المفعّل:{" "}
            <strong>{activeEffectAsset ? activeEffectAsset.label : "بدون مؤثر"}</strong>
          </div>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => onClose()}>
            <Check size={14} /> تم الاختيار والعودة للاستوديو
          </button>
        </div>
      </aside>
    </div>
  );
}
