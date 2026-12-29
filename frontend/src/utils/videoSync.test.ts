import { describe, it, expect } from "vitest";
import { shouldResyncVideo } from "./videoSync";

describe("shouldResyncVideo", () => {
  it("ignores small drift under 250ms", () => {
    expect(shouldResyncVideo(10.2, 10.0, 0, 2000, 1)).toBe(false);
  });

  it("resyncs when drift exceeds 250ms, player is playing, and cooldown passed", () => {
    expect(shouldResyncVideo(10.35, 10.0, 0, 2000, 1)).toBe(true);
  });

  it("throttles resync within 1500ms cooldown to prevent seek-loop stutter", () => {
    expect(shouldResyncVideo(10.6, 10.0, 1000, 2000, 1)).toBe(false);
  });

  it("skips resync while YouTube player is buffering or unstarted", () => {
    expect(shouldResyncVideo(10.8, 10.0, 0, 5000, 3)).toBe(false);
    expect(shouldResyncVideo(10.8, 10.0, 0, 5000, -1)).toBe(false);
  });
});
