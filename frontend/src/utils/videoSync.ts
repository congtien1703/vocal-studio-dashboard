export const VIDEO_DRIFT_THRESHOLD_SEC = 0.15;
export const VIDEO_RESYNC_COOLDOWN_MS = 800;

export function shouldResyncVideo(
  backendClockSec: number,
  playerClockSec: number,
  lastResyncMs: number,
  nowMs: number
): boolean {
  if (nowMs - lastResyncMs < VIDEO_RESYNC_COOLDOWN_MS) {
    return false;
  }
  return Math.abs(backendClockSec - playerClockSec) > VIDEO_DRIFT_THRESHOLD_SEC;
}
