# Vocal Studio Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local macOS Studio Vocal Dashboard (React/Vite UI + Python Real-Time CoreAudio Engine) supporting live singing with Key-locked Auto-Tune and BPM-synced studio Reverb/Delay, synced YouTube Karaoke video playback with BPM/Key auto-detection and optional Vocal Remover, independent Livestream (`BlackHole 2ch`) and Monitor routing, and local WAV/MP3 recording.

**Architecture:** A local FastAPI + WebSocket backend runs a real-time duplex CoreAudio stream (`sounddevice`, 48 kHz, 128–256 samples) with a lock-free vocal DSP chain (`pedalboard` + macOS AU/VST plugin support + built-in pitch shifter fallback), independent Monitor and Stream summing buses, and background workers for `yt-dlp` YouTube search/download, `librosa` BPM/Key analysis, optional vocal separation, and WAV/MP3 recording. A dark studio console built in React + Vite + TypeScript communicates over REST and a 30fps telemetry WebSocket, embedding a muted YouTube IFrame synced to the backend's authoritative audio clock.

**Tech Stack:** Python 3.12 (`/usr/local/bin/python3.12`), FastAPI, Uvicorn, Pydantic v2, `sounddevice`, `pedalboard`, `numpy`, `scipy`, `librosa`, `yt-dlp`, `ffmpeg`, `pytest`, React 19, Vite, TypeScript, Tailwind CSS, Vitest.

**Spec:** `/Users/tiennguyen/.gemini/antigravity/scratch/vocal-studio-dashboard/docs/superpowers/specs/2026-12-29-vocal-studio-dashboard-design.md`

## Global Constraints

- Target platform: macOS local execution inside `/Users/tiennguyen/.gemini/antigravity/scratch/vocal-studio-dashboard`.
- Python environment: Use `/usr/local/bin/python3.12` virtualenv (`backend/.venv`) to ensure prebuilt macOS binary wheels for `pedalboard`, `librosa`, `sounddevice`, `numpy`, and `scipy`.
- Real-time thread safety: The CoreAudio callback must perform zero network I/O, zero disk I/O, and zero blocking locks; all downloads, analysis, vocal separation, and file writes run on background workers.
- Monitoring latency target: Keep vocal processing latency under 30ms (48 kHz, 128–256 sample blocksize).
- Dual-bus isolation: `Monitor Bus` (Monitor-only Solo, `mute_mic_in_monitor`) must never alter or cut the `Stream Bus` (`BlackHole 2ch`).
- 3 fixed modes in v1 (`hat_live`, `livestream`, `podcast`) with auto-saved user tweaks and Reset-to-Default (no custom preset CRUD).

## Review Focus

1. **YouTube URL variants & bad inputs** (`youtu.be/`, `youtube.com/shorts/`, playlist URLs, invalid URLs, empty search): Must extract the 11-char video ID cleanly or return HTTP 400 with a clear error message without disturbing audio playback. *(Pinned in Task 3)*
2. **Missing/uninstalled audio devices** (`BlackHole 2ch` not installed or `AKG Ara` unplugged): Engine must initialize gracefully with `stream_device=None` and report device availability rather than crashing. *(Pinned in Task 5)*
3. **YouTube IFrame drift vs backend clock**: Frontend must only call `seekTo()` when drift exceeds 150ms and throttle resyncs to avoid seek-loop stuttering. *(Pinned in Task 7)*
4. **Live `Talk / Sing` toggle and mode switching**: Switching `talk_mode` or presets mid-stream must never produce NaN/Inf values or stop an active recording. *(Pinned in Task 4 & Task 5)*
5. **Vocal Remover unavailable or double-triggered**: Requesting vocal separation when `demucs` is not installed must return an actionable status (`unavailable`), and duplicate requests for the same video ID must deduplicate cleanly. *(Pinned in Task 3)*

---

## File Structure Map

