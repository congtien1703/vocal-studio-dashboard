# Vocal Studio Console (Native macOS App)

Ứng dụng phòng thu native chạy trực tiếp trên **mọi máy Mac (Apple Silicon M1/M2/M3/M4 & Intel)** — không cần Node.js hay React.

## 5 Cấu Hình Chuyên Biệt Tích Hợp Sẵn
1. **Hát Live:** Auto-Tune khóa theo Tone bài hát + Reverb Plate & Delay đồng bộ BPM.
2. **Giảng Dạy (Thầy Cô):** Giọng rõ chữ, êm tai học viên suốt nhiều giờ, cắt sạch tiếng quạt/bàn phím/tiếng ồn phòng, không vang, tự tắt mic trong tai nghe chống dội.
3. **Bán Hàng (Chốt Đơn):** Giọng dày, giàu năng lượng, nén mạnh chống vỡ tiếng khi hô chốt đơn to, lọc tạp âm xung quanh cực gắt.
4. **Live Ca Nhạc:** Vừa giao lưu khán giả (phím `T` chuyển giọng sạch) vừa hát Auto-Tune + Reverb đẩy ra OBS/TikTok Live.
5. **Podcast / Thu Âm:** Giọng trầm ấm chuẩn phát thanh, chỉ thu giọng nói sạch (bỏ hoàn toàn tạp âm).

## Cách chạy trên máy Mac này
Bấm đúp **`Vocal Studio.app`** ngay trong thư mục `~/Desktop/vocal-studio-dashboard`, hoặc chạy:
```bash
open ~/Desktop/vocal-studio-dashboard/"Vocal Studio.app"
```

## Khi copy sang máy Mac khác (M1/M2/M3/M4 hoặc Intel)
Chạy 1 lệnh duy nhất (cần sẵn `python3` và `ffmpeg` qua Homebrew):
```bash
cd ~/Desktop/vocal-studio-dashboard && ./setup.sh
```
Sau đó bấm đúp **`Vocal Studio.app`** để dùng ngay.

## Phím tắt
- `Space`: Phát / Tạm dừng nhạc YouTube
- `T`: Bật / Tắt chế độ **Đang nói (Clean)** khi Livestream
- `R`: Bắt đầu / Dừng thu âm
