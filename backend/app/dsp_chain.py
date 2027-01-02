from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, iirnotch, sosfilt, sosfilt_zi, tf2sos
from pedalboard import (
    Chorus,
    Compressor,
    Delay,
    Gain,
    HighShelfFilter,
    HighpassFilter,
    Limiter,
    LowShelfFilter,
    LowpassFilter,
    PeakFilter,
    Pedalboard,
    Reverb,
)

from app.models import ModeConfig, PitchTelemetry
from app.music_theory import bpm_to_delay_ms, quantize_pitch_to_scale
from app.plugin_scanner import load_audio_plugin
from app.presets import default_mode_config


VOICE_STYLE_OFFSETS: dict[str, dict[str, float]] = {
    "neutral": {"low": 0.0, "low_mid": 0.0, "mid": 0.0, "presence": 0.0, "high": 0.0, "air": 0.0, "sat": 0.0},
    "broadcast": {"low": 2.2, "low_mid": -1.5, "mid": 0.5, "presence": 1.8, "high": 0.5, "air": 0.08, "sat": 0.10},
    "warm": {"low": 2.0, "low_mid": 0.5, "mid": 0.0, "presence": 0.5, "high": -0.8, "air": 0.0, "sat": 0.14},
    "crisp": {"low": -0.8, "low_mid": -2.0, "mid": 0.8, "presence": 2.4, "high": 1.5, "air": 0.16, "sat": 0.04},
    "clear": {"low": -0.5, "low_mid": -1.8, "mid": 1.0, "presence": 2.0, "high": 1.2, "air": 0.18, "sat": 0.05},
    "dense": {"low": 1.4, "low_mid": -0.8, "mid": 1.5, "presence": 1.5, "high": 1.0, "air": 0.10, "sat": 0.14},
}


class _DeHumFilter:
    """Zero-latency cascaded 50/100/150 Hz notch filter removing AC electrical hum."""

    def __init__(self, sample_rate: int = 48000, base_hz: float = 50.0) -> None:
        sections = []
        nyq = sample_rate * 0.5
        for harmonic in (1, 2, 3):
            freq = base_hz * harmonic
            if 20.0 < freq < nyq * 0.9:
                b, a = iirnotch(freq, Q=22.0, fs=sample_rate)
                sections.append(tf2sos(b, a))
        self._sos = np.vstack(sections) if sections else None
        self._zi = (
            np.zeros((self._sos.shape[0], 2), dtype=np.float64)
            if self._sos is not None
            else None
        )

    def process(self, x: np.ndarray, enabled: bool) -> np.ndarray:
        if not enabled or self._sos is None or self._zi is None or x.size == 0:
            return x
        y, self._zi = sosfilt(self._sos, x.astype(np.float64), zi=self._zi)
        return y.astype(np.float32)


class _DePlosiveFilter:
    """Real-time sub-130 Hz transient pop (p/b) suppressor that preserves normal vocal warmth."""

    def __init__(self, sample_rate: int = 48000) -> None:
        self._sos_low = butter(2, 130.0, btype="lowpass", fs=sample_rate, output="sos")
        self._sos_high = butter(2, 130.0, btype="highpass", fs=sample_rate, output="sos")
        self._zi_low = np.zeros((self._sos_low.shape[0], 2), dtype=np.float64)
        self._zi_high = np.zeros((self._sos_high.shape[0], 2), dtype=np.float64)
        self._gain = 1.0

    def process(self, x: np.ndarray, amount: float) -> np.ndarray:
        if amount <= 0.01 or x.size == 0:
            return x
        x64 = x.astype(np.float64)
        low, self._zi_low = sosfilt(self._sos_low, x64, zi=self._zi_low)
        high, self._zi_high = sosfilt(self._sos_high, x64, zi=self._zi_high)
        low32 = low.astype(np.float32)
        high32 = high.astype(np.float32)

        low_rms = float(np.sqrt(float(np.dot(low32, low32)) / float(x.size) + 1e-12))
        high_rms = float(np.sqrt(float(np.dot(high32, high32)) / float(x.size) + 1e-12))

        # Plosives produce massive sub-130Hz spikes relative to vocal body/consonants
        ratio = low_rms / (high_rms + 1e-4)
        if low_rms > 0.025 and ratio > 1.35:
            excess = min(1.0, (ratio - 1.35) / 2.2)
            target_gain = max(0.10, 1.0 - amount * excess * 0.90)
        else:
            target_gain = 1.0

        alpha = 0.72 if target_gain < self._gain else 0.22
        next_gain = self._gain + (target_gain - self._gain) * alpha
        curve = np.linspace(self._gain, next_gain, x.size, dtype=np.float32)
        self._gain = float(next_gain)
        return (high32 + low32 * curve).astype(np.float32)