```text
vocal-studio-dashboard/
├── .gitignore
├── setup.sh
├── start.sh
├── README.md
├── docs/superpowers/
│   ├── specs/2026-12-29-vocal-studio-dashboard-design.md
│   └── plans/2026-12-29-vocal-studio-dashboard.md
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── models.py            # Pydantic state, FX, mixer, routing, telemetry schemas
│   │   ├── presets.py           # 3 built-in modes (hat_live, livestream, podcast) + JSON store
│   │   ├── music_theory.py      # Key/Scale quantization (Hz <-> MIDI/Note) + BPM delay ms
│   │   ├── youtube_service.py   # yt-dlp search, URL parsing, cached WAV download, vocal remover
│   │   ├── analyzer_service.py  # librosa BPM + Krumhansl-Schmuckler Key/Scale detection
│   │   ├── plugin_scanner.py    # macOS AU/VST3 discovery + pedalboard plugin loader
│   │   ├── dsp_chain.py         # Real-time vocal DSP (Gate, Auto-Tune/Plugin, EQ, Comp, Reverb/Delay)
│   │   ├── recorder.py          # Non-blocking queue WAV writer + ffmpeg MP3 export
│   │   ├── audio_engine.py      # CoreAudio duplex stream, dual-bus mixer, track player, telemetry
│   │   └── main.py              # FastAPI REST endpoints + /ws/studio WebSocket
│   └── tests/
│       ├── test_presets.py
│       ├── test_music_theory.py
│       ├── test_youtube_analyzer.py
│       ├── test_dsp_chain.py
│       ├── test_audio_engine.py
│       └── test_api.py
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── tsconfig.json
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── index.css
        ├── types/studio.ts
        ├── utils/videoSync.ts
        ├── utils/videoSync.test.ts
        ├── hooks/useStudioSocket.ts
        └── components/
            ├── TopBar.tsx
            ├── YouTubeDeck.tsx
            ├── MixerConsole.tsx
            ├── VocalFxRack.tsx
            ├── DeviceModal.tsx
            └── RecordingsDrawer.tsx
```

---

### Task 1: Project Scaffolding, Python 3.12 Venv & Preset State Store

**Files:**
- Create: `.gitignore`
- Create: `backend/requirements.txt`
- Create: `backend/app/__init__.py`
- Create: `backend/app/models.py`
- Create: `backend/app/presets.py`
- Test: `backend/tests/test_presets.py`

**Interfaces:**
- Produces:
  - `ModeName = Literal["hat_live", "livestream", "podcast"]`
  - `ScaleType = Literal["major", "minor"]`
  - `DelayDivision = Literal["off", "1/4", "1/8", "1/8d"]`
  - `ReverbStyle = Literal["room", "hall", "plate"]`
  - `AutoTuneParams`, `SpaceParams`, `ToneParams`, `MixerParams`, `RoutingParams`, `TrackInfo`, `StudioState`, `TelemetryFrame` in `backend/app/models.py`
  - `PresetStore(path: Path)` with `.get_mode(mode: ModeName) -> ModeConfig`, `.update_mode(mode: ModeName, patch: dict) -> ModeConfig`, `.reset_mode(mode: ModeName) -> ModeConfig`, `.list_defaults() -> dict[ModeName, ModeConfig]` in `backend/app/presets.py`

- [ ] **Step 1: Initialize git repo, `.gitignore`, `backend/requirements.txt`, and Python 3.12 virtualenv**

Create `.gitignore` excluding `backend/.venv/`, `backend/cache/`, `backend/recordings/`, `backend/data/`, `frontend/node_modules/`, `frontend/dist/`, `__pycache__/`, `.DS_Store`.
Create `backend/requirements.txt` pinning `fastapi`, `uvicorn[standard]`, `pydantic>=2.7`, `numpy`, `scipy`, `sounddevice`, `soundfile`, `pedalboard`, `librosa`, `pytest`, `httpx`.
Run:
```bash
cd /Users/tiennguyen/.gemini/antigravity/scratch/vocal-studio-dashboard && git init && /usr/local/bin/python3.12 -m venv backend/.venv && backend/.venv/bin/pip install -q -r backend/requirements.txt
```
Expected: Exit 0 and `backend/.venv/bin/python -c "import fastapi, sounddevice, pedalboard, librosa"` succeeds.

- [ ] **Step 2: Write failing tests for models and `PresetStore` in `backend/tests/test_presets.py`**

```python
from pathlib import Path
from app.presets import PresetStore

def test_default_modes_have_expected_fx_flags(tmp_path: Path):
    store = PresetStore(tmp_path / "presets.json")
    hat = store.get_mode("hat_live")
    live = store.get_mode("livestream")
    pod = store.get_mode("podcast")
    assert hat.auto_tune.enabled is True
    assert hat.space.reverb_wet > 0
    assert live.auto_tune.enabled is True
    assert pod.auto_tune.enabled is False
    assert pod.space.reverb_wet == 0.0
    assert pod.space.delay_division == "off"

def test_update_persists_and_reset_restores_default(tmp_path: Path):
    p = tmp_path / "presets.json"
    store = PresetStore(p)
    updated = store.update_mode("hat_live", {"space": {"reverb_wet": 0.65}})
    assert updated.space.reverb_wet == 0.65
    reloaded = PresetStore(p)
    assert reloaded.get_mode("hat_live").space.reverb_wet == 0.65
    reset = reloaded.reset_mode("hat_live")
    assert reset.space.reverb_wet != 0.65
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && .venv/bin/pytest tests/test_presets.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app'`

