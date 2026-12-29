import { AudioWaveform, Sparkles, Waves } from "lucide-react";
import type {
  DelayDivision,
  PluginInfo,
  ReverbStyle,
  StudioState,
  TelemetryFrame,
} from "../types/studio";

interface Props {
  state: StudioState;
  telemetry: TelemetryFrame;
  plugins: PluginInfo[];
  onPatch: (patch: Record<string, unknown>) => void;
  onSelectPlugin: (path: string | null) => void;
}

function KnobSlider({
  label,
  valueText,
  min,
  max,
  step,
  value,
  onChange,
}: {
  label: string;
  valueText: string;
  min: number;
  max: number;
  step: number;
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-[11px]">
        <span className="text-zinc-400">{label}</span>
        <span className="font-mono text-zinc-200">{valueText}</span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="studio-slider w-full"
      />
    </div>
  );
}

function calcDelayMs(bpm: number, div: DelayDivision): string {
  if (div === "off") return "Tắt";
  const mult = div === "1/4" ? 1 : div === "1/8" ? 0.5 : 0.75;
  return `${Math.round((60000 / Math.max(40, bpm)) * mult)} ms`;
}

export function VocalFxRack({
  state,
  telemetry,
  plugins,
  onPatch,
  onSelectPlugin,
}: Props) {
  const { auto_tune: at, space, tone } = state.config;
  const bpm = state.bpm_override ?? state.track?.bpm ?? 120;
  const pitch = telemetry.pitch;

  return (
    <div className="flex flex-col gap-3">
      {/* AUTO-TUNE MODULE */}
      <section className="space-y-3 rounded-2xl border border-zinc-800 bg-zinc-900/70 p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
            <Sparkles className="h-4 w-4 text-emerald-400" />
            <span>Auto-Tune (Chỉnh cao độ)</span>
          </div>
          <button
            onClick={() => onPatch({ auto_tune: { enabled: !at.enabled } })}
            className={`rounded-full px-3 py-0.5 text-[11px] font-bold transition ${
              at.enabled && !state.talk_mode
                ? "bg-emerald-500 text-zinc-950"
                : "bg-zinc-800 text-zinc-400"
            }`}
          >
            {state.talk_mode ? "BYPASS (TALK)" : at.enabled ? "ON" : "OFF"}
          </button>
        </div>

        {/* Live Pitch Gauge */}
        <div className="flex items-center justify-between rounded-xl bg-zinc-950 px-3 py-2 ring-1 ring-zinc-800">
          <div>
            <div className="text-[10px] text-zinc-500">Giọng vào</div>
            <div className="font-mono text-base font-bold text-zinc-200">
              {pitch.bypassed ? "--" : pitch.input_note}
            </div>
          </div>
          <div className="text-center">
            <div className="text-[10px] text-zinc-500">Độ lệch</div>
            <div className="font-mono text-xs text-amber-400">
              {pitch.bypassed || pitch.detected_hz === 0
                ? "0 cents"
                : `${pitch.cents_error > 0 ? "+" : ""}${pitch.cents_error} c`}
            </div>
          </div>
          <div className="text-right">
            <div className="text-[10px] text-zinc-500">Khớp nốt</div>
            <div className="font-mono text-base font-bold text-emerald-400">
              {pitch.bypassed ? "--" : pitch.target_note}
            </div>
          </div>
        </div>

        <div className="space-y-1">
          <label className="text-[11px] text-zinc-400">Engine xử lý</label>
          <select
            value={at.plugin_path ?? ""}
            onChange={(e) => onSelectPlugin(e.target.value || null)}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-amber-500 focus:outline-none"
          >
            <option value="">Built-in Low-Latency DSP (Mặc định)</option>
            {plugins.map((p) => (
              <option key={p.path} value={p.path}>
                [{p.format}] {p.name}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <KnobSlider
            label="Retune Speed"
            valueText={`${Math.round(at.retune_speed * 100)}%`}
            min={0}
            max={1}
            step={0.01}
            value={at.retune_speed}
            onChange={(v) => onPatch({ auto_tune: { retune_speed: v } })}
          />
          <KnobSlider
            label="Humanize (Tự nhiên)"
            valueText={`${Math.round(at.humanize * 100)}%`}
            min={0}
            max={1}
            step={0.01}
            value={at.humanize}
            onChange={(v) => onPatch({ auto_tune: { humanize: v } })}
          />
        </div>
      </section>

      {/* STUDIO SPACE (REVERB + BPM DELAY) */}
      <section className="space-y-3 rounded-2xl border border-zinc-800 bg-zinc-900/70 p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
            <Waves className="h-4 w-4 text-cyan-400" />
            <span>Âm vang Phòng Thu (Reverb & Delay BPM)</span>
          </div>
          <span className="font-mono text-[11px] text-cyan-300">
            {calcDelayMs(bpm, space.delay_division)}
          </span>
        </div>

        <div className="flex gap-1.5">
          {(["room", "plate", "hall"] as ReverbStyle[]).map((st) => (
            <button
              key={st}
              onClick={() => onPatch({ space: { reverb_style: st } })}
              className={`flex-1 rounded-lg py-1 text-xs font-semibold uppercase transition ${
                space.reverb_style === st
                  ? "bg-cyan-500 text-zinc-950"
                  : "bg-zinc-950 text-zinc-400 ring-1 ring-zinc-800 hover:text-zinc-200"
              }`}
            >
              {st}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-3">
          <KnobSlider
            label="Độ vang (Reverb)"
            valueText={`${Math.round(space.reverb_wet * 100)}%`}
            min={0}
            max={1}
            step={0.01}
            value={space.reverb_wet}
            onChange={(v) => onPatch({ space: { reverb_wet: v } })}
          />
          <KnobSlider
            label="Độ ngân (Decay)"
            valueText={`${Math.round(space.reverb_decay * 100)}%`}
            min={0.05}
            max={0.98}
            step={0.01}
            value={space.reverb_decay}
            onChange={(v) => onPatch({ space: { reverb_decay: v } })}
          />
        </div>

        <div className="flex items-center gap-1.5">
          <span className="text-[11px] text-zinc-400">Delay theo nhịp:</span>
          {(["off", "1/4", "1/8", "1/8d"] as DelayDivision[]).map((div) => (
            <button
              key={div}
              onClick={() => onPatch({ space: { delay_division: div } })}
              className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                space.delay_division === div
                  ? "bg-amber-500 text-zinc-950"
                  : "bg-zinc-950 text-zinc-400 ring-1 ring-zinc-800"
              }`}
            >
              {div === "off" ? "Tắt" : div}
            </button>
          ))}
        </div>

        {space.delay_division !== "off" && (
          <div className="grid grid-cols-2 gap-3">
            <KnobSlider
              label="Delay Mix"
              valueText={`${Math.round(space.delay_wet * 100)}%`}
              min={0}
              max={0.8}
              step={0.01}
              value={space.delay_wet}
              onChange={(v) => onPatch({ space: { delay_wet: v } })}
            />
            <KnobSlider
              label="Delay Repeat"
              valueText={`${Math.round(space.delay_feedback * 100)}%`}
              min={0}
              max={0.8}
              step={0.01}
              value={space.delay_feedback}
              onChange={(v) => onPatch({ space: { delay_feedback: v } })}
            />
          </div>
        )}
      </section>

      {/* TONE & PODCAST MODULE */}
      <section className="space-y-3 rounded-2xl border border-zinc-800 bg-zinc-900/70 p-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
            <AudioWaveform className="h-4 w-4 text-amber-400" />
            <span>Lọc tạp âm & Giọng nói</span>
          </div>
          <button
            onClick={() =>
              onPatch({
                tone: { voice_only_filter: !(tone.voice_only_filter ?? true) },
              })
            }
            title="Chỉ mở mic khi phát hiện giọng người (loại bỏ tiếng quạt, gõ phím, xe cộ, tạp âm)"
            className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold transition ${
              tone.voice_only_filter ?? true
                ? "bg-emerald-500 text-zinc-950"
                : "bg-zinc-800 text-zinc-400"
            }`}
          >
            {tone.voice_only_filter ?? true ? "Chỉ giọng nói: ON" : "Chỉ giọng nói: OFF"}
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <KnobSlider
            label="Độ nhạy Mic (Gain)"
            valueText={`${tone.input_gain_db > 0 ? "+" : ""}${tone.input_gain_db.toFixed(1)} dB`}
            min={-12}
            max={24}
            step={0.5}
            value={tone.input_gain_db}
            onChange={(v) => onPatch({ tone: { input_gain_db: v } })}
          />
          <KnobSlider
            label="Khử nhiễu nền (AI)"
            valueText={`${Math.round((tone.noise_reduction ?? 0.65) * 100)}%`}
            min={0}
            max={1}
            step={0.01}
            value={tone.noise_reduction ?? 0.65}
            onChange={(v) => onPatch({ tone: { noise_reduction: v } })}
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <KnobSlider
            label="Cắt ồn phòng (Gate)"
            valueText={`${Math.round(tone.gate_threshold_db)} dB`}
            min={-70}
            max={-10}
            step={1}
            value={tone.gate_threshold_db}
            onChange={(v) => onPatch({ tone: { gate_threshold_db: v } })}
          />
          <KnobSlider
            label="Nén & Đẩy giọng"
            valueText={`${Math.round(tone.compressor_amount * 100)}%`}
            min={0}
            max={1}
            step={0.01}
            value={tone.compressor_amount}
            onChange={(v) => onPatch({ tone: { compressor_amount: v } })}
          />
        </div>

        <div className="grid grid-cols-3 gap-2.5">
          <KnobSlider
            label="Bass (Ấm)"
            valueText={`${tone.eq_low_db > 0 ? "+" : ""}${tone.eq_low_db.toFixed(1)} dB`}
            min={-12}
            max={12}
            step={0.5}
            value={tone.eq_low_db}
            onChange={(v) => onPatch({ tone: { eq_low_db: v } })}
          />
          <KnobSlider
            label="Mid (Rõ)"
            valueText={`${tone.eq_mid_db > 0 ? "+" : ""}${tone.eq_mid_db.toFixed(1)} dB`}
            min={-12}
            max={12}
            step={0.5}
            value={tone.eq_mid_db}
            onChange={(v) => onPatch({ tone: { eq_mid_db: v } })}
          />
          <KnobSlider
            label="Treble (Sáng)"
            valueText={`${tone.eq_high_db > 0 ? "+" : ""}${tone.eq_high_db.toFixed(1)} dB`}
            min={-12}
            max={12}
            step={0.5}
            value={tone.eq_high_db}
            onChange={(v) => onPatch({ tone: { eq_high_db: v } })}
          />
        </div>
      </section>
    </div>
  );
}
