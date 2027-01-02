<p align="center">
  <img src="backend/static/icon.png" alt="Vocal Studio Console Logo" width="112" />
</p>

<h1 align="center">Vocal Studio Console</h1>

<p align="center">
  <strong>Open-Source Native macOS Vocal Studio · Real-Time Auto-Tune · AI Neural Voice Isolation (GTCRN) · YouTube Karaoke Mixer &amp; OBS Livestream Console</strong><br/>
  <em>Phòng thu giọng hát, hát Karaoke Vang Số &amp; Livestream chuyên nghiệp chạy native trên macOS (Apple Silicon M1–M4 &amp; Intel)</em>
</p>

<p align="center">
  <a href="https://github.com/congtien1703/vocal-studio-dashboard/stargazers"><img src="https://img.shields.io/github/stars/congtien1703/vocal-studio-dashboard?style=flat-square&color=F59E0B" alt="GitHub Stars" /></a>
  <a href="https://github.com/congtien1703/vocal-studio-dashboard/network/members"><img src="https://img.shields.io/github/forks/congtien1703/vocal-studio-dashboard?style=flat-square&color=10B981" alt="GitHub Forks" /></a>
  <img src="https://img.shields.io/badge/macOS-12%2B%20(Apple%20Silicon%20%26%20Intel)-000000?style=flat-square&logo=apple&logoColor=white" alt="macOS" />
  <img src="https://img.shields.io/badge/AI%20Denoiser-sherpa--onnx%20GTCRN%20(-43dB)-6366F1?style=flat-square" alt="GTCRN Neural Voice Isolation" />
  <img src="https://img.shields.io/badge/Audio-CoreAudio%20%2B%20Pedalboard%20AU%2FVST3-3B82F6?style=flat-square" alt="CoreAudio Pedalboard" />
  <img src="https://img.shields.io/badge/UI-Native%20Cocoa%20WKWebView%20(Zero%20Electron)-14B8A6?style=flat-square" alt="Zero Electron" />
  <img src="https://img.shields.io/badge/Tests-39%2F39%20Passing-10B981?style=flat-square" alt="Tests Passing" />
</p>

<p align="center">
  <a href="#why-vocal-studio-console">Features</a> ·
  <a href="#5-built-in-studio-presets">5 Studio Presets</a> ·
  <a href="#quick-start-macos-apple-silicon--intel">Quick Start</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#tiếng-việt--hướng-dẫn-nhanh">Tiếng Việt</a> ·
  <a href="#contributing--forking">Fork &amp; Customize</a>
</p>

---

## Why Vocal Studio Console?

Turn any USB microphone on macOS into a **low-latency studio vocal chain, AI noise-cancelling livestream mixer, and YouTube karaoke booth** — with **zero Electron bloat**, **zero browser tabs**, and **zero paid plugins required**.