- [ ] **Step 4: Implement `backend/app/models.py` and `backend/app/presets.py`**

Define Pydantic v2 models with sensible studio bounds (`ge`/`le` validation on gains, wet/dry `0.0..1.0`, EQ `-12..12 dB`, `retune_speed 0.0..1.0`, `humanize 0.0..1.0`, `bpm 40.0..240.0`, `mute_mic_in_monitor: bool = False`, `solo_channel: Literal["none", "vocal", "music"] = "none"`, `talk_mode: bool = False`, `plugin_path: str | None = None`).
Implement `PresetStore` persisting overrides atomically to JSON with deep-merge update and reset to hardcoded defaults.

- [ ] **Step 5: Run tests to verify pass**

Run: `cd backend && .venv/bin/pytest tests/test_presets.py -v`
Expected: 2 passed.

- [ ] **Step 6: Commit**

```bash
git add .gitignore backend/requirements.txt backend/app/__init__.py backend/app/models.py backend/app/presets.py backend/tests/test_presets.py docs/superpowers/
git commit -m "feat: scaffold studio backend models and 3-mode preset store"
```

---

### Task 2: Music Theory, Scale Quantizer & BPM Delay Calculator

**Files:**
- Create: `backend/app/music_theory.py`
- Test: `backend/tests/test_music_theory.py`

**Interfaces:**
- Consumes: `ScaleType`, `DelayDivision` from `app.models`
- Produces:
  - `NOTE_NAMES: tuple[str, ...]` (`("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")`)
  - `hz_to_midi(freq_hz: float) -> float`
  - `midi_to_hz(midi_note: float) -> float`
  - `midi_to_note_name(midi_note: int) -> str`
  - `quantize_pitch_to_scale(freq_hz: float, key: str, scale: ScaleType) -> QuantizedPitch` (dataclass with `input_hz`, `target_hz`, `input_note`, `target_note`, `semitone_shift`, `cents_error`)
  - `bpm_to_delay_ms(bpm: float, division: DelayDivision) -> float`

- [ ] **Step 1: Write failing tests in `backend/tests/test_music_theory.py`**

```python
import pytest
from app.music_theory import bpm_to_delay_ms, quantize_pitch_to_scale

def test_quantize_snaps_off_key_note_into_c_major():
    # C#4 (~277.18 Hz) is outside C major; nearest scale notes are C4 (261.63) or D4 (293.66)
    q = quantize_pitch_to_scale(274.0, "C", "major")
    assert q.target_note == "C4"
    assert abs(q.target_hz - 261.63) < 0.1
    assert q.semitone_shift < 0

def test_quantize_keeps_in_scale_note_stable():
    q = quantize_pitch_to_scale(440.0, "A", "minor")
    assert q.target_note == "A4"
    assert abs(q.semitone_shift) < 0.01

def test_bpm_to_delay_ms_divisions():
    assert bpm_to_delay_ms(120.0, "off") == 0.0
    assert bpm_to_delay_ms(120.0, "1/4") == pytest.approx(500.0)
    assert bpm_to_delay_ms(120.0, "1/8") == pytest.approx(250.0)
    assert bpm_to_delay_ms(120.0, "1/8d") == pytest.approx(375.0)
```

- [ ] **Step 2: Run test to verify failure**