class _DeReverbFilter:
    """Zero-latency room-tail reducer using fast vs slow speech envelope tracking."""

    def __init__(self, sample_rate: int = 48000) -> None:
        self._sr = sample_rate
        self._fast_env = 0.0
        self._slow_env = 0.0
        self._gain = 1.0

    def process(self, x: np.ndarray, amount: float) -> np.ndarray:
        if amount <= 0.01 or x.size == 0:
            return x
        rms = float(np.sqrt(float(np.dot(x, x)) / float(x.size) + 1e-12))
        dt = float(x.size) / float(self._sr)
        a_fast = 1.0 - float(np.exp(-dt / 0.015))
        a_slow = 1.0 - float(np.exp(-dt / 0.220))
        self._fast_env += (rms - self._fast_env) * a_fast
        if rms > self._slow_env:
            self._slow_env += (rms - self._slow_env) * a_fast
        else:
            self._slow_env += (rms - self._slow_env) * a_slow

        # When direct speech drops below decaying room tail, gently pull down the tail
        if self._slow_env > 0.008 and self._fast_env < self._slow_env * 0.72:
            tail_ratio = self._fast_env / (self._slow_env + 1e-6)
            target_gain = max(0.25, 1.0 - amount * (0.72 - tail_ratio) * 1.15)
        else:
            target_gain = 1.0

        next_gain = self._gain + (target_gain - self._gain) * 0.35
        curve = np.linspace(self._gain, next_gain, x.size, dtype=np.float32)
        self._gain = float(next_gain)
        return (x * curve).astype(np.float32)


class _AutoLeveler:
    """Broadcast vocal rider (AGC) targeting -18 dBFS; freezes on silence to avoid pumping noise."""

    def __init__(self, sample_rate: int = 48000) -> None:
        self._sr = sample_rate
        self._gain = 1.0

    def process(self, x: np.ndarray, amount: float) -> np.ndarray:
        if amount <= 0.01 or x.size == 0:
            return x
        rms = float(np.sqrt(float(np.dot(x, x)) / float(x.size) + 1e-12))
        # Freeze gain during silence/room floor (< -38 dBFS) so tails and room noise are never lifted
        if rms < 0.0125:
            target_gain = 1.0 + (self._gain - 1.0) * 0.90
        else:
            target_rms = 0.125  # ~ -18 dBFS studio broadcast target
            desired = target_rms / rms
            # Blend between 1.0 and desired based on amount, clamped to [-9 dB, +10 dB]
            desired = max(0.35, min(3.16, desired))
            target_gain = 1.0 + (desired - 1.0) * amount

        dt = float(x.size) / float(self._sr)
        tau = 0.08 if target_gain < self._gain else 0.35
        alpha = 1.0 - float(np.exp(-dt / tau))
        next_gain = self._gain + (target_gain - self._gain) * alpha
        curve = np.linspace(self._gain, next_gain, x.size, dtype=np.float32)
        self._gain = float(next_gain)
        return (x * curve).astype(np.float32)


def _apply_analog_warmth(x: np.ndarray, amount: float) -> np.ndarray:
    """Soft tube/tape harmonic saturation with automatic level compensation."""
    if amount <= 0.01 or x.size == 0:
        return x
    drive = 1.0 + amount * 2.4
    # Asymmetric soft saturation adds subtle warm 2nd + 3rd harmonics
    saturated = np.tanh(x * drive + 0.06 * amount * (x * x)) / np.tanh(drive)
    return ((1.0 - amount * 0.55) * x + (amount * 0.55) * saturated).astype(np.float32)


class _HysteresisNoiseGate:
    """Broadcast-grade smooth noise gate with hysteresis and -55 dB closed floor."""

    def __init__(self, sample_rate: int = 48000) -> None:
        self._sr = sample_rate
        self._gain = 0.0
        self._is_open = False
        self._hold_samples = 0

    def process(self, x: np.ndarray, threshold_db: float) -> np.ndarray:
        n = x.size
        if n == 0:
            return x
        open_thresh = float(10.0 ** (threshold_db / 20.0))
        close_thresh = float(10.0 ** ((threshold_db - 4.0) / 20.0))
        floor_gain = 0.0018  # -55 dB clean silence floor

        rms = float(np.sqrt(np.mean(x * x) + 1e-12))
        peak = float(np.max(np.abs(x)))
        level = max(rms, peak * 0.5)

        if self._is_open:
            if level < close_thresh:
                if self._hold_samples > 0:
                    self._hold_samples -= n
                else:
                    self._is_open = False
            else:
                self._hold_samples = int(self._sr * 0.14)  # 140ms hold
        else:
            if level >= open_thresh:
                self._is_open = True
                self._hold_samples = int(self._sr * 0.14)

        target_gain = 1.0 if self._is_open else floor_gain
        # 3ms fast attack, 110ms smooth release
        tau_sec = 0.003 if target_gain > self._gain else 0.11
        alpha = min(1.0, float(n) / float(max(1, int(self._sr * tau_sec))))
        next_gain = self._gain + (target_gain - self._gain) * alpha
        curve = np.linspace(self._gain, next_gain, n, dtype=np.float32)
        self._gain = float(next_gain)
        return (x * curve).astype(np.float32)


