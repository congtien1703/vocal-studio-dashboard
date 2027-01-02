from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pyloudnorm as pyln
import soundfile as sf
from pedalboard import (
    Compressor,
    HighShelfFilter,
    HighpassFilter,
    Limiter,
    LowShelfFilter,
    PeakFilter,
    Pedalboard,
)
from scipy.signal import butter, sosfiltfilt

from app.dsp_chain import (
    _AutoLeveler,
    _DeHumFilter,
    _DePlosiveFilter,
    _DeReverbFilter,
    _NeuralVoiceIsolator,
    _apply_analog_warmth,
)
from app.models import ModeName

# Ideal studio voice spectral energy distribution across 7 bands (dB relative to Voice band 500-2000Hz)
_STUDIO_IDEAL_BANDS_DB: dict[str, float] = {
    "rumble": -26.0,     # 20–80 Hz
    "body": -3.5,        # 80–250 Hz
    "mud": -6.5,         # 250–500 Hz
    "voice": 0.0,        # 500–2000 Hz (reference)
    "presence": -7.5,    # 2000–5000 Hz
    "sibilance": -15.0,  # 5000–8500 Hz
    "air": -21.0,        # 8500–16000 Hz
}

_BAND_RANGES: list[tuple[str, float, float]] = [
    ("rumble", 20.0, 80.0),
    ("body", 80.0, 250.0),
    ("mud", 250.0, 500.0),
    ("voice", 500.0, 2000.0),
    ("presence", 2000.0, 5000.0),
    ("sibilance", 5000.0, 8500.0),
    ("air", 8500.0, 16000.0),
]


def _frame_rms_db(x: np.ndarray, frame_len: int) -> np.ndarray:
    n_frames = x.size // frame_len
    if n_frames <= 0:
        return np.array([-80.0], dtype=np.float32)
    trimmed = x[: n_frames * frame_len].reshape(n_frames, frame_len)
    rms = np.sqrt(np.mean(trimmed * trimmed, axis=1) + 1e-12)
    return (20.0 * np.log10(rms + 1e-9)).astype(np.float32)


