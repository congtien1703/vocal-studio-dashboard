<p align="center">
  <img src="backend/static/icon.png" alt="Vocal Studio Console" width="110" />
</p>

<h1 align="center">Vocal Studio Console</h1>

<p align="center">
  <strong>Ứng dụng phòng thu giọng hát &amp; livestream native cho macOS (Apple Silicon &amp; Intel)</strong><br/>
  Auto-Tune khóa Tone tự động theo nhạc YouTube · Lọc tạp âm chỉ giữ giọng người (WebRTC VAD + OLA STFT) · 5 chế độ chuyên biệt · Đẩy tiếng sạch sang OBS / TikTok Live
</p>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-12%2B%20(Apple%20Silicon%20%26%20Intel)-000000?logo=apple&logoColor=white" alt="macOS" />
  <img src="https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/UI-Native%20Cocoa%20WKWebView%20(Zero%20React)-F59E0B" alt="Native macOS" />
  <img src="https://img.shields.io/badge/Tests-33%2F33%20Passing-10B981" alt="Tests" />
</p>

---

## Tính năng nổi bật

- **App Native macOS (`Vocal Studio.app`):**
  - Chạy trong cửa sổ Cocoa `WKWebView` độc lập, **không cần Node.js / React / trình duyệt ngoài**.
  - Launcher biên dịch Mach-O native nhúng Python trực tiếp, ký kèm quyền `com.apple.security.device.audio-input` để macOS cấp quyền Micro chuẩn TCC.
  - Tự động dò cổng trống (`8000–8019`), đóng cửa sổ là tự nhả micro và tắt gọn backend.
- **YouTube Karaoke Deck đồng bộ thời gian thực:**
  - Tìm kiếm bài hát trực tiếp hoặc dán link YouTube (`watch`, `youtu.be`, `shorts`, `live`).
  - Tự động phân tích **BPM** và **Tone / Âm giai (Major / Minor)** bằng `numpy + scipy`, tự khóa **Auto-Tune** theo đúng tone bài hát và đồng bộ nhịp **Delay** theo BPM.
  - Hiển thị khung video Karaoke đồng bộ nhịp ngay trong app (chỉ phát nhạc qua mixer CoreAudio, không dội 2 nguồn tiếng).
  - Hỗ trợ nút **Tách giọng ca sĩ lấy Beat** (tùy chọn với `demucs`).
- **Lọc tạp âm chỉ giữ giọng nói (AI Voice Isolation):**
  - Kết hợp **WebRTC VAD (mức 3)** + kiểm tra hòa âm giọng hát + **50% Overlap-Add sqrt-Hann STFT Denoiser** (triệt tiếng quạt/máy lạnh không rè biên khung) + **Hysteresis Noise Gate (-55 dB)**.
  - Chặn hoàn toàn tiếng gõ phím, chuột, quạt, xe cộ; chỉ mở mic khi có giọng người thật.
  - Mặc định chế độ **`Chỉ thu giọng`** khi ghi âm WAV (có nút chuyển sang `Giọng + Nhạc` khi cần).
- **Auto-Tune kép (Plugin phòng thu + Bộ tích hợp):**
  - Hỗ trợ nạp trực tiếp plugin AU/VST3 miễn phí trên macOS (**Auburn Sounds Graillon Free**, **Melda MAutoPitch**) qua `pedalboard`.
  - Tích hợp sẵn bộ chỉnh cao độ độ trễ thấp (`_DualTapPitchShifter`) chạy ngay không cần cài thêm.
- **2 đường tiếng độc lập (Monitor & Livestream):**
  - **Monitor (Tai nghe kiểm âm):** Có nút **Tắt Mic tai nghe** (tránh dội giọng khi dùng lỗ kiểm âm trực tiếp trên USB Mic như `AKG Ara`) và **Solo (S)** chỉ tác động tai nghe.
  - **Stream Bus (`BlackHole 2ch`):** Xuất tiếng trộn sạch (Giọng + Nhạc) sang OBS / TikTok Live / YouTube Live, không lọt tiếng thông báo macOS.

---

## 5 Cấu hình chuyên biệt tích hợp sẵn

Mỗi chế độ đều tự lưu lại các tinh chỉnh của bạn và có nút **`↺`** đưa về mặc định phòng thu bất cứ lúc nào:

| Chế độ | Đối tượng / Mục đích | Auto-Tune | Reverb / Delay | Lọc tạp âm & EQ nổi bật |
| :--- | :--- | :---: | :---: | :--- |
| **Hát Live** | Hát karaoke / cover tại nhà | **ON** (khóa Tone, Retune 45%) | Plate 26% + Delay 1/8d | Gain `+4.5 dB`, Gate `-38 dB`, EQ thoáng sáng |
| **Giảng Dạy (Thầy Cô)** | Dạy online, livestream đào tạo 1–3 tiếng | OFF | OFF (không vang) | Khử nhiễu `72%`, Mid `+2.5 dB` rõ chữ êm tai, Comp `60%`, tắt mic tai nghe |
| **Bán Hàng (Chốt Đơn)** | Livestream bán hàng năng lượng cao | OFF | Room 6% (dày giọng) | Khử nhiễu `78%`, Gate `-32 dB` cắt ồn xung quanh, Comp `72%` chống vỡ khi hô to |
| **Live Ca Nhạc** | Vừa giao lưu vừa hát trên OBS / TikTok | **ON** (phím `T` bật/tắt nhanh) | Room 18% + Delay 1/8 | Chuyển mượt `Sing ↔ Talk` không tiếng "tách", không dội tail cũ |
| **Podcast / Thu Âm** | Thu podcast, voice-over, sách nói | OFF | OFF | Bass `+2.5 dB` trầm ấm phát thanh, HPF `80 Hz`, De-esser `50%`, chỉ thu giọng sạch |

