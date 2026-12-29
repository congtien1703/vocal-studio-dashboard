import { useCallback, useEffect, useState } from "react";
import { TopBar } from "./components/TopBar";
import { YouTubeDeck } from "./components/YouTubeDeck";
import { MixerConsole } from "./components/MixerConsole";
import { VocalFxRack } from "./components/VocalFxRack";
import { DeviceModal } from "./components/DeviceModal";
import { RecordingsDrawer } from "./components/RecordingsDrawer";
import { useStudioSocket } from "./hooks/useStudioSocket";
import type { ModeName, PluginInfo, StudioState } from "./types/studio";

export default function App() {
  const { state, setState, telemetry, connected, refreshState, sendPatch } =
    useStudioSocket();
  const [plugins, setPlugins] = useState<PluginInfo[]>([]);
  const [devicesOpen, setDevicesOpen] = useState(false);
  const [recordingsOpen, setRecordingsOpen] = useState(false);

  const loadPlugins = useCallback(async () => {
    const res = await fetch("/api/plugins");
    if (res.ok) {
      const data = await res.json();
      setPlugins(data.plugins || []);
    }
  }, []);

  useEffect(() => {
    loadPlugins().catch(() => {});
  }, [loadPlugins]);

  const handleModeChange = async (mode: ModeName) => {
    const res = await fetch(`/api/mode/${mode}`, { method: "POST" });
    if (res.ok) setState((await res.json()) as StudioState);
  };

  const handleResetMode = async () => {
    if (!state) return;
    const res = await fetch(`/api/mode/${state.active_mode}/reset`, {
      method: "POST",
    });
    if (res.ok) setState((await res.json()) as StudioState);
  };

  const handleToggleTalk = useCallback(() => {
    if (!state) return;
    sendPatch({ talk_mode: !state.talk_mode });
  }, [state, sendPatch]);

  const handleToggleRecord = useCallback(async () => {
    if (telemetry.is_recording) {
      await fetch("/api/record/stop", { method: "POST" });
      setRecordingsOpen(true);
    } else {
      await fetch("/api/record/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ export_mp3: false }),
      });
    }
  }, [telemetry.is_recording]);

  const handleSelectPlugin = async (plugin_path: string | null) => {
    const res = await fetch("/api/plugin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plugin_path }),
    });
    if (res.ok) setState((await res.json()) as StudioState);
  };

  // Global keyboard shortcuts (disabled while typing in inputs)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "Space") {
        e.preventDefault();
        fetch(`/api/transport/${telemetry.is_playing ? "pause" : "play"}`, {
          method: "POST",
        }).catch(() => {});
      } else if (e.key.toLowerCase() === "t") {
        e.preventDefault();
        handleToggleTalk();
      } else if (e.key.toLowerCase() === "r") {
        e.preventDefault();
        handleToggleRecord().catch(() => {});
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [telemetry.is_playing, handleToggleTalk, handleToggleRecord]);

  if (!state) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-zinc-950 text-sm text-zinc-400">
        Đang khởi động Vocal Studio Console...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <TopBar
        state={state}
        telemetry={telemetry}
        connected={connected}
        onModeChange={handleModeChange}
        onResetMode={handleResetMode}
        onToggleTalk={handleToggleTalk}
        onToggleMuteMicMonitor={() =>
          sendPatch({
            mixer: {
              mute_mic_in_monitor: !state.config.mixer.mute_mic_in_monitor,
            },
          })
        }
        onToggleRecordSource={() =>
          sendPatch({
            mixer: {
              record_source:
                (state.config.mixer.record_source ?? "vocal_only") === "vocal_only"
                  ? "master_mix"
                  : "vocal_only",
            },
          })
        }
        onToggleRecord={handleToggleRecord}
        onOpenDevices={() => setDevicesOpen(true)}
        onOpenRecordings={() => setRecordingsOpen(true)}
      />

      {state.routing.warning && (
        <div className="border-b border-amber-500/30 bg-amber-500/10 px-5 py-2 text-xs text-amber-200">
          {state.routing.warning}
        </div>
      )}

      <main className="mx-auto grid max-w-[1440px] grid-cols-1 gap-4 p-4 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <YouTubeDeck
            state={state}
            telemetry={telemetry}
            onTrackLoaded={setState}
            onPatch={sendPatch}
          />
        </div>

        <div className="lg:col-span-3">
          <MixerConsole
            mixer={state.config.mixer}
            telemetry={telemetry}
            onPatchMixer={(patch) => sendPatch({ mixer: patch })}
          />
        </div>

        <div className="lg:col-span-4">
          <VocalFxRack
            state={state}
            telemetry={telemetry}
            plugins={plugins}
            onPatch={sendPatch}
            onSelectPlugin={handleSelectPlugin}
          />
        </div>
      </main>

      <DeviceModal
        open={devicesOpen}
        routing={state.routing}
        plugins={plugins}
        onClose={() => setDevicesOpen(false)}
        onSaved={() => refreshState().catch(() => {})}
        onRescanPlugins={() => loadPlugins().catch(() => {})}
      />

      <RecordingsDrawer
        open={recordingsOpen}
        onClose={() => setRecordingsOpen(false)}
      />
    </div>
  );
}
