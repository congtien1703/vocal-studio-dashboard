import { Volume2, VolumeX } from "lucide-react";
import type { MixerParams, SoloChannel, TelemetryFrame } from "../types/studio";

interface Props {
  mixer: MixerParams;
  telemetry: TelemetryFrame;
  onPatchMixer: (patch: Partial<MixerParams>) => void;
}

function VuBar({ level }: { level: number }) {
  const pct = Math.min(100, Math.max(0, Math.round(level * 100)));
  const color =
    pct > 85 ? "bg-rose-500" : pct > 65 ? "bg-amber-400" : "bg-emerald-400";
  return (
    <div className="relative h-44 w-2.5 overflow-hidden rounded-full bg-zinc-950 ring-1 ring-zinc-800">
      <div
        className={`absolute bottom-0 left-0 right-0 transition-all duration-75 ${color}`}
        style={{ height: `${pct}%` }}
      />
    </div>
  );
}

interface StripProps {
  label: string;
  sublabel: string;
  value: number;
  vu: number;
  muted: boolean;
  soloActive?: boolean;
  onChange: (val: number) => void;
  onToggleMute: () => void;
  onToggleSolo?: () => void;
}

function ChannelStrip({
  label,
  sublabel,
  value,
  vu,
  muted,
  soloActive,
  onChange,
  onToggleMute,
  onToggleSolo,
}: StripProps) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-xl bg-zinc-950/90 px-3 py-4 ring-1 ring-zinc-800">
      <div className="text-center">
        <div className="text-xs font-bold tracking-wide text-zinc-100">{label}</div>
        <div className="text-[10px] text-zinc-500">{sublabel}</div>
      </div>

      <div className="flex items-center gap-3">
        <VuBar level={muted ? 0 : vu} />
        <input
          type="range"
          min={0}
          max={1.5}
          step={0.01}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          className="studio-fader"
        />
      </div>

      <div className="font-mono text-xs font-semibold text-amber-400">
        {Math.round(value * 100)}%
      </div>

      <div className="flex items-center gap-1.5">
        <button
          onClick={onToggleMute}
          className={`rounded-lg p-1.5 text-xs font-bold transition ring-1 ${
            muted
              ? "bg-rose-600 text-white ring-rose-400"
              : "bg-zinc-800 text-zinc-300 ring-zinc-700 hover:bg-zinc-700"
          }`}
          title="Mute"
        >
          {muted ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}
        </button>

        {onToggleSolo && (
          <button
            onClick={onToggleSolo}
            title="Solo chỉ trên tai nghe kiểm âm (không cắt tiếng livestream)"
            className={`rounded-lg px-2 py-1 text-[11px] font-bold transition ring-1 ${
              soloActive
                ? "bg-amber-500 text-zinc-950 ring-amber-300"
                : "bg-zinc-800 text-zinc-400 ring-zinc-700 hover:bg-zinc-700"
            }`}
          >
            S
          </button>
        )}
      </div>
    </div>
  );
}

export function MixerConsole({ mixer, telemetry, onPatchMixer }: Props) {
  const toggleSolo = (ch: SoloChannel) => {
    onPatchMixer({ solo_channel: mixer.solo_channel === ch ? "none" : ch });
  };

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-zinc-800 bg-zinc-900/70 p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
          Studio Mixer
        </span>
        <span className="text-[10px] text-zinc-500">
          Solo (S) chỉ tác động tai nghe
        </span>
      </div>

      <div className="grid grid-cols-3 gap-2.5">
        <ChannelStrip
          label="VOCAL"
          sublabel="Mic"
          value={mixer.vocal_volume}
          vu={telemetry.vocal_vu}
          muted={mixer.vocal_muted}
          soloActive={mixer.solo_channel === "vocal"}
          onChange={(v) => onPatchMixer({ vocal_volume: v })}
          onToggleMute={() => onPatchMixer({ vocal_muted: !mixer.vocal_muted })}
          onToggleSolo={() => toggleSolo("vocal")}
        />
        <ChannelStrip
          label="MUSIC"
          sublabel="YouTube"
          value={mixer.music_volume}
          vu={telemetry.music_vu}
          muted={mixer.music_muted}
          soloActive={mixer.solo_channel === "music"}
          onChange={(v) => onPatchMixer({ music_volume: v })}
          onToggleMute={() => onPatchMixer({ music_muted: !mixer.music_muted })}
          onToggleSolo={() => toggleSolo("music")}
        />
        <ChannelStrip
          label="MASTER"
          sublabel="Out / OBS"
          value={mixer.master_volume}
          vu={telemetry.master_vu}
          muted={mixer.master_muted}
          onChange={(v) => onPatchMixer({ master_volume: v })}
          onToggleMute={() => onPatchMixer({ master_muted: !mixer.master_muted })}
        />
      </div>
    </section>
  );
}