def analyze_voice_health(samples: np.ndarray, sample_rate: int = 48000) -> dict[str, Any]:
    """Analyze voice recording into 5 Vokal-style Health metrics, 7-band Tone Balance, and Vietnamese diagnosis."""
    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    if x.size < max(1024, sample_rate // 4):
        return {
            "has_speech": False,
            "health": {
                "noise": {"label": "Chưa đủ mẫu", "score": 50},
                "room": {"label": "Chưa đủ mẫu", "score": 50},
                "evenness": {"label": "Chưa đủ mẫu", "score": 50},
                "loudness": {"label": "NHỎ", "score": 30},
                "peaks": {"label": "AN TOÀN", "score": 100},
            },
            "tone_balance": {k: 0.0 for k in _STUDIO_IDEAL_BANDS_DB},
            "issues": ["Chưa nghe rõ giọng — hãy nói bình thường 3–4 giây rồi bấm lại"],
            "summary": "Chưa đủ tín hiệu giọng nói",
        }

    frame_len = max(256, int(sample_rate * 0.03))  # 30 ms frames
    frame_db = _frame_rms_db(x, frame_len)

    noise_floor_db = float(np.percentile(frame_db, 15))
    speech_level_db = float(np.percentile(frame_db, 85))
    snr_db = speech_level_db - noise_floor_db
    peak_db = float(20.0 * np.log10(float(np.max(np.abs(x))) + 1e-9))

    active_mask = frame_db > max(noise_floor_db + 8.0, -45.0)
    has_speech = int(np.sum(active_mask)) >= 4 and speech_level_db > -45.0

    # 1. Noise health
    if snr_db >= 26.0 and noise_floor_db <= -48.0:
        noise_status, noise_score = "SẠCH", 92
    elif snr_db >= 16.0:
        noise_status, noise_score = "TẠM", 65
    else:
        noise_status, noise_score = "ỒN", 30

    # 2. Evenness (dynamic range of active speech)
    if has_speech:
        active_db = frame_db[active_mask]
        spread_db = float(np.percentile(active_db, 90) - np.percentile(active_db, 20))
    else:
        spread_db = 8.0
    if spread_db <= 10.0:
        even_status, even_score = "ĐỀU", 92
    elif spread_db <= 17.0:
        even_status, even_score = "TẠM", 65
    else:
        even_status, even_score = "LÚC TO LÚC NHỎ", 35

    # 3. Loudness health (studio speech sweet spot: -22 .. -12 dBFS active RMS)
    if -22.0 <= speech_level_db <= -11.0:
        loud_status, loud_score = "VỪA", 92
    elif speech_level_db < -22.0:
        loud_status, loud_score = "NHỎ", max(20, int(90 + (speech_level_db + 22.0) * 3.0))
    else:
        loud_status, loud_score = "TO", 65

    # 4. Peaks / clipping
    clip_ratio = float(np.mean(np.abs(x) >= 0.98))
    if peak_db < -1.0 and clip_ratio < 0.0005:
        peak_status, peak_score = "AN TOÀN", 96
    elif peak_db < -0.2 and clip_ratio < 0.002:
        peak_status, peak_score = "SÁT TRẦN", 68
    else:
        peak_status, peak_score = "VỠ", 28

    # 5. Room reverb estimate via frame-to-frame decay smoothness after speech peaks
    decay_ratios = []
    if frame_db.size > 6:
        for i in range(1, frame_db.size - 3):
            if frame_db[i] > speech_level_db - 6.0 and frame_db[i + 1] < frame_db[i] - 2.0:
                drop_3 = frame_db[i] - frame_db[i + 3]
                decay_ratios.append(float(drop_3))
    avg_drop = float(np.median(decay_ratios)) if decay_ratios else 14.0
    if avg_drop >= 13.0:
        room_status, room_score = "KHÔ", 92
    elif avg_drop >= 7.5:
        room_status, room_score = "HƠI VANG", 64
    else:
        room_status, room_score = "VANG", 32

    # 7-Band Tone Balance on active speech segments
    nfft = 4096
    win = np.hanning(nfft).astype(np.float32)
    step = nfft // 2
    psd = np.zeros(nfft // 2 + 1, dtype=np.float64)
    count = 0
    for start in range(0, max(1, x.size - nfft + 1), step):
        seg = x[start : start + nfft]
        if seg.size < nfft:
            break
        seg_rms = float(np.sqrt(float(np.dot(seg, seg)) / float(nfft) + 1e-12))
        if has_speech and 20.0 * np.log10(seg_rms + 1e-9) < speech_level_db - 18.0:
            continue
        spec = np.fft.rfft(seg * win)
        psd += (spec.real * spec.real + spec.imag * spec.imag)
        count += 1
    if count == 0:
        seg = np.pad(x[:nfft], (0, max(0, nfft - x.size)))
        spec = np.fft.rfft(seg * win)
        psd = spec.real * spec.real + spec.imag * spec.imag
    else:
        psd /= float(count)

    freqs = np.fft.rfftfreq(nfft, d=1.0 / float(sample_rate))
    raw_band_db: dict[str, float] = {}
    for name, f_lo, f_hi in _BAND_RANGES:
        mask = (freqs >= f_lo) & (freqs < f_hi)
        energy = float(np.mean(psd[mask])) if np.any(mask) else 1e-12
        raw_band_db[name] = float(10.0 * np.log10(energy + 1e-12))

    ref_voice = raw_band_db["voice"]
    tone_diff: dict[str, float] = {}
    for name, ideal in _STUDIO_IDEAL_BANDS_DB.items():
        rel = raw_band_db[name] - ref_voice
        tone_diff[name] = round(max(-12.0, min(12.0, rel - ideal)), 1)

    issues: list[str] = []
    if noise_status == "ỒN":
        issues.append("Ồn nền")
    if room_status in {"HƠI VANG", "VANG"}:
        issues.append("Vang phòng")
    if tone_diff["rumble"] > 4.5:
        issues.append("Ù nền")
    if tone_diff["body"] < -3.5:
        issues.append("Giọng mỏng")
    if tone_diff["mud"] > 3.0:
        issues.append("Hơi đục / giọng mũi")
    if tone_diff["presence"] < -3.0:
        issues.append("Hơi bí")
    elif tone_diff["presence"] > 4.0:
        issues.append("Hơi chói")
    if tone_diff["sibilance"] > 3.5:
        issues.append("Âm xì mạnh")
    if loud_status == "NHỎ":
        issues.append("Nhỏ tiếng")
    if even_status == "LÚC TO LÚC NHỎ":
        issues.append("Lúc to lúc nhỏ")
    if peak_status == "VỠ":
        issues.append("Vỡ tiếng (Clip)")

    summary = ", ".join(issues) if issues else "Cân bằng, sạch, đều, đủ to"

    return {
        "has_speech": has_speech,
        "noise_floor_db": round(noise_floor_db, 1),
        "speech_level_db": round(speech_level_db, 1),
        "snr_db": round(snr_db, 1),
        "health": {
            "noise": {"label": noise_status, "score": noise_score},
            "room": {"label": room_status, "score": room_score},
            "evenness": {"label": even_status, "score": even_score},
            "loudness": {"label": loud_status, "score": loud_score},
            "peaks": {"label": peak_status, "score": peak_score},
        },
        "tone_balance": tone_diff,
        "issues": issues,
        "summary": summary,
    }


def auto_enhance_from_samples(
    samples: np.ndarray,
    sample_rate: int = 48000,
    mode: ModeName = "podcast",
) -> dict[str, Any]:
    """Compute diagnosis + optimal Studio Voice ToneParams patch from live mic capture."""
    analysis = analyze_voice_health(samples, sample_rate)
    if not analysis["has_speech"]:
        return {"analysis": analysis, "patch": {}, "applied": False}

    tb = analysis["tone_balance"]
    h = analysis["health"]
    speech_db = float(analysis["speech_level_db"])

    # Compute smooth corrective EQ (capped to stay natural, never harsh)
    eq_low = round(max(-3.0, min(4.5, -tb["body"] * 0.45)), 1)
    eq_low_mid = round(max(-4.5, min(1.5, -tb["mud"] * 0.50 - 0.8)), 1)
    eq_mid = round(max(-2.0, min(3.0, 0.8 - tb["mud"] * 0.15)), 1)
    eq_presence = round(max(-2.5, min(4.0, -tb["presence"] * 0.45 + 1.0)), 1)
    eq_high = round(max(-2.5, min(3.5, -tb["air"] * 0.30 + 0.8)), 1)

    # Smart cleanup & dynamics
    hpf_hz = 95.0 if tb["rumble"] > 3.5 else 80.0
    nr = 0.82 if h["noise"]["label"] == "ỒN" else (0.70 if h["noise"]["label"] == "TẠM" else 0.58)
    gate_db = -33.0 if h["noise"]["label"] == "ỒN" else -38.0
    de_reverb = 0.42 if h["room"]["label"] == "VANG" else (0.22 if h["room"]["label"] == "HƠI VANG" else 0.08)
    auto_leveler = 0.65 if h["evenness"]["label"] == "LÚC TO LÚC NHỎ" else 0.45
    de_ess = round(min(0.75, max(0.30, 0.35 + max(0.0, tb["sibilance"]) * 0.06)), 2)
    de_harsh = round(min(0.65, max(0.18, 0.20 + max(0.0, tb["presence"]) * 0.06)), 2)
    air = round(min(0.40, max(0.08, 0.15 + max(0.0, -tb["air"]) * 0.04)), 2)

    # Gain target ~ -16 dBFS active RMS
    gain_delta = max(-2.0, min(11.0, -16.0 - speech_db))
    input_gain_db = round(max(1.0, min(12.0, 4.5 + gain_delta * 0.55)), 1)

    # Choose matching studio voice style
    if mode == "podcast":
        style = "broadcast" if tb["body"] < 1.0 else "clear"
    elif mode == "livestream_giao_vien":
        style = "crisp"
    elif mode == "livestream_ban_hang":
        style = "dense"
    elif mode in {"hat_live", "livestream_ca_nhac"}:
        style = "clear" if tb["presence"] < 0.0 else "warm"
    else:
        style = "broadcast"

    patch = {
        "tone": {
            "voice_only_filter": True,
            "voice_style": style,
            "input_gain_db": input_gain_db,
            "highpass_hz": hpf_hz,
            "noise_reduction": nr,
            "gate_threshold_db": gate_db,
            "de_hum": True,
            "de_plosive": 0.48,
            "de_reverb": de_reverb,
            "auto_leveler": auto_leveler,
            "eq_low_db": eq_low,
            "eq_low_mid_db": eq_low_mid,
            "eq_mid_db": eq_mid,
            "eq_presence_db": eq_presence,
            "eq_high_db": eq_high,
            "deesser_amount": de_ess,
            "de_harsh": de_harsh,
            "saturation": 0.10,
            "air_amount": air,
        }
    }
    return {"analysis": analysis, "patch": patch, "applied": True}


def _reduce_breaths_offline(x: np.ndarray, sr: int) -> tuple[np.ndarray, int]:
    """Detect and softly attenuate unvoiced breath inhales between speech phrases."""
    frame_len = max(256, int(sr * 0.025))  # 25ms
    n_frames = x.size // frame_len
    if n_frames < 12:
        return x, 0

    frames = x[: n_frames * frame_len].reshape(n_frames, frame_len)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    rms_db = 20.0 * np.log10(rms + 1e-9)
    speech_db = float(np.percentile(rms_db, 85))
    if speech_db < -42.0:
        return x, 0

    # Zero-crossing rate + high-frequency tilt distinguish noisy breath from voiced vowels
    zcr = np.mean(np.abs(np.diff(np.signbit(frames), axis=1)), axis=1)
    # Breaths sit 12..34 dB below speech peak and have higher ZCR (unvoiced air)
    breath_mask = (
        (rms_db > speech_db - 34.0)
        & (rms_db < speech_db - 11.0)
        & (zcr > 0.14)
    )

    # Group contiguous breath runs lasting 100ms..750ms (4..30 frames)
    gain_env = np.ones(x.size, dtype=np.float32)
    breaths_found = 0
    i = 0
    while i < n_frames:
        if not breath_mask[i]:
            i += 1
            continue
        j = i
        while j < n_frames and breath_mask[j]:
            j += 1
        run_len = j - i
        if 4 <= run_len <= 32:
            breaths_found += 1
            s0 = i * frame_len
            s1 = min(x.size, j * frame_len)
            fade = min(int(sr * 0.02), (s1 - s0) // 3)
            # Attenuate breath by ~ -10 dB (0.32x) with smooth fade in/out
            target = np.full(s1 - s0, 0.32, dtype=np.float32)
            if fade > 1:
                target[:fade] = np.linspace(1.0, 0.32, fade, dtype=np.float32)
                target[-fade:] = np.linspace(0.32, 1.0, fade, dtype=np.float32)
            gain_env[s0:s1] = np.minimum(gain_env[s0:s1], target)
        i = j

    return (x * gain_env).astype(np.float32), breaths_found


def _run_48k_neural_denoise(y: np.ndarray, sr: int) -> tuple[np.ndarray, str]:
    """Run 48 kHz full-band DPDFNet2 HR (-55 dB noise suppression) with GTCRN fallback."""
    models_dir = Path(__file__).resolve().parent.parent / "models"
    dpdf_path = models_dir / "dpdfnet2_48khz_hr.onnx"
    if dpdf_path.is_file():
        try:
            import sherpa_onnx  # type: ignore

            cfg = sherpa_onnx.OfflineSpeechDenoiserConfig(
                model=sherpa_onnx.OfflineSpeechDenoiserModelConfig(
                    dpdfnet=sherpa_onnx.OfflineSpeechDenoiserDpdfNetModelConfig(
                        model=str(dpdf_path)
                    ),
                    num_threads=4,
                    provider="cpu",
                )
            )
            denoiser = sherpa_onnx.OfflineSpeechDenoiser(cfg)
            res = denoiser(y.astype(np.float32), sr)
            out = np.asarray(res.samples, dtype=np.float32).reshape(-1)
            if out.size > 0:
                return out, "DPDFNet2 48kHz HR"
        except Exception:
            pass

    neural = _NeuralVoiceIsolator(sample_rate=sr)
    if neural.available:
        blk = 512
        chunks = [neural.process(y[pos : pos + blk], 1.0) for pos in range(0, y.size, blk)]
        if chunks:
            return np.concatenate(chunks), "GTCRN 16kHz"
    return y, "DSP Only"


def _measure_lufs(y: np.ndarray, sr: int) -> float:
    try:
        meter = pyln.Meter(sr)
        val = float(meter.integrated_loudness(y.astype(np.float64)))
        return val if np.isfinite(val) else -60.0
    except Exception:
        return -60.0


def master_recording_wav(input_path: Path, output_dir: Path) -> dict[str, Any]:
    """Offline Vokal-grade Studio Master pass using 48kHz DPDFNet2 HR + ITU-R BS.1770-4 LUFS."""
    data, sr = sf.read(str(input_path), dtype="float32", always_2d=True)
    mono = np.mean(data, axis=1).astype(np.float32)
    before = analyze_voice_health(mono, sr)
    before_lufs = round(_measure_lufs(mono, sr), 1)

    # 1. Zero-phase HPF 80 Hz + De-Hum + De-Plosive
    sos_hp = butter(2, 80.0, btype="highpass", fs=sr, output="sos")
    y = sosfiltfilt(sos_hp, mono.astype(np.float64)).astype(np.float32)
    de_hum = _DeHumFilter(sample_rate=sr, base_hz=50.0)
    de_plosive = _DePlosiveFilter(sample_rate=sr)
    de_reverb = _DeReverbFilter(sample_rate=sr)
    leveler = _AutoLeveler(sample_rate=sr)

    blk = 512
    pre_chunks = []
    for pos in range(0, y.size, blk):
        seg = de_hum.process(y[pos : pos + blk], True)
        seg = de_plosive.process(seg, 0.50)
        pre_chunks.append(seg)
    y = np.concatenate(pre_chunks) if pre_chunks else y

    # 2. 48 kHz Full-Band Neural Speech Enhancement (DPDFNet2 HR -> GTCRN fallback)
    y, neural_engine = _run_48k_neural_denoise(y, sr)

    # Light De-Reverb on remaining room tails
    reverb_amt = 0.35 if before["health"]["room"]["label"] == "VANG" else 0.16
    rev_chunks = [de_reverb.process(y[pos : pos + blk], reverb_amt) for pos in range(0, y.size, blk)]
    y = np.concatenate(rev_chunks) if rev_chunks else y

    # 3. Breath reduction
    y, breaths_found = _reduce_breaths_offline(y, sr)

    # 4. Studio Voice Match EQ based on post-cleanup spectral balance
    mid_analysis = analyze_voice_health(y, sr)
    tb = mid_analysis["tone_balance"]
    eq_board = Pedalboard(
        [
            HighpassFilter(cutoff_frequency_hz=80.0),
            LowShelfFilter(
                cutoff_frequency_hz=160.0,
                gain_db=max(-3.0, min(4.5, -tb["body"] * 0.50 + 1.0)),
            ),
            PeakFilter(
                cutoff_frequency_hz=400.0,
                gain_db=max(-4.5, min(1.5, -tb["mud"] * 0.55 - 1.0)),
                q=1.2,
            ),
            PeakFilter(
                cutoff_frequency_hz=1100.0,
                gain_db=0.8,
                q=1.0,
            ),
            PeakFilter(
                cutoff_frequency_hz=3200.0,
                gain_db=max(-2.5, min(4.5, -tb["presence"] * 0.50 + 1.5)),
                q=1.1,
            ),
            PeakFilter(
                cutoff_frequency_hz=6800.0,
                gain_db=-max(1.5, min(5.0, 2.0 + max(0.0, tb["sibilance"]) * 0.4)),
                q=2.5,
            ),
            HighShelfFilter(
                cutoff_frequency_hz=9500.0,
                gain_db=max(-1.0, min(3.5, -tb["air"] * 0.35 + 1.2)),
            ),
        ]
    )
    y = eq_board(y, sr)

    # 5. Auto-Leveler + Analog Warmth + Broadcast Compressor + Limiter
    leveled_chunks = [leveler.process(y[pos : pos + blk], 0.65) for pos in range(0, y.size, blk)]
    y = np.concatenate(leveled_chunks) if leveled_chunks else y
    y = _apply_analog_warmth(y, 0.12)

    dyn_board = Pedalboard(
        [
            Compressor(threshold_db=-20.0, ratio=3.2, attack_ms=8.0, release_ms=90.0),
            Limiter(threshold_db=-1.0, release_ms=60.0),
        ]
    )
    y = dyn_board(y, sr)

    # 6. True ITU-R BS.1770-4 Loudness Normalization to -16.0 LUFS + -1.0 dBTP True-Peak Limiter
    cur_lufs = _measure_lufs(y, sr)
    if -55.0 < cur_lufs < 0.0:
        try:
            y = pyln.normalize.loudness(y.astype(np.float64), cur_lufs, -16.0).astype(np.float32)
        except Exception:
            pass
    y = Limiter(threshold_db=-1.0, release_ms=50.0)(y, sr)
    y = np.clip(np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0), -0.98, 0.98).astype(np.float32)

    after = analyze_voice_health(y, sr)
    after_lufs = round(_measure_lufs(y, sr), 1)

    # Atomic write to <stem>_studio.wav
    stem = input_path.stem
    if not stem.endswith("_studio"):
        out_name = f"{stem}_studio.wav"
    else:
        out_name = f"{stem}_v2.wav"
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / out_name
    tmp_path = output_dir / f".{out_name}.{os.getpid()}.{threading.get_ident()}.tmp.wav"
    stereo_out = np.stack([y, y], axis=1)
    sf.write(str(tmp_path), stereo_out, sr, subtype="PCM_16")
    tmp_path.replace(out_path)

    return {
        "filename": out_path.name,
        "neural_engine": neural_engine,
        "breaths_found": breaths_found,
        "before_lufs": before_lufs,
        "after_lufs": after_lufs,
        "before": before,
        "after": after,
    }
