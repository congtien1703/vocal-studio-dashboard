# Vocal Studio Dashboard — Design Document

**Date:** 2026-12-29  
**Platform:** macOS (Local Web Studio Dashboard + Python Real-time Audio Engine)  
**Target Directory:** `/Users/tiennguyen/.gemini/antigravity/scratch/vocal-studio-dashboard`

---

## 1. Intent & Why

Build a personal, all-in-one local studio dashboard for macOS that replaces complex DAWs for three everyday creator workflows:

1. **Hát Live (Live Singing):** Sing along to any YouTube song with low-latency monitoring, automatic pitch correction (Auto-Tune) locked to the song's musical key, and studio reverb/delay synchronized to the song's BPM.
2. **Livestreaming (OBS / TikTok Live / YouTube Live):** Output a clean, studio-mixed audio feed (YouTube music + processed vocal) to a dedicated virtual audio bus (`BlackHole 2ch`) so system notifications never leak into the stream, with a 1-click toggle between singing effects and clean speaking voice.
3. **Podcast & Cover Recording:** Switch instantly to a clean broadcast vocal chain (Noise Gate, EQ, Compressor, no reverb/auto-tune) and record locally to WAV/MP3.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **YouTube Integration (Search + Direct Link + Synced Karaoke Video):** Search YouTube directly inside the dashboard or paste a YouTube URL. Display the YouTube video directly in the dashboard (embedded muted and synchronized to the Python audio engine's playback clock) so the singer can read karaoke lyrics in real time while all music audio flows cleanly through the studio mixer, volume fader, recorder, and Livestream bus without double audio.
- **Automatic Music Analysis:** Automatically extract track metadata, **BPM** (tempo), and **Key / Scale** (e.g., `C Major`, `A Minor`), with manual override dropdowns when needed.
- **Optional Vocal Remover (Beat Mode):** Play the downloaded audio directly by default (ideal for Karaoke/Beat videos that already have vocals removed), with an on-demand toggle to separate vocals from original MVs and play the instrumental beat (cached locally per video ID).
- **Real-Time Studio Vocal Chain:**
  - **Input Conditioning:** Input Gain, High-Pass Filter (rumble cut), Noise Gate.
  - **Auto-Tune (Pitch Correction — Plugin + Fallback):** Supports loading free macOS AU/VST pitch-correction plugins (e.g., Auburn Sounds **Graillon Free**, Melda **MAutoPitch**) via `pedalboard` for studio-grade smoothness at low latency, with a built-in low-latency DSP pitch shifter as out-of-the-box fallback. Automatically snaps to the detected song's Key/Scale; adjustable Retune Speed (Natural → Hard), Humanize/Wet-Dry Mix, and Bypass toggle.
  - **Tone & Dynamics:** 3-band EQ (Low / Mid / High), Compressor, De-esser.
  - **Studio Space (BPM-Synced):** Studio Reverb (Room / Hall / Plate, decay, wet/dry) and Delay synced to the detected BPM (1/4, 1/8, dotted 1/8 note, feedback, wet/dry).
- **Studio Mixer Console:** Independent volume faders, Mute, Monitor-only Solo, and live VU meters for **Mic (Vocal)**, **YouTube Music**, and **Master**.
- **3 Built-in Mode Presets (Auto-Saved + Reset):** *(Builder call: fixed 3 modes with persistent user tweaks and Reset-to-Default instead of full custom preset CRUD in v1)*
  - `Hát Live (Studio)`: Auto-Tune ON (Key-locked), Reverb + BPM-synced Delay ON, balanced vocal compression.
  - `Livestream`: Same studio chain plus a quick **Talk / Sing toggle** (instantly bypasses Auto-Tune & Reverb when chatting with viewers, then re-enables for singing).
  - `Podcast`: Auto-Tune OFF, Reverb/Delay OFF, tighter Noise Gate, warm broadcast EQ, and Compressor.
- **Independent Dual Output Routing (macOS):** *(Builder call: independent Monitor Mix and Stream Mix buses)*
  - **Monitor Bus:** Headphones / Built-in Output / `AKG Ara` headphone out with Monitor-only Solo and a **"Mute Mic in Monitor"** toggle (prevents double-voice echo when using `AKG Ara`'s hardware direct monitoring or recording a podcast).
  - **Stream Bus:** Dedicated virtual audio device (`BlackHole 2ch`) carrying the clean Master Mix (Music + Processed Vocal) for OBS / TikTok Live / YouTube Live, unaffected by Monitor-only Solo or Monitor Mic Mute.
- **Local Recording:** Record Master Mix (and optionally separate vocal stem) to WAV/MP3 with timer, recent recordings list, playback preview, and folder access.

### Non-Goals (v1)
- Multi-track DAW timeline editing, MIDI instruments, or beat-making.
- Cloud hosting, user authentication, or multi-user SaaS features.
- Windows/Linux or mobile app support in v1.
- Offline Melodyne-style manual note-by-note pitch graph editing (may be added in a future phase).

### Anti-Goals (Failure Conditions)
- **High monitoring latency (> 30ms):** Makes live singing unusable due to distracting ear echo.
- **Audio dropouts, clicks, or crackles:** Searching YouTube, downloading tracks, analyzing BPM/Key, or moving UI sliders must never interrupt the real-time audio stream.
- **System audio bleed on livestream:** macOS notification sounds must not enter the livestream audio bus.
- **Wrong-key Auto-Tune artifacts:** Auto-Tune must lock cleanly to the song's key and allow instant key override or bypass if detection is off.

---

## 3. Environment & Constraints

- **Detected macOS Tools:** `python3` (3.14), `node`, `npm`, `ffmpeg`, `yt-dlp`, `brew` are already installed.
- **Detected Audio Hardware:** `AKG Ara USB Microphone`, `Built-in Output`, `DisplayPort`, `ZoomAudioDevice`.
- **Virtual Routing Requirement:** `BlackHole 2ch` is not yet installed; setup documentation/script will include optional `brew install blackhole-2ch` for Livestream routing.
- **Real-Time Thread Safety:** Audio callback thread must do zero network, disk, or blocking work. All YouTube downloads, BPM/Key analysis, vocal separation, and WAV disk writes must run on separate background threads/workers using lock-free queues or ring buffers.
- **Python 3.14 Compatibility:** All chosen audio/DSP Python packages must install and run cleanly on Python 3.14 on macOS (or use a dedicated compatible Python version via `brew`/venv if any native audio wheel lacks Python 3.14 builds).

---

## 4. Approaches Considered

### Approach 1 (Selected): Local Web Studio Dashboard + Python Real-Time Audio Engine
- **Design:** React + Vite dark studio dashboard in the browser communicating via REST + WebSocket with a local Python (`FastAPI`) audio engine using CoreAudio (`sounddevice`) and real-time DSP (`pedalboard` + pitch correction).
- **Trade-offs:** Achieves low latency (~12–25ms), supports clean dual-bus routing (Headphones + `BlackHole 2ch` for OBS/TikTok Live), reuses installed tools (`yt-dlp`, `ffmpeg`, `python3`, `node`), and leaves an upgrade path to host native macOS AU/VST plugins via `pedalboard`.

### Approach 2 (Rejected): Browser Web Audio API / AudioWorklet + Python YouTube-Only Backend
- **Design:** Python only fetches/analyzes YouTube tracks; all mic processing, Auto-Tune, and mixing run inside Chrome via Web Audio API.
- **Trade-offs:** Simpler backend, but browsers output to a single system audio device (making clean OBS/Livestream isolation difficult) and JS real-time pitch correction is more prone to latency/artifacts.

### Approach 3 (Rejected): Native macOS Desktop App (Swift/C++) + AU/VST Host
- **Design:** Dedicated compiled macOS app with C++ CoreAudio DSP engine.
- **Trade-offs:** Lowest possible latency (< 8ms), but disproportionately high build and maintenance complexity for v1.

---

## 5. High-Level Architecture & User Experience

### Backend (`backend/`)
1. **Real-Time Audio Engine (`audio_engine.py`)**
   - Opens duplex CoreAudio stream (48 kHz, configurable buffer size 128–256 samples).
   - **Mic Chain:** Input Gain → HPF → Noise Gate → Pitch Correction (loaded macOS AU/VST plugin via `pedalboard` when configured, else built-in low-latency DSP pitch shifter, Key-locked) → 3-Band EQ → Compressor → De-esser → Send to BPM-Synced Delay & Studio Reverb.
   - **Music Player:** Lock-free ring buffer streaming decoded PCM audio of the active YouTube track (supports play, pause, seek, volume, mute, seamless switch between Original and Beat-only tracks) and broadcasting authoritative playback timestamps over WebSocket so the embedded muted YouTube video stays locked within ~50–100ms.
   - **Dual-Bus Mixer & Routing:** Independent **Monitor Mix** (supports Monitor-only Solo and "Mute Mic in Monitor" toggle) and **Stream/Master Mix** (`BlackHole 2ch`, clean Music + Processed Vocal unaffected by monitor-only controls).
   - **Recorder:** Non-blocking queue writer exporting Master Mix (and optional dry/wet vocal WAV) to `recordings/` with `ffmpeg` MP3 conversion option.
2. **YouTube & Cache Service (`youtube_service.py`)**
   - `POST /api/youtube/search`: Runs `yt-dlp ytsearch8:<query>` returning title, thumbnail, duration, channel, URL, video ID.
   - `POST /api/youtube/load`: Downloads audio (WAV/M4A) to `cache/tracks/<video_id>/`, triggers async analysis, returns track metadata + video ID for the embedded karaoke player.
   - `POST /api/youtube/separate`: Optional background Vocal Remover (separates vocals/instrumental and caches `beat.wav` for that video ID).
3. **BPM & Key Analyzer (`analyzer_service.py`)**
   - Computes BPM (tempo) and Musical Key + Scale (Major/Minor) from the downloaded audio, caches result in `cache/tracks/<video_id>/meta.json`, and pushes detected values to the Auto-Tune and Delay engines automatically.
4. **API & Real-Time Control (`main.py`)**
   - REST API for device listing, routing selection, AU/VST plugin discovery & selection, YouTube search/load/separate, 3-mode preset persistence + reset, and recordings management.
   - WebSocket (`/ws/studio`) for low-latency slider updates (faders, FX knobs, Talk/Sing toggle, Monitor Mic Mute) and ~30fps telemetry (Mic/Music/Master VU meters, detected live vocal pitch vs target note, authoritative music playback clock for YouTube video sync, recording timer).

### Frontend (`frontend/`)
- **Top Bar:** Mode Switcher (`Hát Live` | `Livestream` | `Podcast` + Reset button), quick **Talk / Sing** hotkey button (for Livestream), **Mute Mic in Monitor** toggle, Audio I/O & Plugin Selector modal (Input Mic, Monitor Out, Stream Out, Auto-Tune Plugin selector), Record button + timer.
- **YouTube Karaoke Deck (Left/Top):** Unified Search & Paste-URL bar, search results dropdown, **Embedded YouTube Video Player** (muted, auto-synced to backend audio clock for reading karaoke lyrics), transport controls (Play/Pause/Seek), **Detected BPM** (editable), **Detected Key & Scale** (editable, with "Sync to Auto-Tune" indicator), and **Original / Beat (Vocal Remover)** toggle.
- **Studio Mixer (Center):** Vertical channel strips with live VU meters, faders, Mute, and Monitor-only Solo buttons for **Vocal (Mic)**, **Music (YouTube)**, and **Master**.
- **Vocal FX Rack (Right/Bottom):**
  - **Auto-Tune Module:** Engine selector (`Built-in DSP` vs detected macOS AU/VST plugin e.g. `Graillon` / `MAutoPitch`), Enable toggle, Target Key/Scale (auto-synced from song), Retune Speed knob, Humanize/Mix knob, live pitch meter showing sung note → corrected note.
  - **Studio Space Module:** Reverb preset (Room / Hall / Plate), Reverb Wet/Decay, Delay BPM-sync division (Off / 1/4 / 1/8 / 1/8 Dotted), Delay Wet/Feedback.
  - **Tone & Podcast Module:** Noise Gate threshold, 3-Band EQ (Low/Mid/High), Compressor amount.
- **Recordings Drawer:** List of saved recordings with play, download/open in Finder, and delete.

---

## 6. Decisions Left to the Builder

- **Real-Time Pitch Correction Engine:** Choose the cleanest low-latency pitch detection + shifting implementation that runs reliably on macOS (e.g., YIN pitch tracker + smooth PSOLA / `pedalboard` PitchShift / C-accelerated DSP) and verify CPU load + latency on target hardware.
- **Vocal Remover Backend:** Select the lightest reliable local separator (e.g., `demucs` or `audio-separator` with MDX-Net) with graceful fallback/status message if not yet installed.
- **Python Environment Handling:** Verify `sounddevice`, `pedalboard`, `librosa`, and `numpy`/`scipy` wheel availability on Python 3.14; if any native dependency lacks Python 3.14 wheels, configure the setup script to use a compatible Python 3.11/3.12 virtualenv via `brew`.
- **Keyboard Shortcuts & Visual Polish:** Define ergonomic shortcuts (e.g., Space = Play/Pause music, `T` = Talk/Sing toggle, `R` = Record) and cache size limits.