---

## Kiến trúc hệ thống

```mermaid
flowchart LR
    MIC["Micro (CoreAudio / AKG Ara)"] --> DSP["Vocal DSP Chain\nHPF → OLA Denoiser → WebRTC VAD\n→ Gate → Auto-Tune/AU → EQ/Comp/Limiter\n→ BPM Delay & Reverb"]
    YT["YouTube Search / Link\n(yt-dlp + ffmpeg + BPM/Key)"] --> PCM["In-Memory PCM Player\n+ Authoritative Clock"]
    DSP --> MIX["Dual-Bus Studio Mixer"]
    PCM --> MIX
    MIX --> MON["Monitor Out\n(Tai nghe · Solo · Mute Mic)"]
    MIX --> STR["Stream Out\n(BlackHole 2ch → OBS / TikTok)"]
    DSP --> REC["Async WAV Recorder\n(Mặc định: Chỉ thu giọng)"]
    MIX -.-> REC
    UI["Native Cocoa WKWebView\n(HTML/CSS/JS · 30fps WebSocket)"] <--> MIX
```

---

## Cài đặt & Khởi chạy (Apple Silicon M1–M4 & Intel)

### Yêu cầu môi trường
- **macOS 12 trở lên** (hỗ trợ cả Apple Silicon và Intel)
- **Python 3.11 hoặc 3.12**, **Xcode Command Line Tools (`clang`)**, **`ffmpeg`**, **`node`** (để `yt-dlp` giải mã YouTube)

```bash
# Cài các công cụ nền bằng Homebrew (nếu máy chưa có)
brew install python@3.12 ffmpeg node
```

### Cài đặt & mở app
```bash
git clone https://github.com/congtien1703/vocal-studio-dashboard.git
cd vocal-studio-dashboard
./setup.sh
```

Sau khi `./setup.sh` hoàn tất, mở Finder và bấm đúp **`Vocal Studio.app`** (hoặc chạy `./start.sh`).

> **Lần mở đầu tiên:** Nhấn **Cho phép (Allow)** khi macOS hỏi quyền Micro. Nếu lỡ bấm Từ chối, vào *System Settings → Privacy & Security → Microphone* và bật **Vocal Studio**.

---

## Tùy chọn nâng cao (Khuyên dùng)

1. **Đưa tiếng sạch sang OBS / TikTok Live / Zoom (`BlackHole 2ch`):**
   ```bash
   brew install blackhole-2ch
   ```
   Mở **⚙ Cài đặt** trong app → chọn **Đầu ra Livestream = `BlackHole 2ch`**. Trong OBS, thêm nguồn *Audio Input Capture* chọn `BlackHole 2ch`.

2. **Dùng plugin Auto-Tune miễn phí chuẩn phòng thu:**
   - Tải **Auburn Sounds Graillon Free** hoặc **Melda MAutoPitch** (bản macOS AU/VST3).
   - Cài vào `/Library/Audio/Plug-Ins/Components/` hoặc `/Library/Audio/Plug-Ins/VST3/`.
   - Bấm **Quét lại Plugin AU/VST3** trong **⚙ Cài đặt** và chọn ở khung Auto-Tune.

3. **Bật tách giọng ca sĩ lấy Beat từ MV gốc:**
   ```bash
   backend/.venv/bin/pip install demucs
   ```

---

## Phím tắt

| Phím | Chức năng |
| :---: | :--- |
| `Space` | Phát / Tạm dừng nhạc YouTube |
| `T` | Chuyển tức thì **Đang nói (Clean)** ↔ **Đang hát (FX)** khi Livestream |
| `R` | Bắt đầu / Dừng thu âm |

---

## Chạy kiểm thử

```bash
cd backend
.venv/bin/pytest tests -v
```

Log hoạt động của ứng dụng macOS được ghi tại `~/Library/Logs/VocalStudio.log`.

---

## Cấu trúc thư mục

```text
vocal-studio-dashboard/
├── Vocal Studio.app/        # App macOS native (sinh ra bởi ./build_mac_app.sh)
├── setup.sh                 # Tự động nhận diện máy Mac (ARM64/x86_64), cài venv & build app
├── build_mac_app.sh         # Biên dịch launcher Mach-O, gắn AppIcon.icns & ký entitlements
├── start.sh                 # Mở nhanh Vocal Studio.app
├── scripts/
│   ├── launcher.c           # Native Mach-O launcher nhúng Python chuẩn TCC macOS
│   └── generate_icon.py     # Render icon Retina AppIcon.icns bằng CoreGraphics
├── resources/
│   ├── AppIcon.icns         # Icon Retina 16px–1024px
│   └── entitlements.plist   # Quyền Micro cho macOS codesign
└── backend/
    ├── native_app.py        # Cửa sổ Cocoa WKWebView + quản lý Uvicorn & AVFoundation
    ├── static/              # Giao diện thuần HTML/CSS/JS (không cần React/Node)
    ├── app/                 # CoreAudio engine, DSP chain, YouTube & BPM/Key analyzer, API
    └── tests/               # 33 unit & integration tests (pytest)
```
