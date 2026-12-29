import { useCallback, useEffect, useRef, useState } from "react";
import type { StudioState, TelemetryFrame } from "../types/studio";

const DEFAULT_TELEMETRY: TelemetryFrame = {
  vocal_vu: 0,
  music_vu: 0,
  master_vu: 0,
  pitch: {
    detected_hz: 0,
    target_hz: 0,
    input_note: "--",
    target_note: "--",
    cents_error: 0,
    bypassed: true,
  },
  is_playing: false,
  clock_sec: 0,
  duration_sec: 0,
  is_recording: false,
  record_sec: 0,
  talk_mode: false,
};

function deepMerge<T extends Record<string, unknown>>(base: T, patch: Record<string, unknown>): T {
  const out: Record<string, unknown> = { ...base };
  for (const [k, v] of Object.entries(patch)) {
    if (v && typeof v === "object" && !Array.isArray(v) && out[k] && typeof out[k] === "object") {
      out[k] = deepMerge(out[k] as Record<string, unknown>, v as Record<string, unknown>);
    } else {
      out[k] = v;
    }
  }
  return out as T;
}

export function useStudioSocket() {
  const [state, setState] = useState<StudioState | null>(null);
  const [telemetry, setTelemetry] = useState<TelemetryFrame>(DEFAULT_TELEMETRY);
  const [connected, setConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);

  const refreshState = useCallback(async () => {
    const res = await fetch("/api/state");
    if (res.ok) {
      const data: StudioState = await res.json();
      setState(data);
    }
  }, []);

  useEffect(() => {
    refreshState().catch(() => {});

    let closed = false;
    let retryTimer: number | undefined;

    const connect = () => {
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${window.location.host}/ws/studio`);
      wsRef.current = ws;

      ws.onopen = () => {
        setConnected(true);
        refreshState().catch(() => {});
      };

      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "telemetry") {
            setTelemetry(msg.payload as TelemetryFrame);
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        setConnected(false);
        if (!closed) {
          retryTimer = window.setTimeout(connect, 1500);
        }
      };
    };

    connect();
    return () => {
      closed = true;
      if (retryTimer) window.clearTimeout(retryTimer);
      wsRef.current?.close();
    };
  }, [refreshState]);

  const sendPatch = useCallback((patch: Record<string, unknown>) => {
    setState((prev) => {
      if (!prev) return prev;
      const next = { ...prev };
      if ("talk_mode" in patch && typeof patch.talk_mode === "boolean") {
        next.talk_mode = patch.talk_mode;
      }
      if ("bpm" in patch && typeof patch.bpm === "number") {
        next.bpm_override = patch.bpm;
      }
      const configPatch: Record<string, unknown> = {};
      for (const k of ["auto_tune", "space", "tone", "mixer"]) {
        if (k in patch) configPatch[k] = patch[k];
      }
      if (Object.keys(configPatch).length > 0) {
        next.config = deepMerge(
          prev.config as unknown as Record<string, unknown>,
          configPatch
        ) as unknown as StudioState["config"];
      }
      return next;
    });

    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "patch", payload: patch }));
    } else {
      fetch("/api/params", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      }).catch(() => {});
    }
  }, []);

  return { state, setState, telemetry, connected, refreshState, sendPatch };
}