Run: `cd backend && .venv/bin/pytest tests/test_music_theory.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `backend/app/music_theory.py`**

Use standard major intervals `[0, 2, 4, 5, 7, 9, 11]` and natural minor intervals `[0, 2, 3, 5, 7, 8, 10]`. Clamp `bpm_to_delay_ms` to `[20.0, 2000.0]` ms when active so extreme BPM values never blow delay buffers.

- [ ] **Step 4: Run tests to verify pass**

Run: `cd backend && .venv/bin/pytest tests/test_music_theory.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/music_theory.py backend/tests/test_music_theory.py
git commit -m "feat: add scale pitch quantizer and BPM delay sync utilities"
```

---

### Task 3: YouTube Service, BPM/Key Analyzer & Optional Vocal Remover

**Files:**
- Create: `backend/app/analyzer_service.py`
- Create: `backend/app/youtube_service.py`
- Test: `backend/tests/test_youtube_analyzer.py`

**Interfaces:**
- Consumes: `TrackInfo`, `ScaleType` from `app.models`; `NOTE_NAMES` from `app.music_theory`
- Produces:
  - `analyze_audio_file(wav_path: Path) -> AnalysisResult` (`bpm: float`, `key: str`, `scale: ScaleType`, `duration_sec: float`) in `backend/app/analyzer_service.py`
  - `extract_video_id(url_or_id: str) -> str` (raises `ValueError` on invalid URLs; handles `youtube.com/watch?v=`, `youtu.be/`, `youtube.com/shorts/`, and strips playlist query params)
  - `YouTubeService(cache_dir: Path)` with:
    - `search(query: str, limit: int = 8) -> list[SearchResult]`
    - `load_track(url_or_id: str) -> TrackInfo` (downloads to `cache/tracks/<id>/original.wav` 48kHz stereo via `yt-dlp` + `ffmpeg`, runs/loads cached `meta.json` analysis)
    - `start_vocal_separation(video_id: str) -> SeparationStatus` (`"ready" | "processing" | "unavailable"`, deduplicates concurrent requests per video ID)
    - `get_audio_path(video_id: str, mode: Literal["original", "beat"]) -> Path`

- [ ] **Step 1: Write failing tests in `backend/tests/test_youtube_analyzer.py` (including Review Focus #1 and #5)**

```python
import numpy as np
import pytest
import soundfile as sf
from pathlib import Path
from app.analyzer_service import analyze_audio_file
from app.youtube_service import YouTubeService, extract_video_id

