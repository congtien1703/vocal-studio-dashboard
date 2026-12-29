from __future__ import annotations

import threading
from typing import Any

import numpy as np
from pedalboard import (
    Compressor,
    Delay,
    Gain,
    HighShelfFilter,
    HighpassFilter,
    LowShelfFilter,
    NoiseGate,
    PeakFilter,
    Pedalboard,
    Reverb,
)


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

from app.models import ModeConfig, PitchTelemetry
from app.music_theory import bpm_to_delay_ms, quantize_pitch_to_scale
from app.plugin_scanner import load_audio_plugin
from app.presets import default_mode_config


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
        self._snapshot: tuple[ModeConfig, float, bool] = (
            default_mode_config("hat_live"),
            120.0,
            False,
        )
        self._applied_version = 0
        self._pending_version = 1
        self._fx_env = 1.0  # Smooth 0..1 envelope for click-free Talk/Sing toggle
        self._was_talk_mode = False

        # Rolling pitch buffer (1024 samples ~= 21.3ms at 48kHz)
        self._pitch_ring = np.zeros(1024, dtype=np.float32)
        self._smoothed_shift: float = 0.0

        # Persistent pedalboard instances updated in-place (zero allocation per block)
        self._gain = Gain(gain_db=0.0)
        self._hpf = HighpassFilter(cutoff_frequency_hz=85.0)
        self._gate = NoiseGate(threshold_db=-45.0, ratio=4.0, attack_ms=4.0, release_ms=90.0)
        self._pre_board = Pedalboard([self._gain, self._hpf, self._gate])

        self._pitch_shifter = _DualTapPitchShifter(window_samples=1024)
        self._external_plugin: Any | None = None
        self._external_plugin_path: str | None = None

        self._eq_low = LowShelfFilter(cutoff_frequency_hz=140.0, gain_db=0.0)
        self._eq_mid = PeakFilter(cutoff_frequency_hz=2600.0, gain_db=1.0, q=1.1)
        self._eq_high = HighShelfFilter(cutoff_frequency_hz=8500.0, gain_db=2.0)
        self._deesser = PeakFilter(cutoff_frequency_hz=6800.0, gain_db=-1.5, q=2.5)
        self._comp = Compressor(threshold_db=-18.0, ratio=3.0, attack_ms=8.0, release_ms=80.0)
        self._tone_board = Pedalboard(
            [self._eq_low, self._eq_mid, self._eq_high, self._deesser, self._comp]
        )

        self._delay = Delay(delay_seconds=0.375, feedback=0.25, mix=0.14)
        self._reverb = Reverb(room_size=0.55, damping=0.45, wet_level=0.28, dry_level=0.85, width=0.9)
        self._space_board = Pedalboard([self._delay, self._reverb])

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
        self, config: ModeConfig, bpm: float, talk_mode: bool = False
    ) -> None:
        cfg_copy = config.model_copy(deep=True)
        clamped_bpm = max(40.0, min(240.0, float(bpm)))
        self._snapshot = (cfg_copy, clamped_bpm, bool(talk_mode))
        self._pending_version += 1

    def _apply_params(self, cfg: ModeConfig, bpm: float, talk_mode: bool) -> None:
        t = cfg.tone
        s = cfg.space

        self._gain.gain_db = t.input_gain_db
        self._hpf.cutoff_frequency_hz = t.highpass_hz
        self._gate.threshold_db = t.gate_threshold_db

        self._eq_low.gain_db = t.eq_low_db
        self._eq_mid.gain_db = t.eq_mid_db
        self._eq_high.gain_db = t.eq_high_db
        self._deesser.gain_db = -6.0 * t.deesser_amount

        self._comp.threshold_db = -10.0 - 18.0 * t.compressor_amount
        self._comp.ratio = 1.5 + 4.5 * t.compressor_amount

        delay_ms = bpm_to_delay_ms(bpm, s.delay_division)
        if talk_mode or delay_ms <= 0.0 or s.delay_wet <= 0.0:
            self._delay.mix = 0.0
        else:
            self._delay.delay_seconds = delay_ms / 1000.0
            self._delay.feedback = s.delay_feedback
            self._delay.mix = s.delay_wet

        style_map = {
            "room": (0.35, 0.60, 0.75),
            "plate": (0.58, 0.35, 0.95),
            "hall": (0.82, 0.45, 1.0),
        }
        base_size, damping, width = style_map.get(s.reverb_style, (0.55, 0.45, 0.9))
        self._reverb.room_size = max(0.05, min(0.98, base_size * 0.5 + s.reverb_decay * 0.5))
        self._reverb.damping = damping
        self._reverb.width = width
        if talk_mode:
            self._reverb.wet_level = 0.0
            self._reverb.dry_level = 1.0
        else:
            self._reverb.wet_level = s.reverb_wet
            self._reverb.dry_level = max(0.5, 1.0 - s.reverb_wet * 0.35)

    def process_block(self, mono_in: np.ndarray) -> tuple[np.ndarray, PitchTelemetry]:
        x = np.asarray(mono_in, dtype=np.float32).reshape(-1)
        n = x.size
        if n == 0:
            return np.zeros((0, 2), dtype=np.float32), PitchTelemetry(bypassed=True)

        cfg, bpm, talk_mode = self._snapshot
        ver = self._pending_version
        if ver != self._applied_version:
            self._apply_params(cfg, bpm, talk_mode)
            self._applied_version = ver

        pre = self._pre_board(x, self.sample_rate, reset=False)

        # Update rolling pitch ring
        if n >= self._pitch_ring.size:
            self._pitch_ring[:] = pre[-self._pitch_ring.size :]
        else:
            self._pitch_ring[:-n] = self._pitch_ring[n:]
            self._pitch_ring[-n:] = pre

        # Smooth per-sample envelope for click-free Talk <-> Sing transitions (~25ms)
        target_env = 0.0 if talk_mode else 1.0
        ramp_step = min(1.0, float(n) / float(max(1, int(self.sample_rate * 0.025))))
        next_env = self._fx_env + (target_env - self._fx_env) * ramp_step
        env_curve = np.linspace(self._fx_env, next_env, n, dtype=np.float32)
        self._fx_env = float(next_env)

        at = cfg.auto_tune
        at_active = at.enabled and not talk_mode
        plugin = self._external_plugin

        if not at_active:
            self._smoothed_shift *= 0.5
            pitched = pre
            pitch_tel = PitchTelemetry(bypassed=True)
        else:
            f0 = _detect_pitch_autocorr(self._pitch_ring, self.sample_rate)
            if f0 > 0.0:
                q = quantize_pitch_to_scale(f0, at.key, at.scale)
                alpha = 0.08 + 0.72 * at.retune_speed
                target_shift = max(-4.0, min(4.0, q.semitone_shift))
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

        toned = self._tone_board(pitched, self.sample_rate, reset=False)
        dry_stereo = np.stack([toned, toned], axis=0)

        if talk_mode:
            # Never feed dry talking speech into delay/reverb tail buffers
            if not self._was_talk_mode:
                self._space_board.reset()
                self._was_talk_mode = True
            spaced = dry_stereo
        else:
            if self._was_talk_mode:
                self._space_board.reset()
                self._was_talk_mode = False
            wet_spaced = self._space_board(dry_stereo, self.sample_rate, reset=False)
            spaced = dry_stereo * (1.0 - env_curve) + wet_spaced * env_curve

        out = np.nan_to_num(spaced.T, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
        return out, pitch_tel