- **Real-Time AI Neural Voice Isolation (`sherpa-onnx` GTCRN) & Studio Voice DSP:** Embedded 535 KB streaming neural model (`gtcrn_simple.onnx`) removes **-43.3 dB** of fan/room/keyboard noise in **~2.2 ms/block**, paired with **De-Hum (50/100/150 Hz)**, **De-Plosive**, **De-Reverb**, **Auto-Leveler**, **5-Band Studio EQ**, **Analog Warmth**, **De-Harsh**, **Air**, and **6 Voice Styles** (`Neutral`, `Broadcast`, `Warm`, `Crisp`, `Clear`, `Dense`).
- **1-Click `✨ Auto-Enhance` & Loudness-Matched `B: Hold Original` A/B:** Analyzes 4 seconds of your voice & room into 5 health metrics (`Noise`, `Room`, `Evenness`, `Loudness`, `Peaks`) + 7-band tone balance, diagnoses issues in plain Vietnamese, and auto-dials every DSP knob. Hold `B` anytime for loudness-matched raw A/B comparison.
- **Offline `✨ Studio Master 48kHz` for Recordings (`DPDFNet2 48kHz HR` + `pyloudnorm` ITU-R BS.1770-4):** One-click post-recording mastering in the Recordings drawer runs **48 kHz full-band neural speech enhancement (`Ceva-IP/DPDFNet` via `sherpa-onnx`, -55 dB noise suppression)**, automatic breath attenuation, 7-band Studio Voice Match EQ, analog warmth, and true **ITU-R BS.1770-4 `-16.0 LUFS / -1 dBTP`** loudness normalization.
- **Auto-Tune Synced to YouTube BPM & Musical Key:** Search YouTube or paste any link (`watch`, `youtu.be`, `shorts`, `live`). The built-in `numpy + scipy` analyzer detects **BPM** and **Key/Scale (Major/Minor)**, locks pitch correction to the song's key, and syncs Echo/Delay timing automatically.
- **Parallel Karaoke "Vang Số" Vocal FX Chain:** True parallel stereo **BPM Echo** + **22 ms Pre-Delayed Hall/Plate Reverb** + subtle **Stereo Chorus** keeps your voice crisp and upfront while wrapping it in lush studio space — plus instant **Sing ↔ Talk (`T`)** transition with smooth tail fade-out.
- **Native macOS AU / VST3 Plugin Host + Signalsmith Stretch Pitch Shifter:** Load free macOS plugins like **Auburn Sounds Graillon Free** or **Melda MAutoPitch** directly via Spotify's `pedalboard`, or run the built-in C++ **Signalsmith Stretch** (`python-stretch`) phase-coherent spectral pitch shifter (~0.74 ms/block) out of the box.
- **Clean Local Karaoke Video Player:** Streams cached MP4 video directly inside the app with zero YouTube spinners, ads, or UI overlays, tightly synced to the CoreAudio playback clock.
- **Dual-Bus Studio Mixer (Headphone Monitor + OBS / TikTok Livestream):** Decoupled CoreAudio `InputStream` + `OutputStream` architecture eliminates cross-device sample-rate crackle (e.g., 48 kHz USB Mic + 44.1 kHz Headphones) and routes a clean broadcast mix to **`BlackHole 2ch`** for **OBS Studio, TikTok Live, YouTube Live, and Zoom**.
- **Native Cocoa `WKWebView` App (`Vocal Studio.app`):** Compiled Mach-O C launcher signed with `com.apple.security.device.audio-input` for proper macOS TCC microphone permissions. Pure HTML/CSS/JS frontend (no React, no Node runtime required to run the UI).
- **Async WAV / MP3 Recorder:** Lock-free audio-thread recording defaults to **Vocal Only (`Chỉ thu giọng`)** or switches to **Vocal + Music** with one click, plus native macOS Finder reveal.

---

## 5 Built-In Studio Presets

Every preset persists your custom tweaks automatically and can be reset to factory studio tuning anytime with **`↺`**:

| Preset | Best For | AI Voice Isolation (GTCRN) | Auto-Tune | Vocal FX (Echo / Reverb) | Signature Tuning |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Hát Live (Karaoke)** | Home karaoke & vocal covers | **ON** | **ON** (Key-locked) | Parallel Hall + 1/8d Echo + Chorus | Crisp vocal presence, rich karaoke tail |
| **Giảng Dạy (Teaching)** | Online classes, 1–3h webinars | **ON** | OFF | Dry (Zero echo) | Mid `+2.5 dB` vocal clarity, fatigue-free compression |
| **Bán Hàng (Live Commerce)** | High-energy livestream selling | **ON** | OFF | Subtle Room 6% | Tight `-32 dB` gate, strong limiter prevents clipping when shouting |
| **Live Ca Nhạc (Music Stream)** | Singing + chatting on OBS / TikTok | **ON** | **ON** (`T` toggles) | Room/Hall + 1/8 Echo | Click-free `Sing ↔ Talk` crossfade with clean reverb fade-out |
| **Podcast / Voice-Over** | Podcasts, audiobooks, narration | **ON** | OFF | Dry (Zero echo) | Warm broadcast low-end (`+2.5 dB`), 80 Hz HPF, 50% de-esser |

