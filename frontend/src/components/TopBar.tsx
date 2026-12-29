import {
  Circle,
  FileAudio,
  Headphones,
  Mic,
  MicOff,
  Radio,
  RotateCcw,
  Settings,
  Sliders,
  Square,
} from "lucide-react";
import type { ModeName, StudioState, TelemetryFrame } from "../types/studio";

interface Props {
  state: StudioState;
  telemetry: TelemetryFrame;
  connected: boolean;
  onModeChange: (mode: ModeName) => void;
  onResetMode: () => void;
  onToggleTalk: () => void;
  onToggleMuteMicMonitor: () => void;
  onToggleRecordSource: () => void;
  onToggleRecord: () => void;
  onOpenDevices: () => void;
  onOpenRecordings: () => void;
}

const MODES: { id: ModeName; label: string; desc: string }[] = [
  { id: "hat_live", label: "Hát Live", desc: "Auto-Tune + Reverb BPM" },
  { id: "livestream", label: "Livestream", desc: "Talk/Sing + OBS Bus" },
  { id: "podcast", label: "Podcast", desc: "Giọng ấm sạch ồn" },
];

function formatTimer(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function TopBar({
  state,
  telemetry,
  connected,
  onModeChange,
  onResetMode,
  onToggleTalk,
  onToggleMuteMicMonitor,
  onToggleRecordSource,
  onToggleRecord,
  onOpenDevices,
  onOpenRecordings,
}: Props) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 bg-zinc-900/90 px-5 py-3 backdrop-blur">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-500/15 text-amber-400 ring-1 ring-amber-500/30">
          <Sliders className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-sm font-semibold tracking-wide text-zinc-100">
            VOCAL STUDIO CONSOLE
          </h1>
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <span
              className={`inline-block h-2 w-2 rounded-full ${
                connected ? "bg-emerald-400" : "bg-rose-500"
              }`}
            />
            <span>{connected ? "CoreAudio Online" : "Đang kết nối..."}</span>
            {state.routing.stream_active && (
              <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-medium text-cyan-300 ring-1 ring-cyan-500/30">
                OBS / Stream Ready
              </span>
            )}
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1.5 rounded-xl bg-zinc-950 p-1 ring-1 ring-zinc-800">
        {MODES.map((m) => {
          const active = state.active_mode === m.id;
          return (
            <button
              key={m.id}
              onClick={() => onModeChange(m.id)}
              title={m.desc}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                active
                  ? "bg-amber-500 text-zinc-950 shadow-sm shadow-amber-500/30"
                  : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
              }`}
            >
              {m.label}
            </button>
          );
        })}
        <button
          onClick={onResetMode}
          title="Đưa chế độ hiện tại về mặc định"
          className="ml-1 rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={onToggleTalk}
          title="Phím tắt: T — Tắt nhanh Auto-Tune & Reverb khi nói chuyện với khán giả"
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ring-1 ${
            state.talk_mode
              ? "bg-cyan-500/20 text-cyan-300 ring-cyan-400/50"
              : "bg-zinc-800 text-zinc-300 ring-zinc-700 hover:bg-zinc-700"
          }`}
        >
          <Radio className="h-3.5 w-3.5" />
          {state.talk_mode ? "Đang nói (Clean)" : "Đang hát (FX)"}
        </button>

        <button
          onClick={onToggleMuteMicMonitor}
          title="Tắt tiếng mic trong tai nghe kiểm âm (không ảnh hưởng livestream)"
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ring-1 ${
            state.config.mixer.mute_mic_in_monitor
              ? "bg-amber-500/15 text-amber-300 ring-amber-500/40"
              : "bg-zinc-800 text-zinc-300 ring-zinc-700 hover:bg-zinc-700"
          }`}
        >
          {state.config.mixer.mute_mic_in_monitor ? (
            <MicOff className="h-3.5 w-3.5" />
          ) : (
            <Headphones className="h-3.5 w-3.5" />
          )}
          {state.config.mixer.mute_mic_in_monitor ? "Tắt Mic tai nghe" : "Nghe Mic"}
        </button>

        <button
          onClick={onToggleRecordSource}
          title="Chuyển nguồn thu âm: Chỉ thu giọng nói sạch (bỏ nhạc nền) hoặc Giọng + Nhạc"
          className={`rounded-lg px-2.5 py-1.5 text-[11px] font-semibold transition ring-1 ${
            (state.config.mixer.record_source ?? "vocal_only") === "vocal_only"
              ? "bg-emerald-500/15 text-emerald-300 ring-emerald-500/40"
              : "bg-zinc-800 text-zinc-300 ring-zinc-700 hover:bg-zinc-700"
          }`}
        >
          {(state.config.mixer.record_source ?? "vocal_only") === "vocal_only"
            ? "Chỉ thu giọng"
            : "Giọng + Nhạc"}
        </button>

        <button
          onClick={onToggleRecord}
          title="Phím tắt: R — Thu âm"
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ring-1 ${
            telemetry.is_recording
              ? "bg-rose-600 text-white ring-rose-400 animate-pulse"
              : "bg-zinc-800 text-zinc-200 ring-zinc-700 hover:bg-rose-600/20 hover:text-rose-300"
          }`}
        >
          {telemetry.is_recording ? (
            <>
              <Square className="h-3 w-3 fill-current" />
              <span>{formatTimer(telemetry.record_sec)}</span>
            </>
          ) : (
            <>
              <Circle className="h-3 w-3 fill-rose-500 text-rose-500" />
              <span>Thu âm</span>
            </>
          )}
        </button>

        <button
          onClick={onOpenRecordings}
          title="Danh sách file đã thu"
          className="flex items-center gap-1 rounded-lg bg-zinc-800 px-2.5 py-1.5 text-xs text-zinc-300 ring-1 ring-zinc-700 hover:bg-zinc-700"
        >
          <FileAudio className="h-3.5 w-3.5" />
          <span>File thu</span>
        </button>

        <button
          onClick={onOpenDevices}
          title="Cài đặt Mic, Tai nghe, OBS (BlackHole) & Plugin AU/VST"
          className="flex items-center gap-1 rounded-lg bg-zinc-800 px-2.5 py-1.5 text-xs text-zinc-300 ring-1 ring-zinc-700 hover:bg-zinc-700"
        >
          <Settings className="h-3.5 w-3.5" />
          <Mic className="h-3.5 w-3.5" />
        </button>
      </div>
    </header>
  );
}
