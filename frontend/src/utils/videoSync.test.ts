import { describe, it, expect } from "vitest";
import { shouldResyncVideo } from "./videoSync";

describe("shouldResyncVideo", () => {
  it("ignores small drift under 150ms", () => {
    expect(shouldResyncVideo(10.1, 10.0, 0, 2000)).toBe(false);
  });

  it("resyncs when drift exceeds 150ms and cooldown passed", () => {
    expect(shouldResyncVideo(10.3, 10.0, 0, 2000)).toBe(true);
  });

  it("throttles resync within 800ms cooldown to prevent seek-loop stutter", () => {
    expect(shouldResyncVideo(10.5, 10.0, 1500, 2000)).toBe(false);
  });
});