---

## Architecture

```mermaid
flowchart LR
    MIC["USB / CoreAudio Mic\n(48 kHz InputStream)"] --> RING["Lock-Free Stereo\nRingBuffer"]
    RING --> DSP["Real-Time Vocal DSP Chain\nHPF → GTCRN Neural Voice Isolation\n→ Hysteresis Gate → Auto-Tune / AU-VST3\n→ EQ / De-Esser / Comp / Limiter\n→ Parallel Echo + Pre-Delay Reverb + Chorus"]
    YT["YouTube Search / URL\n(yt-dlp + ffmpeg + BPM/Key + MP4)"] --> PCM["In-Memory PCM Player\n+ Authoritative Audio Clock"]
    DSP --> MIX["Dual-Bus CoreAudio Mixer\n(Independent OutputStream)"]
    PCM --> MIX
    MIX --> MON["Headphone Monitor Out\n(Mute Mic · Solo · Gain)"]
    MIX --> STR["Livestream Bus\n(BlackHole 2ch → OBS / TikTok / Zoom)"]
    DSP --> REC["Async Bounded-Queue\nWAV Recorder (Vocal Only)"]
    MIX -.-> REC
    UI["Native Cocoa WKWebView\n(Pure HTML/CSS/JS · 30fps WS)"] <--> MIX
```

---

## Quick Start (macOS Apple Silicon & Intel)

### Prerequisites
- **macOS 12 Monterey or newer** (supports both **Apple Silicon M1/M2/M3/M4** and **Intel x86_64**)
- **Python 3.11 or 3.12**, **Xcode Command Line Tools (`clang`)**, **`ffmpeg`**, and **`node`** (used by `yt-dlp` for YouTube signature decoding)

```bash
brew install python@3.12 ffmpeg node
```

### Install & Launch in 1 Command

```bash
git clone https://github.com/congtien1703/vocal-studio-dashboard.git
cd vocal-studio-dashboard
./setup.sh
```

`./setup.sh` automatically detects your Mac architecture, creates `backend/.venv`, installs dependencies (`sherpa-onnx`, `pedalboard`, `sounddevice`, `fastapi`, `yt-dlp`), compiles the signed Mach-O launcher, builds **`Vocal Studio.app`**, and syncs it to **`/Applications/Vocal Studio.app`**.

Double-click **`Vocal Studio.app`** (or run `./start.sh`) and click **Allow** when macOS asks for Microphone access.

### Optional Studio Upgrades

1. **Stream Clean Audio to OBS / TikTok Live / Zoom (`BlackHole 2ch`):**
   ```bash
   brew install blackhole-2ch
   ```
   Open **⚙ Settings** inside the app → set **Livestream Output = `BlackHole 2ch`**. In OBS Studio, add an *Audio Input Capture* source pointing to `BlackHole 2ch`.

2. **Use Free Pro Auto-Tune Plugins (AU / VST3):**
   Install **Auburn Sounds Graillon Free** or **Melda MAutoPitch** into `/Library/Audio/Plug-Ins/Components/` or `/Library/Audio/Plug-Ins/VST3/`, click **Rescan Plugins** in Settings, and select it in the Auto-Tune panel.

3. **AI Vocal Removal (Extract Karaoke Beat from Any Official MV):**
   ```bash
   backend/.venv/bin/pip install demucs
   ```

---

## Keyboard Shortcuts

| Shortcut | Action |
| :---: | :--- |
| `Space` | Play / Pause YouTube karaoke track |
| `T` | Instant click-free toggle: **Talk (Clean Voice)** ↔ **Sing (Full Vocal FX)** |
| `B` *(Hold)* | Loudness-matched **A/B Original** comparison |
| `R` | Start / Stop recording |

---

## Tiếng Việt — Hướng dẫn nhanh