class _WebRtcVoiceIsolator:
    """Rejects non-voice noise (fans, keyboard, traffic) using WebRTC VAD + harmonic check."""

    _VALID_VAD_RATES = frozenset({8000, 16000, 32000, 48000})

    def __init__(self, sample_rate: int = 48000) -> None:
        self._sr = sample_rate
        self._frame_len = int(sample_rate * 0.01)  # 10ms = 480 samples at 48kHz
        # Pre-allocated flat buffer avoids per-block np.concatenate allocations
        self._buf = np.zeros(max(2048, self._frame_len * 4), dtype=np.int16)
        self._buf_len = 0
        self._gain = 0.001
        self._hold_samples = 0
        self._voice_active = False
        self._vad = None
        if sample_rate in self._VALID_VAD_RATES:
            try:
                import webrtcvad

                self._vad = webrtcvad.Vad(3)
            except Exception:
                self._vad = None

    def process(self, x: np.ndarray, enabled: bool, has_harmonic_pitch: bool = False) -> np.ndarray:
        n = x.size
        if n == 0 or not enabled or self._vad is None:
            return x

        pcm16 = np.clip(x * 32767.0, -32768.0, 32767.0).astype(np.int16)
        if self._buf_len + n > self._buf.size:
            self._buf_len = 0
        if n <= self._buf.size:
            self._buf[self._buf_len : self._buf_len + n] = pcm16
            self._buf_len += n

        detected = False
        offset = 0
        while self._buf_len - offset >= self._frame_len:
            frame = self._buf[offset : offset + self._frame_len]
            offset += self._frame_len
            try:
                if self._vad.is_speech(frame.tobytes(), self._sr):
                    detected = True
            except Exception:
                pass
        if offset > 0:
            rem = self._buf_len - offset
            if rem > 0:
                self._buf[:rem] = self._buf[offset : self._buf_len]
            self._buf_len = rem

        if not detected and has_harmonic_pitch:
            detected = True

        if detected:
            self._voice_active = True
            self._hold_samples = int(self._sr * 0.24)  # 240ms smooth hang-time
        else:
            if self._hold_samples > 0:
                self._hold_samples -= n
            else:
                self._voice_active = False

        target = 1.0 if self._voice_active else 0.001  # -60 dB silence when no human voice
        tau_sec = 0.003 if target > self._gain else 0.10
        alpha = min(1.0, float(n) / float(max(1, int(self._sr * tau_sec))))
        next_gain = self._gain + (target - self._gain) * alpha
        curve = np.linspace(self._gain, next_gain, n, dtype=np.float32)
        self._gain = float(next_gain)
        return (x * curve).astype(np.float32)


class _AdaptiveDenoiser:
    """50% Overlap-Add sqrt-Hann STFT spectral noise suppressor (zero block-edge buzz)."""

    def __init__(self) -> None:
        self._hop = 0
        self._win: np.ndarray | None = None
        self._prev_in: np.ndarray | None = None
        self._prev_out: np.ndarray | None = None
        self._noise_psd: np.ndarray | None = None
        self._prev_gain: np.ndarray | None = None

    def _init_for_hop(self, hop: int) -> None:
        self._hop = hop
        win_len = 2 * hop
        # Periodic Hann window: w[0:hop]^2 + w[hop:2*hop]^2 === 1.0 (COLA-exact)
        hann = 0.5 * (1.0 - np.cos(2.0 * np.pi * np.arange(win_len) / win_len))
        self._win = np.sqrt(hann).astype(np.float32)
        self._prev_in = np.zeros(hop, dtype=np.float32)
        self._prev_out = np.zeros(hop, dtype=np.float32)
        self._noise_psd = None
        self._prev_gain = None

    def process(self, x: np.ndarray, strength: float) -> np.ndarray:
        n = x.size
        if n == 0 or strength <= 0.01:
            return x
        if n != self._hop or self._win is None or self._prev_in is None or self._prev_out is None:
            self._init_for_hop(n)

        assert self._win is not None and self._prev_in is not None and self._prev_out is not None
        frame = np.concatenate([self._prev_in, x])
        self._prev_in = x.copy()

        windowed = frame * self._win
        spec = np.fft.rfft(windowed)
        mag2 = (spec.real * spec.real + spec.imag * spec.imag) + 1e-12

        if self._noise_psd is None or self._noise_psd.size != mag2.size:
            self._noise_psd = mag2.copy()
            self._prev_gain = np.ones_like(mag2, dtype=np.float32)

        is_lower = mag2 < self._noise_psd
        self._noise_psd = np.where(
            is_lower,
            0.85 * self._noise_psd + 0.15 * mag2,
            0.994 * self._noise_psd + 0.006 * mag2,
        )

        # Musical gentle spectral Wiener suppression (prevents underwater/metallic "musical noise")
        alpha = 0.4 + 0.9 * float(strength)
        floor_gain = max(0.22, 1.0 - 0.72 * float(strength))
        snr_post = mag2 / (self._noise_psd + 1e-12)
        gain = np.maximum(floor_gain, 1.0 - alpha / np.maximum(snr_post, 1.0))
        # Smooth across neighboring frequency bins (3-bin kernel) to eliminate spectral ringing
        if gain.size >= 3:
            gain[1:-1] = 0.25 * gain[:-2] + 0.50 * gain[1:-1] + 0.25 * gain[2:]
        gain = (0.78 * self._prev_gain + 0.22 * gain).astype(np.float32)
        self._prev_gain = gain

        synth = np.fft.irfft(spec * gain, n=2 * n).astype(np.float32) * self._win
        out = self._prev_out + synth[:n]
        self._prev_out = synth[n:].copy()
        return out.astype(np.float32)