@pytest.mark.parametrize("url,expected", [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RD123", "dQw4w9WgXcQ"),
    ("https://youtu.be/dQw4w9WgXcQ?t=15", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
])
def test_extract_video_id_variants(url: str, expected: str):
    assert extract_video_id(url) == expected

def test_extract_video_id_rejects_invalid_url():
    with pytest.raises(ValueError):
        extract_video_id("https://example.com/not-youtube")

def test_analyze_detects_key_from_synthetic_chord(tmp_path: Path):
    sr = 22050
    t = np.linspace(0, 4.0, sr * 4, endpoint=False)
    # C major triad (C4, E4, G4) with 120 BPM amplitude pulses
    chord = (np.sin(2*np.pi*261.63*t) + np.sin(2*np.pi*329.63*t) + np.sin(2*np.pi*392.00*t)) / 3.0
    env = 0.5 + 0.5 * (np.sin(2*np.pi*2.0*t) > 0)
    wav = tmp_path / "c_major.wav"
    sf.write(wav, chord * env, sr)
    res = analyze_audio_file(wav)
    assert res.key == "C"
    assert res.scale == "major"
    assert 60.0 <= res.bpm <= 180.0

def test_vocal_separation_reports_unavailable_when_demucs_missing(tmp_path: Path, monkeypatch):
    svc = YouTubeService(tmp_path)
    monkeypatch.setattr("shutil.which", lambda cmd: None if cmd == "demucs" else f"/usr/bin/{cmd}")
    status = svc.start_vocal_separation("dQw4w9WgXcQ")
    assert status.status == "unavailable"
```

- [ ] **Step 2: Run tests to verify failure**

Run: `cd backend && .venv/bin/pytest tests/test_youtube_analyzer.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `backend/app/analyzer_service.py` and `backend/app/youtube_service.py`**

In `analyzer_service.py`: load mono audio via `librosa.load`, compute tempo via `librosa.beat.beat_track`, compute `chroma_cqt` mean vector, correlate against Krumhansl-Schmuckler major and minor key profiles across all 12 rotations to pick `(key, scale)`.
In `youtube_service.py`: use regex for YouTube ID extraction (`[A-Za-z0-9_-]{11}`), `subprocess.run` with `yt-dlp --dump-json --flat-playlist ytsearch{limit}:{query}` for search, `yt-dlp` + `ffmpeg -ar 48000 -ac 2` for cached WAV download, and a thread-safe `set[str]` of in-flight separation jobs for `demucs --two-stems=vocals` with `unavailable` status if `shutil.which("demucs")` is `None`.

- [ ] **Step 4: Run tests to verify pass**

Run: `cd backend && .venv/bin/pytest tests/test_youtube_analyzer.py -v`
Expected: All passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/analyzer_service.py backend/app/youtube_service.py backend/tests/test_youtube_analyzer.py
git commit -m "feat: add YouTube search/cache, BPM+Key analyzer, and optional vocal remover"
```

---

### Task 4: Vocal DSP Chain & macOS AU/VST3 Plugin Loader

**Files:**
- Create: `backend/app/plugin_scanner.py`
- Create: `backend/app/dsp_chain.py`
- Test: `backend/tests/test_dsp_chain.py`

**Interfaces:**
- Consumes: `ModeConfig`, `PitchTelemetry` from `app.models`; `quantize_pitch_to_scale`, `bpm_to_delay_ms` from `app.music_theory`
- Produces:
  - `PluginInfo(name: str, path: str, format: Literal["AU", "VST3"])`
  - `scan_macos_plugins() -> list[PluginInfo]` and `load_audio_plugin(path: str)` in `backend/app/plugin_scanner.py`
  - `VocalDspChain(sample_rate: int = 48000)` in `backend/app/dsp_chain.py` with:
    - `update_config(config: ModeConfig, bpm: float, talk_mode: bool = False) -> None`
    - `set_plugin(plugin_path: str | None) -> bool`
    - `process_block(mono_in: np.ndarray) -> tuple[np.ndarray, PitchTelemetry]` (returns stereo `(N, 2)` float32 + pitch telemetry)

- [ ] **Step 1: Write failing tests in `backend/tests/test_dsp_chain.py` (including Review Focus #4)**

```python
import time
import numpy as np
from app.presets import default_mode_config
from app.dsp_chain import VocalDspChain

def test_dsp_chain_processes_block_fast_and_finite():
    chain = VocalDspChain(sample_rate=48000)
    chain.update_config(default_mode_config("hat_live"), bpm=120.0, talk_mode=False)
    t = np.arange(256, dtype=np.float32) / 48000.0
    sig = 0.25 * np.sin(2 * np.pi * 274.0 * t).astype(np.float32)
    t0 = time.perf_counter()
    out, pitch = chain.process_block(sig)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert out.shape == (256, 2)
    assert np.all(np.isfinite(out))
    assert elapsed_ms < 15.0

def test_talk_mode_bypasses_reverb_and_autotune_without_nans():
    chain = VocalDspChain(sample_rate=48000)
    cfg = default_mode_config("livestream")
    chain.update_config(cfg, bpm=120.0, talk_mode=True)
    sig = 0.2 * np.sin(2 * np.pi * 220.0 * np.arange(512, dtype=np.float32) / 48000.0)
    out, pitch = chain.process_block(sig)
    assert out.shape == (512, 2)
    assert np.all(np.isfinite(out))
    assert pitch.bypassed is True
```

- [ ] **Step 2: Run tests to verify failure**

Run: `cd backend && .venv/bin/pytest tests/test_dsp_chain.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `backend/app/plugin_scanner.py` and `backend/app/dsp_chain.py`**

In `plugin_scanner.py`: scan `/Library/Audio/Plug-Ins/{Components,VST3}` and `~/Library/Audio/Plug-Ins/{Components,VST3}` for `.component` and `.vst3` bundles; wrap `pedalboard.load_plugin(path)` with exception safety so broken/incompatible plugins never crash the engine.
In `dsp_chain.py`:
- Build persistent `pedalboard` effect instances (`Gain`, `HighpassFilter`, `NoiseGate`, `LowShelfFilter`, `PeakFilter`, `HighShelfFilter`, `Compressor`, `Delay`, `Reverb`) updated in-place (never re-instantiating inside `process_block`) for click-free parameter changes.
- Implement lightweight autocorrelation/YIN pitch tracker on a rolling 1024-sample mono ring buffer (gives ~21ms window, low CPU), compute smoothed semitone shift via `quantize_pitch_to_scale` weighted by `retune_speed`, apply AU/VST plugin if loaded, otherwise apply built-in fractional-delay / `pedalboard.PitchShift` mixed via `humanize` wet/dry.
- When `talk_mode=True`, smoothly ramp Auto-Tune and Reverb/Delay wet send to 0 while keeping Noise Gate, EQ, and Compressor active.

- [ ] **Step 4: Run tests to verify pass**

Run: `cd backend && .venv/bin/pytest tests/test_dsp_chain.py -v`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/plugin_scanner.py backend/app/dsp_chain.py backend/tests/test_dsp_chain.py
git commit -m "feat: add real-time vocal DSP chain and macOS AU/VST3 plugin loader"
```

---

### Task 5: Dual-Bus Real-Time Audio Engine, Track Player & Non-Blocking Recorder

**Files:**
- Create: `backend/app/recorder.py`
- Create: `backend/app/audio_engine.py`
- Test: `backend/tests/test_audio_engine.py`

**Interfaces:**
- Consumes: `MixerParams`, `RoutingParams`, `TelemetryFrame` from `app.models`; `VocalDspChain` from `app.dsp_chain`
- Produces:
  - `AsyncAudioRecorder(recordings_dir: Path, sample_rate: int = 48000)` in `backend/app/recorder.py` with `start(export_mp3: bool = False) -> Path`, `push_block(stereo: np.ndarray) -> None` (non-blocking `queue.SimpleQueue`), `stop() -> RecordingMeta`, `list_recordings() -> list[RecordingMeta]`
  - `StudioAudioEngine(presets: PresetStore, recordings_dir: Path)` in `backend/app/audio_engine.py` with:
    - `list_devices() -> AudioDevicesResponse`
    - `start_streams(routing: RoutingParams) -> RoutingStatus`
    - `stop_streams() -> None`
    - `load_pcm(wav_path: Path) -> float` (loads stereo 48kHz PCM into memory buffer for zero-disk-I/O playback)
    - `play()`, `pause()`, `seek(seconds: float)`, `get_clock_seconds() -> float`
    - `mix_buses(vocal_stereo: np.ndarray, music_stereo: np.ndarray, mixer: MixerParams) -> tuple[np.ndarray, np.ndarray]` (pure, deterministic dual-bus mixer returning `(monitor_out, stream_out)`)
    - `get_telemetry() -> TelemetryFrame`

- [ ] **Step 1: Write failing tests in `backend/tests/test_audio_engine.py` (including Review Focus #2 and #4)**

```python
import numpy as np
from pathlib import Path
from app.models import MixerParams, RoutingParams
from app.presets import PresetStore
from app.audio_engine import StudioAudioEngine
from app.recorder import AsyncAudioRecorder

def test_mute_mic_in_monitor_does_not_mute_stream_bus():
    vocal = np.ones((256, 2), dtype=np.float32) * 0.5
    music = np.ones((256, 2), dtype=np.float32) * 0.25
    mixer = MixerParams(vocal_volume=1.0, music_volume=1.0, master_volume=1.0, mute_mic_in_monitor=True)
    mon, stream = StudioAudioEngine.mix_buses(vocal, music, mixer)
    assert np.allclose(mon, music)
    assert np.allclose(stream, vocal + music)

def test_monitor_only_solo_does_not_cut_stream_bus():
    vocal = np.ones((256, 2), dtype=np.float32) * 0.5
    music = np.ones((256, 2), dtype=np.float32) * 0.25
    mixer = MixerParams(vocal_volume=1.0, music_volume=1.0, master_volume=1.0, solo_channel="vocal")
    mon, stream = StudioAudioEngine.mix_buses(vocal, music, mixer)
    assert np.allclose(mon, vocal)
    assert np.allclose(stream, vocal + music)

def test_engine_handles_missing_stream_device_gracefully(tmp_path: Path):
    engine = StudioAudioEngine(PresetStore(tmp_path / "p.json"), tmp_path / "rec", dry_run=True)
    status = engine.start_streams(RoutingParams(input_device=None, monitor_device=None, stream_device="BlackHole 2ch"))
    assert status.stream_active is False
    assert status.warning is not None

def test_async_recorder_writes_valid_wav(tmp_path: Path):
    rec = AsyncAudioRecorder(tmp_path, sample_rate=48000)
    rec.start(export_mp3=False)
    for _ in range(10):
        rec.push_block(np.zeros((256, 2), dtype=np.float32))
    meta = rec.stop()
    assert meta.path.exists()
    assert meta.duration_sec > 0
```

- [ ] **Step 2: Run tests to verify failure**

Run: `cd backend && .venv/bin/pytest tests/test_audio_engine.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `backend/app/recorder.py` and `backend/app/audio_engine.py`**

In `recorder.py`: use `queue.SimpleQueue` + dedicated writer thread writing float32 blocks via `soundfile.SoundFile`, optionally converting to MP3 via `ffmpeg` on `stop()`.
In `audio_engine.py`: implement `mix_buses` with soft-clipping (`np.tanh` or peak limiter at `0.98`) on both buses, lock-free playback index counter for `music_pcm`, optional secondary `sounddevice.OutputStream` fed from a ring buffer when `stream_device` (e.g., `BlackHole 2ch`) is available, and `dry_run=True` mode for deterministic headless tests.

- [ ] **Step 4: Run tests to verify pass**

Run: `cd backend && .venv/bin/pytest tests/test_audio_engine.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/recorder.py backend/app/audio_engine.py backend/tests/test_audio_engine.py
git commit -m "feat: add dual-bus CoreAudio engine, track player, and async recorder"
```

---

### Task 6: FastAPI REST API & Real-Time WebSocket Server

**Files:**
- Create: `backend/app/main.py`
- Test: `backend/tests/test_api.py`

**Interfaces:**
- Consumes: `StudioAudioEngine`, `YouTubeService`, `PresetStore`, `scan_macos_plugins`
- Produces:
  - FastAPI `app` (`create_app(data_dir: Path, dry_run: bool = False) -> FastAPI`) exposing:
    - `GET /api/state`, `GET /api/devices`, `GET /api/plugins`
    - `POST /api/mode/{mode}`, `POST /api/mode/{mode}/reset`, `POST /api/routing`, `POST /api/plugin`
    - `POST /api/youtube/search`, `POST /api/youtube/load`, `POST /api/youtube/separate`, `POST /api/youtube/source` (`original` | `beat`)
    - `POST /api/transport/{action}` (`play`, `pause`, `seek`)
    - `POST /api/record/start`, `POST /api/record/stop`, `GET /api/recordings`, `GET /api/recordings/{filename}`, `DELETE /api/recordings/{filename}`
    - `WS /ws/studio` (incoming JSON param patches `{type: "patch", payload: ...}`; outgoing 30fps `{type: "telemetry", payload: TelemetryFrame}`)

- [ ] **Step 1: Write failing API & WebSocket tests in `backend/tests/test_api.py`**

```python
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app

def test_state_and_mode_switch_roundtrip(tmp_path: Path):
    client = TestClient(create_app(data_dir=tmp_path, dry_run=True))
    r = client.get("/api/state")
    assert r.status_code == 200
    assert r.json()["active_mode"] == "hat_live"

    r2 = client.post("/api/mode/podcast")
    assert r2.status_code == 200
    assert r2.json()["config"]["auto_tune"]["enabled"] is False

def test_websocket_receives_telemetry_and_applies_patch(tmp_path: Path):
    client = TestClient(create_app(data_dir=tmp_path, dry_run=True))
    with client.websocket_connect("/ws/studio") as ws:
        ws.send_json({"type": "patch", "payload": {"talk_mode": True}})
        msg = ws.receive_json()
        assert msg["type"] == "telemetry"
        assert "vocal_vu" in msg["payload"]
        assert "clock_sec" in msg["payload"]
```

- [ ] **Step 2: Run tests to verify failure**

Run: `cd backend && .venv/bin/pytest tests/test_api.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `backend/app/main.py`**

Wire `create_app()` with CORS for `http://localhost:5173`, clean lifespan startup/shutdown of `StudioAudioEngine`, all REST endpoints, static file download for recordings, and the `/ws/studio` bidirectional WebSocket broadcasting telemetry at ~30 Hz.

- [ ] **Step 4: Run tests to verify pass**

Run: `cd backend && .venv/bin/pytest tests/test_api.py -v`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_api.py
git commit -m "feat: add FastAPI REST API and 30fps studio telemetry WebSocket"
```

---

### Task 7: React + Vite Dark Studio Dashboard Frontend

**Files:**
- Create: `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/index.html`, `frontend/src/index.css`, `frontend/src/main.tsx`, `frontend/src/App.tsx`
- Create: `frontend/src/types/studio.ts`
- Create: `frontend/src/utils/videoSync.ts`
- Create: `frontend/src/hooks/useStudioSocket.ts`
- Create: `frontend/src/components/TopBar.tsx`
- Create: `frontend/src/components/YouTubeDeck.tsx`
- Create: `frontend/src/components/MixerConsole.tsx`
- Create: `frontend/src/components/VocalFxRack.tsx`
- Create: `frontend/src/components/DeviceModal.tsx`
- Create: `frontend/src/components/RecordingsDrawer.tsx`
- Test: `frontend/src/utils/videoSync.test.ts`

**Interfaces:**
- Consumes: Backend REST `/api/*` and WebSocket `ws://localhost:8000/ws/studio` from Task 6
- Produces:
  - `shouldResyncVideo(backendClockSec: number, playerClockSec: number, lastResyncMs: number, nowMs: number) -> boolean` (returns `true` only if `|drift| > 0.15` and `nowMs - lastResyncMs >= 800`)
  - Complete interactive Studio Dashboard running on `http://localhost:5173`

- [ ] **Step 1: Scaffold Vite + React + TypeScript + Tailwind + Vitest in `frontend/`**

Run:
```bash
cd /Users/tiennguyen/.gemini/antigravity/scratch/vocal-studio-dashboard && npm create vite@latest frontend -- --template react-ts && cd frontend && npm install lucide-react && npm install -D tailwindcss @tailwindcss/vite vitest
```
Expected: `frontend/package.json` created and dependencies installed cleanly.

- [ ] **Step 2: Write failing YouTube video sync test in `frontend/src/utils/videoSync.test.ts` (Review Focus #3)**

```ts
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
```

- [ ] **Step 3: Run vitest to verify failure**

Run: `cd frontend && npx vitest run`
Expected: FAIL (cannot find `./videoSync`).

- [ ] **Step 4: Implement `videoSync.ts`, `types/studio.ts`, `hooks/useStudioSocket.ts`, and all Studio Dashboard components**

Build a high-craft dark studio console UI (deep slate/charcoal hardware aesthetic, crisp amber/emerald/cyan VU LEDs, tactile faders, responsive 3-column layout):
- `TopBar`: Mode Switcher (`Hát Live` | `Livestream` | `Podcast` + Reset), prominent `Talk / Sing` button (hotkey `T`), `Mute Mic in Monitor` toggle, I/O & Plugin Settings modal button, Record button (`R`) with live timer + Recordings drawer trigger.
- `YouTubeDeck`: Unified Search & Paste-URL bar, clickable search results, **Embedded Muted YouTube IFrame Player** synced via `shouldResyncVideo`, transport bar (`Space` play/pause, seek slider), editable **BPM** and **Key/Scale** pills with "Synced to Auto-Tune" badge, and `Original / Beat (Vocal Remover)` switch with status feedback.
- `MixerConsole`: Vertical faders, 30fps VU meters, Mute, and Monitor-only Solo (`S`) for **Vocal (Mic)**, **Music (YouTube)**, and **Master**.
- `VocalFxRack`:
  - Auto-Tune module: Engine selector (`Built-in DSP` + scanned macOS AU/VST3 plugins), Enable toggle, Key/Scale display, Retune Speed & Humanize sliders, live pitch gauge (`Sung Note → Target Note`).
  - Studio Space module: Reverb style (`Room` / `Hall` / `Plate`), Reverb Wet & Decay, Delay BPM division (`Off` / `1/4` / `1/8` / `1/8d`) showing computed `ms`, Delay Wet & Feedback.
  - Tone & Podcast module: Noise Gate threshold, 3-Band EQ (`Low` / `Mid` / `High`), Compressor amount.
- `DeviceModal` & `RecordingsDrawer`: Input Mic (`AKG Ara`), Monitor Out, Stream Out (`BlackHole 2ch` with install hint if missing), AU/VST3 plugin rescan, and saved recordings playback/download/delete.

- [ ] **Step 5: Run Vitest and production Vite build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: All Vitest tests pass and `frontend/dist` builds with 0 TypeScript/Vite errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/
git commit -m "feat: build dark studio dashboard UI with synced YouTube karaoke deck"
```

---

### Task 8: One-Click Launcher, macOS Setup Guide & End-to-End Smoke Test

**Files:**
- Create: `setup.sh`
- Create: `start.sh`
- Create: `README.md`

**Interfaces:**
- Consumes: Complete `backend/` and `frontend/` apps
- Produces: Executable `./setup.sh` and `./start.sh`, plus clear Vietnamese/English setup guide (`README.md`) covering `BlackHole 2ch` for OBS/TikTok Live, `AKG Ara` monitoring, and installing free `Graillon Free` / `MAutoPitch` AU plugins.

- [ ] **Step 1: Create `setup.sh`, `start.sh`, and `README.md`**

`setup.sh`: creates `backend/.venv` with Python 3.12, installs backend & frontend dependencies, checks for `BlackHole 2ch` and prints `brew install blackhole-2ch` if missing.
`start.sh`: starts `uvicorn app.main:app --host 127.0.0.1 --port 8000` and `npm run dev -- --port 5173`, waits for health check, opens `http://localhost:5173`, and traps `SIGINT`/`SIGTERM` to kill both cleanly.

- [ ] **Step 2: Run full test suite and live smoke check**

Run:
```bash
cd /Users/tiennguyen/.gemini/antigravity/scratch/vocal-studio-dashboard && backend/.venv/bin/pytest backend/tests -v && (cd frontend && npx vitest run && npm run build)
```
Expected: 100% backend and frontend tests pass, frontend production build succeeds.

- [ ] **Step 3: Commit**

```bash
git add setup.sh start.sh README.md
git commit -m "chore: add setup/start scripts and macOS studio setup guide"
```