**Vocal Studio Console** là phần mềm phòng thu, hát Karaoke Vang Số và Livestream chạy trực tiếp trên macOS (không cần trình duyệt, không nặng máy như Electron):

- **AI lọc riêng giọng nói thời gian thực (`sherpa-onnx` GTCRN):** Loại bỏ hoàn toàn tiếng quạt, máy lạnh, tiếng gõ phím, tiếng xe cộ (`-43 dB`) mà vẫn giữ giọng người ấm, tự nhiên.
- **Hát Karaoke YouTube mượt & giống Vang Số:** Tìm bài hát hoặc dán link trực tiếp, tự bắt **BPM + Tone nhạc**, chạy video sạch không hiện khung xoay/overlay, hiệu ứng **Echo + Reverb (Pre-delay 22ms) + Chorus** đánh song song cho giọng bay và nổi trên nền nhạc.
- **5 cấu hình cài sẵn theo tình huống:** *Hát Live*, *Giảng Dạy (Thầy Cô)*, *Bán Hàng (Chốt Đơn)*, *Live Ca Nhạc*, và *Podcast / Thu Âm*.
- **Thu âm 1 chạm:** Mặc định **Chỉ thu giọng sạch**, hỗ trợ mở thẳng file trong Finder.

```bash
# Cài đặt và tự động đồng bộ vào /Applications/Vocal Studio.app
git clone https://github.com/congtien1703/vocal-studio-dashboard.git
cd vocal-studio-dashboard
./setup.sh
```

> **Lưu ý lần mở đầu:** Nhấn **Cho phép (Allow)** khi macOS hỏi quyền Micro. Nếu lỡ từ chối, mở *System Settings → Privacy & Security → Microphone* và bật **Vocal Studio**. Log hệ thống lưu tại `~/Library/Logs/VocalStudio.log`.

---

## Development & Testing

```bash
# Run full unit & integration test suite (DSP, CoreAudio mixer, FastAPI/WS security, YouTube analyzer)
cd backend
.venv/bin/pytest tests -v

# Rebuild Vocal Studio.app and sync to /Applications/Vocal Studio.app
cd ..
./build_mac_app.sh
```

---

## Project Structure

```text
vocal-studio-dashboard/
├── Vocal Studio.app/        # Native macOS app bundle (synced to /Applications)
├── setup.sh                 # Auto-detects Apple Silicon / Intel, installs venv & builds app
├── build_mac_app.sh         # Compiles Mach-O C launcher, codesigns entitlements & syncs app
├── start.sh                 # Quick-launches Vocal Studio.app
├── scripts/
│   ├── launcher.c           # Native Mach-O Python launcher for macOS TCC mic permissions
│   └── generate_icon.py     # Renders Retina AppIcon.icns via macOS CoreGraphics
├── resources/
│   ├── AppIcon.icns         # Retina macOS icon (16px–1024px)
│   └── entitlements.plist   # Audio-input & JIT entitlements for codesign
└── backend/
    ├── native_app.py        # Cocoa WKWebView window + Uvicorn + AVFoundation mic prompt
    ├── models/              # Embedded GTCRN neural speech denoiser (gtcrn_simple.onnx)
    ├── static/              # Zero-build HTML/CSS/JS studio console UI
    ├── app/                 # CoreAudio engine, DSP chain, YouTube/BPM/Key service, FastAPI
    └── tests/               # 34 pytest unit & integration tests
```

---

## Contributing & Forking

Want to build your own vocal presets, add new DSP effects, or adapt this for Windows/Linux?

1. **Fork** this repository and create your feature branch (`git checkout -b feat/my-vocal-preset`).
2. Add or customize presets in `backend/app/presets.py` or DSP modules in `backend/app/dsp_chain.py`.
3. Verify with `.venv/bin/pytest tests -v` and open a Pull Request!

If this project saves you from buying expensive audio interfaces or paid plugins, consider giving it a **Star** so more creators, singers, and streamers can find it.
