# Vocal Studio Dashboard (macOS)

Bảng điều khiển phòng thu cá nhân chạy local trên macOS cho **Hát Live**, **Livestream (OBS / TikTok / YouTube Live)** và **Thu âm Podcast / Cover**.

## Tính năng chính
- **YouTube Karaoke Deck:** Tìm bài hát trực tiếp hoặc dán link YouTube, phát video Karaoke đồng bộ nhịp ngay trên giao diện, tự đo **BPM** và **Tone/Key (Major/Minor)** để khóa Auto-Tune và đồng bộ nhịp Delay/Reverb.
- **Auto-Tune phòng thu (2 chế độ):** Hỗ trợ nạp trực tiếp plugin AU/VST3 miễn phí trên Mac (**Auburn Sounds Graillon Free**, **Melda MAutoPitch**) + bộ chỉnh cao độ độ trễ thấp tích hợp sẵn làm dự phòng.
- **3 Chế độ cài sẵn (tự lưu tinh chỉnh + Reset):**
  - `Hát Live`: Auto-Tune khóa theo Tone bài hát + Reverb (Room/Plate/Hall) + Delay đồng bộ BPM.
  - `Livestream`: Có phím tắt **`T`** (**Talk / Sing**) tắt nhanh Auto-Tune & Reverb khi nói chuyện với khán giả.
  - `Podcast`: Tắt Auto-Tune/Reverb, bật lọc ồn (Noise Gate), EQ giọng ấm và nén giọng (Compressor).
- **2 Đường âm thanh độc lập:**
  - **Monitor (Tai nghe kiểm âm):** Có nút **Tắt Mic tai nghe** (tránh dội giọng khi dùng lỗ tai nghe trực tiếp trên `AKG Ara`) và **Solo (S)** chỉ tác động tai nghe.
  - **Stream Bus (`BlackHole 2ch`):** Đưa tiếng trộn sạch (Nhạc + Giọng hát đã xử lý) vào OBS / TikTok Live, không lọt tiếng thông báo máy Mac.
- **Thu âm WAV:** Nhấn nút **Thu âm** (hoặc phím **`R`**) để ghi Master Mix không bị giật tiếng, nghe lại và tải xuống ngay trong mục **File thu**.

## Khởi chạy nhanh
```bash
./setup.sh   # Chỉ cần chạy lần đầu
./start.sh   # Mở backend (:8000) + giao diện (:5173)
```

## Cài đặt thêm (Khuyên dùng)
1. **Đưa tiếng sạch sang OBS / TikTok Live (`BlackHole 2ch`):**
   ```bash
   brew install blackhole-2ch
   ```
   Sau khi cài, bấm biểu tượng **Cài đặt (bánh răng)** trên dashboard → chọn **Đầu ra Livestream = `BlackHole 2ch`**. Trong OBS, thêm nguồn *Audio Input Capture* chọn `BlackHole 2ch`.

2. **Plugin Auto-Tune miễn phí chuẩn phòng thu (Tùy chọn):**
   - Tải **Auburn Sounds Graillon Free** hoặc **Melda MAutoPitch** (bản macOS AU/VST3).
   - Cài vào `/Library/Audio/Plug-Ins/Components/` hoặc `/Library/Audio/Plug-Ins/VST3/`.
   - Bấm **Quét lại** trong mục Cài đặt và chọn plugin ở khung **Auto-Tune**.

3. **Tách giọng ca sĩ lấy Beat từ MV gốc (Tùy chọn):**
   ```bash
   backend/.venv/bin/pip install demucs
   ```

## Phím tắt
- `Space`: Phát / Tạm dừng nhạc YouTube
- `T`: Bật / Tắt chế độ **Đang nói (Clean)** khi Livestream
- `R`: Bắt đầu / Dừng thu âm