class _NeuralVoiceIsolator:
    """Real-time neural AI speech-only isolator powered by sherpa-onnx GTCRN (~2ms/block, -43dB noise)."""

    def __init__(self, sample_rate: int = 48000) -> None:
        self._sr = sample_rate
        self._denoiser: Any | None = None
        self.available = False
        self._fifo = np.zeros(16384, dtype=np.float32)
        self._r = 0
        self._w = 0
        self._last_16k = 0.0

        model_path = Path(__file__).resolve().parent.parent / "models" / "gtcrn_simple.onnx"
        if sample_rate == 48000 and model_path.is_file():
            try:
                import sherpa_onnx

                cfg = sherpa_onnx.OnlineSpeechDenoiserConfig(
                    model=sherpa_onnx.OfflineSpeechDenoiserModelConfig(
                        gtcrn=sherpa_onnx.OfflineSpeechDenoiserGtcrnModelConfig(
                            model=str(model_path)
                        ),
                        num_threads=1,
                        provider="cpu",
                    )
                )
                self._denoiser = sherpa_onnx.OnlineSpeechDenoiser(cfg)
                self.available = True
                # Pre-prime 1536 samples (32ms = 2 GTCRN frames @ 48kHz) to eliminate startup dropouts
                self._push_fifo(np.zeros(1536, dtype=np.float32))
            except Exception:
                self._denoiser = None
                self.available = False

    def _fifo_avail(self) -> int:
        return (self._w - self._r) % self._fifo.size

    def _push_fifo(self, samples: np.ndarray) -> None:
        n = samples.size
        cap = self._fifo.size
        if n <= 0 or n >= cap:
            return
        if self._fifo_avail() + n >= cap - 1:
            self._r = (self._r + n) % cap
        first = min(n, cap - self._w)
        self._fifo[self._w : self._w + first] = samples[:first]
        rem = n - first
        if rem > 0:
            self._fifo[0:rem] = samples[first:]
        self._w = (self._w + n) % cap

    def _pop_fifo(self, n: int) -> np.ndarray:
        out = np.zeros(n, dtype=np.float32)
        avail = self._fifo_avail()
        take = min(n, avail)
        if take <= 0:
            return out
        cap = self._fifo.size
        first = min(take, cap - self._r)
        out[:first] = self._fifo[self._r : self._r + first]
        rem = take - first
        if rem > 0:
            out[first:take] = self._fifo[0:rem]
        self._r = (self._r + take) % cap
        return out

    def process(self, x: np.ndarray, strength: float) -> np.ndarray:
        n = x.size
        if n == 0 or not self.available or self._denoiser is None or strength <= 0.01:
            return x

        res = self._denoiser.run(x, self._sr)
        raw_16k = np.asarray(res.samples, dtype=np.float32)
        if raw_16k.size > 0:
            # Smooth 3x upsample (16kHz -> 48kHz) carrying boundary sample for zero clicks
            prev = np.empty(raw_16k.size + 1, dtype=np.float32)
            prev[0] = self._last_16k
            prev[1:] = raw_16k
            self._last_16k = float(raw_16k[-1])

            up = np.empty(raw_16k.size * 3, dtype=np.float32)
            a = prev[:-1]
            b = prev[1:]
            up[0::3] = a * (2.0 / 3.0) + b * (1.0 / 3.0)
            up[1::3] = a * (1.0 / 3.0) + b * (2.0 / 3.0)
            up[2::3] = b
            self._push_fifo(up)

        clean = self._pop_fifo(n)
        if strength >= 0.99:
            return clean
        return (strength * clean + (1.0 - strength) * x).astype(np.float32)


class _SignalsmithPitchShifter:
    """Phase-coherent C++ spectral pitch shifter (Signalsmith Stretch, ~0.74ms/block)."""

    def __init__(self, sample_rate: int = 48000) -> None:
        self._stretch: Any | None = None
        self._fallback = _DualTapPitchShifter(window_samples=1024)
        try:
            import python_stretch as ps  # type: ignore

            s = ps.Signalsmith.Stretch()
            s.preset(1, sample_rate)
            self._stretch = s
        except Exception:
            self._stretch = None

    @property
    def using_signalsmith(self) -> bool:
        return self._stretch is not None

    def process(self, x: np.ndarray, semitones: float) -> np.ndarray:
        if x.size == 0:
            return x
        if self._stretch is None:
            return self._fallback.process(x, semitones)
        self._stretch.setTransposeSemitones(float(semitones))
        out = self._stretch.process(x.reshape(1, -1))
        arr = np.asarray(out, dtype=np.float32).reshape(-1)
        if arr.size != x.size:
            return x.copy()
        return arr


