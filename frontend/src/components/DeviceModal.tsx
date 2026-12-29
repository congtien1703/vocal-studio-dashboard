import { useEffect, useState } from "react";
import { AlertTriangle, RefreshCw, X } from "lucide-react";
import type {
  AudioDevicesResponse,
  PluginInfo,
  RoutingStatus,
} from "../types/studio";

interface Props {
  open: boolean;
  routing: RoutingStatus;
  plugins: PluginInfo[];
  onClose: () => void;
  onSaved: () => void;
  onRescanPlugins: () => void;
}

export function DeviceModal({
  open,
  routing,
  plugins,
  onClose,
  onSaved,
  onRescanPlugins,
}: Props) {
  const [devices, setDevices] = useState<AudioDevicesResponse | null>(null);
  const [inputDev, setInputDev] = useState(routing.input_device ?? "");
  const [monitorDev, setMonitorDev] = useState(routing.monitor_device ?? "");
  const [streamDev, setStreamDev] = useState(routing.stream_device ?? "");
  const [blocksize, setBlocksize] = useState(routing.blocksize ?? 256);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setInputDev(routing.input_device ?? "");
    setMonitorDev(routing.monitor_device ?? "");
    setStreamDev(routing.stream_device ?? "");
    setBlocksize(routing.blocksize ?? 256);
    fetch("/api/devices")
      .then((r) => r.json())
      .then((d: AudioDevicesResponse) => setDevices(d))
      .catch(() => {});
  }, [open, routing]);

  if (!open) return null;

  const handleSave = async () => {
    setSaving(true);
    try {
      await fetch("/api/routing", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          input_device: inputDev || null,
          monitor_device: monitorDev || null,
          stream_device: streamDev || null,
          blocksize,
        }),
      });
      onSaved();
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-5 shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
          <h2 className="text-sm font-bold text-zinc-100">
            Cài đặt Thiết bị Âm thanh & Plugin macOS
          </h2>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-3 text-xs">
          <div>
            <label className="mb-1 block text-zinc-400">Micro đầu vào (Input)</label>
            <select
              value={inputDev}
              onChange={(e) => setInputDev(e.target.value)}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-zinc-100"
            >
              <option value="">Mặc định hệ thống</option>
              {devices?.inputs.map((d) => (
                <option key={d.index} value={d.name}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-zinc-400">
              Tai nghe kiểm âm (Monitor Output)
            </label>
            <select
              value={monitorDev}
              onChange={(e) => setMonitorDev(e.target.value)}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-zinc-100"
            >
              <option value="">Mặc định hệ thống</option>
              {devices?.outputs.map((d) => (
                <option key={d.index} value={d.name}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-zinc-400">
              Đầu ra Livestream (OBS / TikTok Live — BlackHole 2ch)
            </label>
            <select
              value={streamDev}
              onChange={(e) => setStreamDev(e.target.value)}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-zinc-100"
            >
              <option value="">Tắt đầu ra riêng</option>
              {devices?.outputs.map((d) => (
                <option key={d.index} value={d.name}>
                  {d.name}
                </option>
              ))}
            </select>
            {devices && !devices.blackhole_detected && (
              <p className="mt-1.5 flex items-start gap-1.5 rounded-lg bg-amber-500/10 p-2 text-[11px] text-amber-300">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>
                  Chưa thấy <code>BlackHole 2ch</code> trên máy. Cài bằng lệnh:{" "}
                  <code>brew install blackhole-2ch</code> rồi khởi động lại app để đưa
                  tiếng sạch sang OBS/TikTok Live.
                </span>
              </p>
            )}
          </div>

          <div>
            <label className="mb-1 block text-zinc-400">
              Buffer Size (Nhỏ hơn = Ít trễ hơn)
            </label>
            <select
              value={blocksize}
              onChange={(e) => setBlocksize(Number(e.target.value))}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-zinc-100"
            >
              <option value={128}>128 samples (~5–10ms — Siêu nhạy)</option>
              <option value={256}>256 samples (~12–18ms — Khuyên dùng)</option>
              <option value={512}>512 samples (~22–30ms — Ổn định tối đa)</option>
            </select>
          </div>

          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-zinc-200">
                Plugin Auto-Tune AU/VST3 đã quét ({plugins.length})
              </span>
              <button
                onClick={onRescanPlugins}
                className="flex items-center gap-1 rounded bg-zinc-800 px-2 py-1 text-[11px] text-zinc-300 hover:bg-zinc-700"
              >
                <RefreshCw className="h-3 w-3" />
                Quét lại
              </button>
            </div>
            <p className="mt-1 text-[11px] text-zinc-400">
              Hỗ trợ <strong>Auburn Sounds Graillon Free</strong> hoặc{" "}
              <strong>Melda MAutoPitch</strong> (cài vào{" "}
              <code>/Library/Audio/Plug-Ins/Components</code>).
            </p>
          </div>
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button
            onClick={onClose}
            className="rounded-lg bg-zinc-800 px-4 py-2 text-xs text-zinc-300 hover:bg-zinc-700"
          >
            Hủy
          </button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-bold text-zinc-950 hover:bg-amber-400 disabled:opacity-50"
          >
            {saving ? "Đang áp dụng..." : "Lưu & Khởi động luồng âm thanh"}
          </button>
        </div>
      </div>
    </div>
  );
}
