from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from app.models import ScaleType
from app.music_theory import NOTE_NAMES

# Krumhansl-Schmuckler key profiles (C=0 .. B=11)
_MAJOR_PROFILE = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
    dtype=np.float64,
)
_MINOR_PROFILE = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
    dtype=np.float64,
)


@dataclass(frozen=True)
class AnalysisResult:
    bpm: float
    key: str
    scale: ScaleType
    duration_sec: float


def _estimate_key_scale(mono: np.ndarray, sr: int) -> tuple[str, ScaleType]:
    from scipy import signal

    nperseg = 4096
    if len(mono) < nperseg:
        mono = np.pad(mono, (0, nperseg - len(mono)))
    freqs, _, Zxx = signal.stft(mono, fs=sr, nperseg=nperseg, noverlap=nperseg // 2)
    mag2 = np.abs(Zxx) ** 2
    mean_spec = mag2.mean(axis=1)

    chroma = np.zeros(12, dtype=np.float64)
    valid = (freqs >= 65.0) & (freqs <= 2100.0)
    f_valid = freqs[valid]
    p_valid = mean_spec[valid]
    if f_valid.size > 0:
        midi_bins = np.round(69.0 + 12.0 * np.log2(f_valid / 440.0)).astype(int)
        pcs = midi_bins % 12
        for pc in range(12):
            chroma[pc] = p_valid[pcs == pc].sum()

    norm = np.linalg.norm(chroma)
    if norm < 1e-12:
        return "C", "major"
    chroma = chroma / norm

    best_score = -1e9
    best_key = "C"
    best_scale: ScaleType = "major"

    for root in range(12):
        maj_rot = np.roll(_MAJOR_PROFILE, root)
        min_rot = np.roll(_MINOR_PROFILE, root)
        maj_score = float(np.corrcoef(chroma, maj_rot)[0, 1])
        min_score = float(np.corrcoef(chroma, min_rot)[0, 1])
        if maj_score > best_score:
            best_score = maj_score
            best_key = NOTE_NAMES[root]
            best_scale = "major"
        if min_score > best_score:
            best_score = min_score
            best_key = NOTE_NAMES[root]
            best_scale = "minor"

    return best_key, best_scale


def _estimate_bpm(mono: np.ndarray, sr: int) -> float:
    from scipy import signal

    nperseg = 1024
    hop = 512
    if len(mono) < nperseg * 4:
        return 120.0

    _, _, Zxx = signal.stft(mono, fs=sr, nperseg=nperseg, noverlap=nperseg - hop)
    mag = np.abs(Zxx)
    flux = np.maximum(0.0, np.diff(mag, axis=1)).sum(axis=0)
    if flux.size < 16 or float(np.std(flux)) < 1e-9:
        return 120.0

    flux = flux - float(np.mean(flux))
    acf = np.correlate(flux, flux, mode="full")[flux.size - 1 :]
    frame_rate = sr / hop

    min_lag = max(1, int(round(frame_rate * 60.0 / 180.0)))
    max_lag = min(acf.size - 1, int(round(frame_rate * 60.0 / 60.0)))
    if max_lag <= min_lag:
        return 120.0

    window = acf[min_lag : max_lag + 1]
    best_lag = min_lag + int(np.argmax(window))
    bpm = 60.0 * frame_rate / float(best_lag)
    while bpm < 70.0:
        bpm *= 2.0
    while bpm > 175.0:
        bpm /= 2.0
    return round(float(bpm), 1)


def analyze_audio_file(wav_path: Path) -> AnalysisResult:
    info = sf.info(str(wav_path))
    duration_sec = float(info.frames) / float(info.samplerate) if info.samplerate else 0.0

    # Read up to first 90 seconds for fast, accurate BPM & Key estimation
    max_frames = int(info.samplerate * 90)
    audio, sr = sf.read(str(wav_path), frames=max_frames, dtype="float32", always_2d=True)
    mono = audio.mean(axis=1)

    # Downsample by integer factor if > 24kHz for speed
    if sr >= 44100:
        mono = mono[::2]
        sr = sr // 2

    bpm = _estimate_bpm(mono, sr)
    key, scale = _estimate_key_scale(mono, sr)
    return AnalysisResult(
        bpm=bpm,
        key=key,
        scale=scale,
        duration_sec=round(duration_sec, 2),
    )