class _DualTapPitchShifter:
    """Low-latency dual-tap delay-line pitch shifter with Hann crossfade."""

    def __init__(self, window_samples: int = 1024) -> None:
        self._win = window_samples
        self._buf_len = window_samples * 4
        self._buf = np.zeros(self._buf_len, dtype=np.float32)
        self._write_idx = 0
        self._phase = 0.0

    def process(self, x: np.ndarray, semitones: float) -> np.ndarray:
        n = x.size
        if n == 0 or abs(semitones) < 0.02:
            # Keep ring buffer warm so re-engaging is click-free
            idx = (self._write_idx + np.arange(n)) % self._buf_len
            self._buf[idx] = x
            self._write_idx = (self._write_idx + n) % self._buf_len
            return x.copy()

        ratio = float(2.0 ** (semitones / 12.0))
        dphase = (1.0 - ratio) / float(self._win)
        idx = (self._write_idx + np.arange(n)) % self._buf_len
        self._buf[idx] = x

        phases1 = (self._phase + dphase * np.arange(n, dtype=np.float64)) % 1.0
        phases2 = (phases1 + 0.5) % 1.0
        self._phase = float((self._phase + dphase * n) % 1.0)

        w_positions = (self._write_idx + np.arange(n, dtype=np.float64)) % self._buf_len
        r1 = (w_positions - phases1 * self._win) % self._buf_len
        r2 = (w_positions - phases2 * self._win) % self._buf_len

        i1 = r1.astype(np.int64)
        f1 = (r1 - i1).astype(np.float32)
        s1 = self._buf[i1] * (1.0 - f1) + self._buf[(i1 + 1) % self._buf_len] * f1

        i2 = r2.astype(np.int64)
        f2 = (r2 - i2).astype(np.float32)
        s2 = self._buf[i2] * (1.0 - f2) + self._buf[(i2 + 1) % self._buf_len] * f2

        w1 = (0.5 * (1.0 - np.cos(2.0 * np.pi * phases1))).astype(np.float32)
        w2 = 1.0 - w1

        self._write_idx = (self._write_idx + n) % self._buf_len
        return (s1 * w1 + s2 * w2).astype(np.float32)


def _detect_pitch_autocorr(buf: np.ndarray, sr: int) -> float:
    rms = float(np.sqrt(np.mean(buf * buf) + 1e-12))
    if rms < 0.012:
        return 0.0
    centered = buf - float(np.mean(buf))
    n = centered.size
    nfft = 1 << (2 * n - 1).bit_length()
    spec = np.fft.rfft(centered, n=nfft)
    acf = np.fft.irfft(spec * np.conj(spec), n=nfft)[:n]
    if acf[0] <= 1e-9:
        return 0.0

    # Vocal F0 range: 75 Hz .. 900 Hz
    min_lag = max(2, int(sr / 900.0))
    max_lag = min(n - 2, int(sr / 75.0))
    if max_lag <= min_lag:
        return 0.0

    seg = acf[min_lag:max_lag]
    peak_idx = int(np.argmax(seg))
    peak_val = float(seg[peak_idx]) / float(acf[0])
    if peak_val < 0.35:
        return 0.0

    lag = min_lag + peak_idx
    # Parabolic interpolation for sub-sample accuracy
    if 1 <= lag < n - 1:
        y0, y1, y2 = float(acf[lag - 1]), float(acf[lag]), float(acf[lag + 1])
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-9:
            lag_refined = lag + 0.5 * (y0 - y2) / denom
            if lag_refined > 0:
                return float(sr) / lag_refined
    return float(sr) / float(lag)


