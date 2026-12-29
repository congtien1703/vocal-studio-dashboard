import { useEffect, useRef, useState } from "react";
import {
  Disc3,
  Link2,
  Loader2,
  Music,
  Pause,
  Play,
  Search,
  Sparkles,
} from "lucide-react";
import type {
  AudioSourceMode,
  ScaleType,
  SearchResult,
  StudioState,
  TelemetryFrame,
} from "../types/studio";
import { shouldResyncVideo } from "../utils/videoSync";

const KEYS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

declare global {
  interface Window {
    YT?: {
      Player: new (
        el: HTMLElement | string,
        opts: Record<string, unknown>
      ) => YTPlayer;
    };
    onYouTubeIframeAPIReady?: () => void;
  }
}

interface YTPlayer {
  loadVideoById: (id: string) => void;
  cueVideoById: (id: string) => void;
  playVideo: () => void;
  pauseVideo: () => void;
  seekTo: (sec: number, allowSeekAhead?: boolean) => void;
  getCurrentTime: () => number;
  getPlayerState?: () => number;
  mute: () => void;
  destroy: () => void;
}

interface Props {
  state: StudioState;
  telemetry: TelemetryFrame;
  onTrackLoaded: (next: StudioState) => void;
  onPatch: (patch: Record<string, unknown>) => void;
}

