export const VIDEO_DRIFT_THRESHOLD_SEC = 0.25;
export const VIDEO_RESYNC_COOLDOWN_MS = 1500;

export function shouldResyncVideo(
  backendClockSec: number,
  playerClockSec: number,
  lastResyncMs: number,
  nowMs: number,
  playerState: number = 1
): boolean {
  // Only resync when YouTube IFrame is actively playing (YT.PlayerState.PLAYING === 1)
  if (playerState !== 1) {
    return false;
  }
  if (nowMs - lastResyncMs < VIDEO_RESYNC_COOLDOWN_MS) {
    return false;
  }
  return Math.abs(backendClockSec - playerClockSec) > VIDEO_DRIFT_THRESHOLD_SEC;
}