class VocalDspChain:
    def __init__(self, sample_rate: int = 48000) -> None:
        self.sample_rate = sample_rate
        self._snapshot: tuple[ModeConfig, float, bool, bool] = (
            default_mode_config("hat_live"),
            120.0,
            False,
            False,
        )
        self._applied_version = 0
        self._pending_version = 1
        self._fx_env = 1.0  # Smooth 0..1 envelope for click-free Talk/Sing toggle
        self._was_talk_mode = False
        self._raw_rms_ema = 0.05
        self._proc_rms_ema = 0.05

        # Rolling pitch buffer (1024 samples ~= 21.3ms at 48kHz)
        self._pitch_ring = np.zeros(1024, dtype=np.float32)
        self._smoothed_shift: float = 0.0

        # Persistent pedalboard instances updated in-place (zero allocation per block)
        self._hpf = HighpassFilter(cutoff_frequency_hz=100.0)
        self._hpf_board = Pedalboard([self._hpf])
        self._de_hum = _DeHumFilter(sample_rate=sample_rate, base_hz=50.0)
        self._de_plosive = _DePlosiveFilter(sample_rate=sample_rate)
        self._de_reverb = _DeReverbFilter(sample_rate=sample_rate)
        self._neural_isolator = _NeuralVoiceIsolator(sample_rate=sample_rate)
        self._denoiser = _AdaptiveDenoiser()
        self._voice_isolator = _WebRtcVoiceIsolator(sample_rate=sample_rate)
        self._gate = _HysteresisNoiseGate(sample_rate=sample_rate)
        self._leveler = _AutoLeveler(sample_rate=sample_rate)
        self._gain = Gain(gain_db=4.5)
        self._gain_board = Pedalboard([self._gain])

        self._pitch_shifter = _SignalsmithPitchShifter(sample_rate=sample_rate)
        self._external_plugin: Any | None = None
        self._external_plugin_path: str | None = None

        # 5-Band Studio Voice EQ + Air + De-Harsh + De-Esser + Comp + Limiter
        self._eq_low = LowShelfFilter(cutoff_frequency_hz=160.0, gain_db=0.0)
        self._eq_mud = PeakFilter(cutoff_frequency_hz=400.0, gain_db=-1.5, q=1.2)
        self._eq_mid = PeakFilter(cutoff_frequency_hz=1100.0, gain_db=1.0, q=1.0)
        self._eq_presence = PeakFilter(cutoff_frequency_hz=3200.0, gain_db=1.5, q=1.1)
        self._eq_high = HighShelfFilter(cutoff_frequency_hz=8500.0, gain_db=2.0)
        self._eq_air = HighShelfFilter(cutoff_frequency_hz=10500.0, gain_db=0.8)
        self._deharsh = PeakFilter(cutoff_frequency_hz=3500.0, gain_db=-1.0, q=2.2)
        self._deesser = PeakFilter(cutoff_frequency_hz=6800.0, gain_db=-1.5, q=2.5)
        self._comp = Compressor(threshold_db=-18.0, ratio=3.0, attack_ms=8.0, release_ms=80.0)
        self._makeup_gain = Gain(gain_db=3.5)
        self._limiter = Limiter(threshold_db=-1.5, release_ms=70.0)
        self._tone_board = Pedalboard(
            [
                self._eq_low,
                self._eq_mud,
                self._eq_mid,
                self._eq_presence,
                self._eq_high,
                self._eq_air,
                self._deharsh,
                self._deesser,
                self._comp,
                self._makeup_gain,
                self._limiter,
            ]
        )
        self._effective_sat = 0.08

        # True Vang So Karaoke Parallel FX Buses:
        # 1. Echo Bus (warm band-limited stereo repeat delay, 220ms default or BPM-synced)
        self._echo_delay = Delay(delay_seconds=0.220, feedback=0.45, mix=1.0)
        self._echo_hpf = HighpassFilter(cutoff_frequency_hz=120.0)
        self._echo_lpf = LowpassFilter(cutoff_frequency_hz=9500.0)
        self._echo_bus = Pedalboard([self._echo_delay, self._echo_hpf, self._echo_lpf])
        self._echo_level = 0.34
        self._fade_echo_level = 0.34

        # 2. Reverb Bus (22ms Pre-Delay keeps dry lyrics crisp + warm band-limited Hall Reverb)
        self._rev_predelay = Delay(delay_seconds=0.022, feedback=0.0, mix=1.0)
        self._rev_hpf = HighpassFilter(cutoff_frequency_hz=140.0)
        self._reverb = Reverb(
            room_size=0.76, damping=0.52, wet_level=1.0, dry_level=0.0, width=1.0
        )
        self._rev_lpf = LowpassFilter(cutoff_frequency_hz=11000.0)
        self._reverb_bus = Pedalboard(
            [self._rev_predelay, self._rev_hpf, self._reverb, self._rev_lpf]
        )
        self._reverb_level = 0.42
        self._fade_rev_level = 0.42

        # Subtle stereo lushness for singing (auto-disabled when reverb_wet == 0)
        self._chorus = Chorus(rate_hz=0.75, depth=0.10, centre_delay_ms=7.0, feedback=0.0, mix=0.08)
        self._chorus_board = Pedalboard([self._chorus])

        self._apply_params(self._snapshot[0], self._snapshot[1], self._snapshot[2])

    def set_plugin(self, plugin_path: str | None) -> bool:
        if not plugin_path:
            old = self._external_plugin
            self._external_plugin = None
            self._external_plugin_path = None
            del old
            return True
        loaded = load_audio_plugin(plugin_path)
        if loaded is None:
            return False
        old = self._external_plugin
        self._external_plugin = loaded
        self._external_plugin_path = plugin_path
        del old
        return True

    def update_config(
        self,
        config: ModeConfig,
        bpm: float,
        talk_mode: bool = False,
        bypass_ab: bool = False,
    ) -> None:
        cfg_copy = config.model_copy(deep=True)
        clamped_bpm = max(40.0, min(240.0, float(bpm)))
        self._snapshot = (cfg_copy, clamped_bpm, bool(talk_mode), bool(bypass_ab))
        self._pending_version += 1

    def _apply_params(self, cfg: ModeConfig, bpm: float, talk_mode: bool) -> None:
        t = cfg.tone
        s = cfg.space
        style = VOICE_STYLE_OFFSETS.get(t.voice_style, VOICE_STYLE_OFFSETS["neutral"])

        self._gain.gain_db = t.input_gain_db
        self._hpf.cutoff_frequency_hz = t.highpass_hz

        self._eq_low.gain_db = max(-12.0, min(12.0, t.eq_low_db + style["low"]))
        self._eq_mud.gain_db = max(-12.0, min(12.0, t.eq_low_mid_db + style["low_mid"]))
        self._eq_mid.gain_db = max(-12.0, min(12.0, t.eq_mid_db + style["mid"]))
        self._eq_presence.gain_db = max(-12.0, min(12.0, t.eq_presence_db + style["presence"]))
        self._eq_high.gain_db = max(-12.0, min(12.0, t.eq_high_db + style["high"]))
        self._eq_air.gain_db = max(0.0, min(8.0, (t.air_amount + style["air"]) * 6.0))
        self._deharsh.gain_db = -5.5 * t.de_harsh
        self._deesser.gain_db = -6.5 * t.deesser_amount
        self._effective_sat = min(1.0, max(0.0, t.saturation + style["sat"]))

        self._comp.threshold_db = -12.0 - 14.0 * t.compressor_amount
        self._comp.ratio = 1.8 + 4.0 * t.compressor_amount
        self._makeup_gain.gain_db = 1.5 + 4.5 * t.compressor_amount

        delay_ms = bpm_to_delay_ms(bpm, s.delay_division)
        if talk_mode or delay_ms <= 0.0 or s.delay_wet <= 0.0:
            self._echo_level = 0.0
        else:
            self._echo_delay.delay_seconds = delay_ms / 1000.0
            self._echo_delay.feedback = s.delay_feedback
            self._echo_level = s.delay_wet
            self._fade_echo_level = s.delay_wet

        style_map = {
            "room": (0.42, 0.58, 0.85, 0.014),
            "plate": (0.64, 0.42, 0.95, 0.018),
            "hall": (0.82, 0.52, 1.0, 0.024),
        }
        base_size, damping, width, predelay_s = style_map.get(
            s.reverb_style, (0.76, 0.52, 1.0, 0.022)
        )
        self._rev_predelay.delay_seconds = predelay_s
        self._reverb.room_size = max(0.05, min(0.98, base_size * 0.55 + s.reverb_decay * 0.45))
        self._reverb.damping = damping
        self._reverb.width = width
        if talk_mode or s.reverb_wet <= 0.0:
            self._reverb_level = 0.0
            self._chorus.mix = 0.0
        else:
            self._reverb_level = s.reverb_wet
            self._fade_rev_level = s.reverb_wet
            # Subtle lush stereo chorus only when singing with reverb
            self._chorus.mix = min(0.09, s.reverb_wet * 0.22)

    def process_block(self, mono_in: np.ndarray) -> tuple[np.ndarray, PitchTelemetry]:
        x = np.asarray(mono_in, dtype=np.float32).reshape(-1)
        n = x.size
        if n == 0:
            return np.zeros((0, 2), dtype=np.float32), PitchTelemetry(bypassed=True)

        cfg, bpm, talk_mode, bypass_ab = self._snapshot
        ver = self._pending_version
        if ver != self._applied_version:
            self._apply_params(cfg, bpm, talk_mode)
            self._applied_version = ver

        raw_rms = float(np.sqrt(float(np.dot(x, x)) / float(n) + 1e-12))
        if raw_rms > 0.005:
            self._raw_rms_ema = 0.92 * self._raw_rms_ema + 0.08 * raw_rms

        if bypass_ab:
            # Loudness-matched A/B Original comparison (Hold B)
            match_gain = max(0.5, min(4.0, self._proc_rms_ema / max(self._raw_rms_ema, 1e-4)))
            raw_matched = np.clip(x * match_gain, -0.98, 0.98).astype(np.float32)
            out = np.stack([raw_matched, raw_matched], axis=1)
            return out, PitchTelemetry(bypassed=True)

        hp = self._hpf_board(x, self.sample_rate, reset=False)
        hp = self._de_hum.process(hp, cfg.tone.de_hum)
        hp = self._de_plosive.process(hp, cfg.tone.de_plosive)

        use_neural = cfg.tone.voice_only_filter and self._neural_isolator.available
        if use_neural:
            # At >=35% noise reduction, output 100% pure GTCRN voice so raw room/broadband noise never bleeds back in
            neural_strength = (
                1.0
                if cfg.tone.noise_reduction >= 0.35
                else float(cfg.tone.noise_reduction) / 0.35
            )
            denoised = self._neural_isolator.process(hp, neural_strength)
        else:
            denoised = self._denoiser.process(hp, cfg.tone.noise_reduction)

        if cfg.tone.de_reverb > 0.01:
            denoised = self._de_reverb.process(denoised, cfg.tone.de_reverb)

        at = cfg.auto_tune
        at_active = at.enabled and not talk_mode
        # Only run FFT pitch detection when Auto-Tune is ON or fallback WebRTC VAD needs harmonic check
        need_pitch = at_active or (cfg.tone.voice_only_filter and not use_neural)
        if need_pitch:
            if n >= self._pitch_ring.size:
                self._pitch_ring[:] = denoised[-self._pitch_ring.size :]
            else:
                self._pitch_ring[:-n] = self._pitch_ring[n:]
                self._pitch_ring[-n:] = denoised
            f0 = _detect_pitch_autocorr(self._pitch_ring, self.sample_rate)
        else:
            f0 = 0.0

        # Skip redundant WebRTC VAD when Neural GTCRN is already isolating speech
        if cfg.tone.voice_only_filter and not use_neural:
            isolated = self._voice_isolator.process(
                denoised, True, has_harmonic_pitch=(f0 > 0.0)
            )
        else:
            isolated = denoised
        gated = self._gate.process(isolated, cfg.tone.gate_threshold_db)
        leveled = self._leveler.process(gated, cfg.tone.auto_leveler)
        pre = self._gain_board(leveled, self.sample_rate, reset=False)

        # Smooth per-sample envelope for click-free Talk <-> Sing transitions (~25ms)
        target_env = 0.0 if talk_mode else 1.0
        ramp_step = min(1.0, float(n) / float(max(1, int(self.sample_rate * 0.025))))
        next_env = self._fx_env + (target_env - self._fx_env) * ramp_step
        env_curve = np.linspace(self._fx_env, next_env, n, dtype=np.float32)
        self._fx_env = float(next_env)

        plugin = self._external_plugin

        if not at_active:
            self._smoothed_shift *= 0.5
            pitched = pre
            pitch_tel = PitchTelemetry(bypassed=True)
        else:
            if f0 > 0.0:
                q = quantize_pitch_to_scale(f0, at.key, at.scale)
                # Natural vibrato dead-zone (+/- 18 cents) avoids metallic pitch chatter on in-tune singing
                if abs(q.cents_error) < 18.0:
                    target_shift = 0.0
                else:
                    target_shift = max(-3.0, min(3.0, q.semitone_shift))
                alpha = 0.05 + 0.45 * at.retune_speed
                self._smoothed_shift = (
                    (1.0 - alpha) * self._smoothed_shift + alpha * target_shift
                )
                pitch_tel = PitchTelemetry(
                    detected_hz=round(q.input_hz, 1),
                    target_hz=round(q.target_hz, 1),
                    input_note=q.input_note,
                    target_note=q.target_note,
                    cents_error=round(q.cents_error, 1),
                    bypassed=False,
                )
            else:
                self._smoothed_shift *= 0.8
                pitch_tel = PitchTelemetry(bypassed=False)

            if plugin is not None:
                try:
                    wet = plugin(pre, self.sample_rate, reset=False)
                    if wet.size == pre.size:
                        wet_ratio = (1.0 - 0.5 * at.humanize) * env_curve
                        pitched = (
                            wet_ratio * wet.reshape(-1) + (1.0 - wet_ratio) * pre
                        ).astype(np.float32)
                    else:
                        pitched = pre
                except Exception:
                    pitched = pre
            else:
                wet = self._pitch_shifter.process(pre, float(self._smoothed_shift))
                wet_ratio = (1.0 - 0.45 * at.humanize) * env_curve
                pitched = (wet_ratio * wet + (1.0 - wet_ratio) * pre).astype(np.float32)

        warm = _apply_analog_warmth(pitched, self._effective_sat)
        toned = self._tone_board(warm, self.sample_rate, reset=False)
        proc_rms = float(np.sqrt(float(np.dot(toned, toned)) / float(n) + 1e-12))
        if proc_rms > 0.005:
            self._proc_rms_ema = 0.92 * self._proc_rms_ema + 0.08 * proc_rms
        dry_stereo = np.stack([toned, toned], axis=0)

        if talk_mode:
            if self._fx_env > 0.002 and not self._was_talk_mode:
                zeros = np.zeros_like(dry_stereo)
                echo_tail = (
                    self._echo_bus(zeros, self.sample_rate, reset=False) * self._fade_echo_level
                    if self._fade_echo_level > 0.001
                    else 0.0
                )
                rev_tail = (
                    self._reverb_bus(zeros, self.sample_rate, reset=False) * self._fade_rev_level
                    if self._fade_rev_level > 0.001
                    else 0.0
                )
                spaced = dry_stereo + (echo_tail + rev_tail) * env_curve
            else:
                if not self._was_talk_mode:
                    self._echo_bus.reset()
                    self._reverb_bus.reset()
                    self._chorus_board.reset()
                    self._was_talk_mode = True
                spaced = dry_stereo
        else:
            if self._was_talk_mode:
                self._echo_bus.reset()
                self._reverb_bus.reset()
                self._chorus_board.reset()
                self._was_talk_mode = False
            if self._echo_level > 0.001 or self._reverb_level > 0.001:
                body = (
                    self._chorus_board(dry_stereo, self.sample_rate, reset=False)
                    if self._chorus.mix > 0.005
                    else dry_stereo
                )
                echo_wet = (
                    self._echo_bus(dry_stereo, self.sample_rate, reset=False) * self._echo_level
                    if self._echo_level > 0.001
                    else 0.0
                )
                rev_wet = (
                    self._reverb_bus(dry_stereo, self.sample_rate, reset=False) * self._reverb_level
                    if self._reverb_level > 0.001
                    else 0.0
                )
                spaced = body + (echo_wet + rev_wet) * env_curve
            else:
                spaced = dry_stereo

        out = np.nan_to_num(spaced.T, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
        return out, pitch_tel