function fmtSec(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

function isLikelyUrl(input: string): boolean {
  return /youtube\.com|youtu\.be/i.test(input);
}

export function YouTubeDeck({ state, telemetry, onTrackLoaded, onPatch }: Props) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [loadingTrack, setLoadingTrack] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sepMsg, setSepMsg] = useState<string | null>(null);
  const [separating, setSeparating] = useState(false);

  const playerElRef = useRef<HTMLDivElement | null>(null);
  const ytPlayerRef = useRef<YTPlayer | null>(null);
  const lastResyncRef = useRef<number>(0);
  const sepPollRef = useRef<number | null>(null);

  const track = state.track;
  const activeBpm = state.bpm_override ?? track?.bpm ?? 120;
  const [bpmDraft, setBpmDraft] = useState<string>(String(activeBpm));

  useEffect(() => {
    setBpmDraft(String(activeBpm));
  }, [activeBpm]);

  // Cleanup separation poll on unmount or track switch
  useEffect(() => {
    return () => {
      if (sepPollRef.current !== null) {
        window.clearInterval(sepPollRef.current);
        sepPollRef.current = null;
      }
      setSeparating(false);
    };
  }, [track?.video_id]);

  // Load YouTube IFrame API once
  useEffect(() => {
    if (window.YT?.Player) return;
    const tag = document.createElement("script");
    tag.src = "https://www.youtube.com/iframe_api";
    document.body.appendChild(tag);
  }, []);

  // Mount / update muted YouTube Karaoke video player
  useEffect(() => {
    if (!track?.video_id || !playerElRef.current) return;

    const mountPlayer = () => {
      if (!window.YT?.Player || !playerElRef.current) return;
      if (ytPlayerRef.current) {
        ytPlayerRef.current.cueVideoById(track.video_id);
        ytPlayerRef.current.mute();
        lastResyncRef.current = performance.now();
        return;
      }
      ytPlayerRef.current = new window.YT.Player(playerElRef.current, {
        videoId: track.video_id,
        width: "100%",
        height: "100%",
        playerVars: {
          autoplay: 0,
          controls: 0,
          modestbranding: 1,
          rel: 0,
          mute: 1,
        },
        events: {
          onReady: (ev: { target: YTPlayer }) => {
            ev.target.mute();
          },
        },
      });
    };

    if (window.YT?.Player) {
      mountPlayer();
    } else {
      window.onYouTubeIframeAPIReady = mountPlayer;
    }
  }, [track?.video_id]);

  // Play/pause/mute control keyed ONLY on is_playing & video_id (no 30Hz postMessage spam)
  useEffect(() => {
    const player = ytPlayerRef.current;
    if (!player || !track) return;
    try {
      player.mute();
      if (telemetry.is_playing) {
        player.playVideo();
      } else {
        player.pauseVideo();
      }
    } catch {
      // player still initializing
    }
  }, [telemetry.is_playing, track?.video_id]);

  // Drift resync only when actively playing & outside cooldown
  useEffect(() => {
    const player = ytPlayerRef.current;
    if (!player || !track || !telemetry.is_playing) return;
    try {
      const cur = player.getCurrentTime?.() ?? 0;
      const pState = player.getPlayerState?.() ?? 1;
      const now = performance.now();
      if (
        shouldResyncVideo(
          telemetry.clock_sec,
          cur,
          lastResyncRef.current,
          now,
          pState
        )
      ) {
        player.seekTo(telemetry.clock_sec, true);
        lastResyncRef.current = now;
      }
    } catch {
      // player still initializing
    }
  }, [telemetry.clock_sec, telemetry.is_playing, track?.video_id]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;
    setError(null);

    if (isLikelyUrl(trimmed)) {
      await loadTrack(trimmed);
      return;
    }

    setSearching(true);
    try {
      const res = await fetch("/api/youtube/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: trimmed, limit: 8 }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Không tìm được bài hát");
      setResults(data.results || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lỗi tìm kiếm YouTube");
    } finally {
      setSearching(false);
    }
  };

  const loadTrack = async (urlOrId: string) => {
    setLoadingTrack(true);
    setError(null);
    setSepMsg(null);
    try {
      const res = await fetch("/api/youtube/load", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url_or_id: urlOrId }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Không tải được bài nhạc");
      onTrackLoaded(data as StudioState);
      setResults([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lỗi tải bài nhạc");
    } finally {
      setLoadingTrack(false);
    }
  };

  const togglePlay = async () => {
    const action = telemetry.is_playing ? "pause" : "play";
    await fetch(`/api/transport/${action}`, { method: "POST" });
  };

  const handleSeek = async (sec: number) => {
    lastResyncRef.current = performance.now();
    await fetch("/api/transport/seek", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ seconds: sec }),
    });
    ytPlayerRef.current?.seekTo(sec, true);
  };

  const handleSeparate = async () => {
    if (!track) return;
    const targetVideoId = track.video_id;
    if (sepPollRef.current !== null) {
      window.clearInterval(sepPollRef.current);
      sepPollRef.current = null;
    }
    setSeparating(true);
    setSepMsg(null);
    try {
      const res = await fetch("/api/youtube/separate", { method: "POST" });
      const data = await res.json();
      setSepMsg(data.message || data.status);
      if (data.status === "processing") {
        sepPollRef.current = window.setInterval(async () => {
          try {
            const stRes = await fetch(
              `/api/youtube/separate/status?video_id=${encodeURIComponent(targetVideoId)}`
            );
            const st = await stRes.json();
            setSepMsg(st.message || st.status);
            if (
              st.status === "ready" ||
              st.status === "error" ||
              st.status === "unavailable"
            ) {
              if (sepPollRef.current !== null) {
                window.clearInterval(sepPollRef.current);
                sepPollRef.current = null;
              }
              setSeparating(false);
              if (st.status === "ready") {
                const s = await fetch("/api/state").then((r) => r.json());
                onTrackLoaded(s);
              }
            }
          } catch {
            if (sepPollRef.current !== null) {
              window.clearInterval(sepPollRef.current);
              sepPollRef.current = null;
            }
            setSeparating(false);
            setSepMsg("Mất kết nối khi kiểm tra tiến độ tách giọng");
          }
        }, 2500);
      } else {
        setSeparating(false);
      }
    } catch {
      setSeparating(false);
      setSepMsg("Lỗi khi tách giọng");
    }
  };

  const switchSource = async (mode: AudioSourceMode) => {
    const res = await fetch("/api/youtube/source", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source_mode: mode }),
    });
    if (res.ok) {
      onTrackLoaded(await res.json());
    }
  };

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-zinc-800 bg-zinc-900/70 p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
          <Music className="h-4 w-4 text-amber-400" />
          <span>YouTube Karaoke Deck</span>
        </div>
        {track && (
          <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300 ring-1 ring-emerald-500/30">
            Auto-Tune đã khóa tone {state.config.auto_tune.key}{" "}
            {state.config.auto_tune.scale === "major" ? "Trưởng" : "Thứ"}
          </span>
        )}
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-500" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm bài hát Karaoke trên YouTube hoặc dán link YouTube..."
            className="w-full rounded-xl border border-zinc-700 bg-zinc-950 py-2 pl-9 pr-3 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-amber-500 focus:outline-none"
          />
        </div>
        <button
          type="submit"
          disabled={searching || loadingTrack}
          className="flex items-center gap-1.5 rounded-xl bg-amber-500 px-4 py-2 text-xs font-semibold text-zinc-950 hover:bg-amber-400 disabled:opacity-50"
        >
          {searching || loadingTrack ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : isLikelyUrl(query) ? (
            <Link2 className="h-4 w-4" />
          ) : (
            <Search className="h-4 w-4" />
          )}
          <span>{isLikelyUrl(query) ? "Nạp Link" : "Tìm"}</span>
        </button>
      </form>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      {results.length > 0 && (
        <div className="max-h-56 space-y-1 overflow-y-auto rounded-xl border border-zinc-800 bg-zinc-950 p-2">
          {results.map((r) => (
            <button
              key={r.video_id}
              onClick={() => loadTrack(r.url)}
              className="flex w-full items-center gap-3 rounded-lg p-1.5 text-left transition hover:bg-zinc-800"
            >
              <img
                src={r.thumbnail}
                alt=""
                className="h-10 w-16 shrink-0 rounded object-cover"
              />
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-medium text-zinc-100">{r.title}</p>
                <p className="truncate text-[11px] text-zinc-400">
                  {r.channel} · {fmtSec(r.duration_sec)}
                </p>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Embedded Muted YouTube Karaoke Video */}
      <div className="relative aspect-video w-full overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950">
        {track ? (
          <div ref={playerElRef} className="h-full w-full" />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-zinc-500">
            <Disc3 className="h-10 w-10 opacity-40" />
            <p className="text-xs">Tìm bài Karaoke hoặc dán link YouTube để bắt đầu</p>
          </div>
        )}
        {loadingTrack && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-zinc-950/85 backdrop-blur-sm">
            <Loader2 className="h-7 w-7 animate-spin text-amber-400" />
            <p className="text-xs text-zinc-200">Đang tải nhạc & phân tích BPM / Tone...</p>
          </div>
        )}
      </div>

      {track && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <h2 className="truncate text-sm font-semibold text-zinc-100">{track.title}</h2>
              <p className="truncate text-xs text-zinc-400">{track.channel}</p>
            </div>
            <button
              onClick={togglePlay}
              title="Phím tắt: Space"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-amber-500 text-zinc-950 shadow-lg shadow-amber-500/20 hover:bg-amber-400"
            >
              {telemetry.is_playing ? (
                <Pause className="h-5 w-5 fill-current" />
              ) : (
                <Play className="ml-0.5 h-5 w-5 fill-current" />
              )}
            </button>
          </div>

          <div className="flex items-center gap-2 text-[11px] text-zinc-400">
            <span className="w-10 font-mono">{fmtSec(telemetry.clock_sec)}</span>
            <input
              type="range"
              min={0}
              max={Math.max(1, telemetry.duration_sec || track.duration_sec)}
              step={0.5}
              value={telemetry.clock_sec}
              onChange={(e) => handleSeek(Number(e.target.value))}
              className="studio-slider flex-1"
            />
            <span className="w-10 text-right font-mono">
              {fmtSec(telemetry.duration_sec || track.duration_sec)}
            </span>
          </div>

          {/* Detected BPM & Key/Scale + Vocal Remover */}
          <div className="grid grid-cols-3 gap-2">
            <div className="rounded-xl bg-zinc-950 p-2.5 ring-1 ring-zinc-800">
              <label className="block text-[10px] uppercase tracking-wider text-zinc-500">
                BPM (Nhịp)
              </label>
              <input
                type="number"
                min={40}
                max={240}
                step={0.5}
                value={bpmDraft}
                onChange={(e) => {
                  const val = e.target.value;
                  setBpmDraft(val);
                  const num = Number(val);
                  if (val.trim() !== "" && Number.isFinite(num) && num >= 40 && num <= 240) {
                    onPatch({ bpm: num });
                  }
                }}
                onBlur={() => setBpmDraft(String(activeBpm))}
                className="mt-1 w-full bg-transparent font-mono text-base font-bold text-amber-400 focus:outline-none"
              />
            </div>

            <div className="rounded-xl bg-zinc-950 p-2.5 ring-1 ring-zinc-800">
              <label className="block text-[10px] uppercase tracking-wider text-zinc-500">
                Tone / Âm giai
              </label>
              <div className="mt-1 flex items-center gap-1">
                <select
                  value={state.config.auto_tune.key}
                  onChange={(e) =>
                    onPatch({ auto_tune: { key: e.target.value } })
                  }
                  className="rounded bg-zinc-900 px-1.5 py-0.5 text-sm font-bold text-emerald-400 focus:outline-none"
                >
                  {KEYS.map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
                <select
                  value={state.config.auto_tune.scale}
                  onChange={(e) =>
                    onPatch({ auto_tune: { scale: e.target.value as ScaleType } })
                  }
                  className="rounded bg-zinc-900 px-1 py-0.5 text-xs text-zinc-200 focus:outline-none"
                >
                  <option value="major">Major</option>
                  <option value="minor">Minor</option>
                </select>
              </div>
            </div>

            <div className="rounded-xl bg-zinc-950 p-2.5 ring-1 ring-zinc-800">
              <label className="block text-[10px] uppercase tracking-wider text-zinc-500">
                Nguồn nhạc
              </label>
              {track.beat_ready ? (
                <div className="mt-1 flex gap-1">
                  <button
                    onClick={() => switchSource("original")}
                    className={`flex-1 rounded px-1.5 py-1 text-[11px] font-semibold ${
                      track.source_mode === "original"
                        ? "bg-amber-500 text-zinc-950"
                        : "bg-zinc-800 text-zinc-400"
                    }`}
                  >
                    Gốc
                  </button>
                  <button
                    onClick={() => switchSource("beat")}
                    className={`flex-1 rounded px-1.5 py-1 text-[11px] font-semibold ${
                      track.source_mode === "beat"
                        ? "bg-emerald-500 text-zinc-950"
                        : "bg-zinc-800 text-zinc-400"
                    }`}
                  >
                    Beat
                  </button>
                </div>
              ) : (
                <button
                  onClick={handleSeparate}
                  disabled={separating}
                  className="mt-1 flex w-full items-center justify-center gap-1 rounded bg-zinc-800 px-2 py-1 text-[11px] font-medium text-zinc-200 hover:bg-zinc-700 disabled:opacity-50"
                >
                  <Sparkles className="h-3 w-3 text-amber-400" />
                  <span>{separating ? "Đang tách..." : "Tách giọng"}</span>
                </button>
              )}
            </div>
          </div>

          {sepMsg && (
            <p className="text-[11px] text-amber-300/90">{sepMsg}</p>
          )}
        </div>
      )}
    </section>
  );
}
