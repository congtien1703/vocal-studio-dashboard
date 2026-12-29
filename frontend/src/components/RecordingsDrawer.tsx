import { useEffect, useState } from "react";
import { Download, Trash2, X } from "lucide-react";
import type { RecordingMeta } from "../types/studio";

interface Props {
  open: boolean;
  onClose: () => void;
}

export function RecordingsDrawer({ open, onClose }: Props) {
  const [items, setItems] = useState<RecordingMeta[]>([]);

  const load = async () => {
    const res = await fetch("/api/recordings");
    if (res.ok) {
      const data = await res.json();
      setItems(data.recordings || []);
    }
  };

  useEffect(() => {
    if (open) load().catch(() => {});
  }, [open]);

  if (!open) return null;

  const remove = async (filename: string) => {
    await fetch(`/api/recordings/${encodeURIComponent(filename)}`, {
      method: "DELETE",
    });
    await load();
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-md flex-col border-l border-zinc-800 bg-zinc-900 p-5 shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
          <h2 className="text-sm font-bold text-zinc-100">
            Bản thu âm đã lưu ({items.length})
          </h2>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 flex-1 space-y-2.5 overflow-y-auto">
          {items.length === 0 ? (
            <p className="py-10 text-center text-xs text-zinc-500">
              Chưa có bản thu âm nào. Nhấn nút Thu âm (hoặc phím R) để bắt đầu.
            </p>
          ) : (
            items.map((item) => (
              <div
                key={item.filename}
                className="space-y-2 rounded-xl border border-zinc-800 bg-zinc-950 p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-zinc-100">
                      {item.filename}
                    </p>
                    <p className="text-[11px] text-zinc-500">
                      {item.duration_sec}s · {(item.size_bytes / 1024 / 1024).toFixed(2)} MB
                    </p>
                  </div>
                  <div className="flex items-center gap-1">
                    <a
                      href={`/api/recordings/${encodeURIComponent(item.filename)}`}
                      download={item.filename}
                      className="rounded-lg bg-zinc-800 p-1.5 text-zinc-300 hover:bg-zinc-700"
                      title="Tải xuống"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </a>
                    <button
                      onClick={() => remove(item.filename)}
                      className="rounded-lg bg-zinc-800 p-1.5 text-zinc-400 hover:bg-rose-600/20 hover:text-rose-400"
                      title="Xóa"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <audio
                  controls
                  src={`/api/recordings/${encodeURIComponent(item.filename)}`}
                  className="h-8 w-full"
                />
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
