from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import numpy as np
import sounddevice as sd
import soundfile as sf
from pydantic import BaseModel

from app.dsp_chain import VocalDspChain
from app.models import (
    MixerParams,
    ModeConfig,
    ModeName,
    PitchTelemetry,
    RoutingParams,
    RoutingStatus,
    TelemetryFrame,
)
from app.presets import PresetStore
from app.recorder import AsyncAudioRecorder


class AudioDeviceInfo(BaseModel):
    index: int
    name: str
    max_input_channels: int
    max_output_channels: int
    default_samplerate: float


class AudioDevicesResponse(BaseModel):
    inputs: list[AudioDeviceInfo]
    outputs: list[AudioDeviceInfo]
    blackhole_detected: bool


class StereoRingBuffer:
    """Lock-free single-producer single-consumer stereo float32 ring buffer."""

    def __init__(self, capacity_frames: int = 8192) -> None:
        self._cap = capacity_frames
        self._buf = np.zeros((capacity_frames, 2), dtype=np.float32)
        self._w = 0
        self._r = 0

    def available_read(self) -> int:
        return (self._w - self._r) % self._cap

    def write(self, frames: np.ndarray) -> None:
        n = frames.shape[0]
        if n <= 0 or n >= self._cap:
            return
        # True SPSC: producer NEVER mutates consumer's _r; drop incoming block if full
        avail = self.available_read()
        if avail + n >= self._cap - 1:
            return
        w = self._w
        first = min(n, self._cap - w)
        self._buf[w : w + first] = frames[:first]
        rem = n - first
        if rem > 0:
            self._buf[0:rem] = frames[first:]
        self._w = (w + n) % self._cap

    def read(self, n: int) -> np.ndarray:
        out = np.zeros((n, 2), dtype=np.float32)
        avail = self.available_read()
        take = min(n, avail)
        if take <= 0:
            return out
        r = self._r
        first = min(take, self._cap - r)
        out[:first] = self._buf[r : r + first]
        rem = take - first
        if rem > 0:
            out[first:take] = self._buf[0:rem]
        self._r = (r + take) % self._cap
        return out

    def discard(self, n: int) -> None:
        """Advance read pointer without allocating an output buffer."""
        take = min(max(0, n), self.available_read())
        self._r = (self._r + take) % self._cap


class StudioAudioEngine:
    def __init__(
        self,
        presets: PresetStore,
        recordings_dir: Path,
        sample_rate: int = 48000,
        dry_run: bool = False,
    ) -> None:
        self.presets = presets
        self.sample_rate = sample_rate
        self.dry_run = dry_run
        self.dsp = VocalDspChain(sample_rate=sample_rate)
        self.recorder = AsyncAudioRecorder(recordings_dir, sample_rate=sample_rate)

        self._lock = threading.Lock()
        self._stream_lock = threading.Lock()
        self._active_mode: ModeName = "hat_live"
        self._config: ModeConfig = self.presets.get_mode(self._active_mode)
        self._bpm: float = 120.0
        self._talk_mode: bool = False
        self._bypass_ab: bool = False
        self._track_key: str | None = None
        self._track_scale: str | None = None
        if self._config.auto_tune.plugin_path:
            if not self.dsp.set_plugin(self._config.auto_tune.plugin_path):
                self._config.auto_tune.plugin_path = None
        self.dsp.update_config(self._config, self._bpm, self._talk_mode, self._bypass_ab)

        # Rolling 4-second raw mic capture ring for 1-click Auto-Enhance voice analysis
        self._raw_cap_len = sample_rate * 4
        self._raw_cap_buf = np.zeros(self._raw_cap_len, dtype=np.float32)
        self._raw_cap_pos = 0
        self._raw_cap_filled = 0

        # Track playback state
        self._music_pcm: np.ndarray | None = None
        self._play_pos: int = 0
        self._is_playing: bool = False

        # Streams & routing (DECOUPLED InputStream + OutputStream eliminates macOS cross-device clock crackle!)
        self._input_stream: sd.InputStream | None = None
        self._output_stream: sd.OutputStream | None = None
        self._stream_out: sd.OutputStream | None = None
        self._vocal_ring = StereoRingBuffer(capacity_frames=16384)
        self._stream_ring = StereoRingBuffer(capacity_frames=16384)
        self._routing_status = RoutingStatus()

        # Telemetry
        self._vocal_vu: float = 0.0
        self._music_vu: float = 0.0
        self._master_vu: float = 0.0
        self._last_pitch = PitchTelemetry(bypassed=True)

    @property
    def active_mode(self) -> ModeName:
        return self._active_mode

    @property
    def config(self) -> ModeConfig:
        return self._config

    @property
    def talk_mode(self) -> bool:
        return self._talk_mode

    @property
    def bypass_ab(self) -> bool:
        return self._bypass_ab

    @property
    def routing_status(self) -> RoutingStatus:
        return self._routing_status

    def _apply_track_context_unlocked(self) -> None:
        if self._track_key is not None and self._track_scale is not None:
            self._config.auto_tune.key = self._track_key
            self._config.auto_tune.scale = self._track_scale  # type: ignore[assignment]

    def set_mode(self, mode: ModeName) -> ModeConfig:
        with self._lock:
            self._active_mode = mode
            self._config = self.presets.get_mode(mode)
            self._apply_track_context_unlocked()
            if mode == "podcast":
                self._talk_mode = False
            if self._config.auto_tune.plugin_path != self.dsp._external_plugin_path:
                if not self.dsp.set_plugin(self._config.auto_tune.plugin_path):
                    self._config.auto_tune.plugin_path = None
            self.dsp.update_config(self._config, self._bpm, self._talk_mode, self._bypass_ab)
            return self._config

    def reset_mode(self, mode: ModeName) -> ModeConfig:
        with self._lock:
            cfg = self.presets.reset_mode(mode)
            if self._active_mode == mode:
                self._config = cfg
                self._apply_track_context_unlocked()
                if self._config.auto_tune.plugin_path != self.dsp._external_plugin_path:
                    self.dsp.set_plugin(self._config.auto_tune.plugin_path)
                self.dsp.update_config(self._config, self._bpm, self._talk_mode, self._bypass_ab)
            return self._config if self._active_mode == mode else cfg

    def update_params(self, patch: dict[str, Any]) -> ModeConfig:
        patch = dict(patch)
        talk = patch.pop("talk_mode", None)
        bypass_ab = patch.pop("bypass_ab", None)
        bpm = patch.pop("bpm", None)
        with self._lock:
            # Validate config patch BEFORE mutating any engine state
            if patch:
                new_cfg = self.presets.update_mode(self._active_mode, patch)
            else:
                new_cfg = self._config
            self._config = new_cfg
            if talk is not None:
                self._talk_mode = bool(talk)
            if bypass_ab is not None:
                self._bypass_ab = bool(bypass_ab)
            if bpm is not None:
                self._bpm = max(40.0, min(240.0, float(bpm)))
            at_patch = patch.get("auto_tune")
            if isinstance(at_patch, dict):
                if "key" in at_patch:
                    self._track_key = self._config.auto_tune.key
                if "scale" in at_patch:
                    self._track_scale = self._config.auto_tune.scale
            self.dsp.update_config(self._config, self._bpm, self._talk_mode, self._bypass_ab)
            return self._config

    def set_track_musical_context(self, bpm: float, key: str, scale: str) -> None:
        with self._lock:
            self._bpm = max(40.0, min(240.0, float(bpm)))
            self._track_key = key
            self._track_scale = scale
            self._apply_track_context_unlocked()
            self.dsp.update_config(self._config, self._bpm, self._talk_mode, self._bypass_ab)

    def get_recent_mic_samples(self, seconds: float = 4.0) -> np.ndarray:
        n_want = min(self._raw_cap_len, max(0, int(seconds * self.sample_rate)))
        avail = min(self._raw_cap_filled, n_want)
        if avail <= 0:
            return np.zeros(0, dtype=np.float32)
        pos = self._raw_cap_pos
        start = (pos - avail) % self._raw_cap_len
        if start < pos:
            return self._raw_cap_buf[start:pos].copy()
        return np.concatenate([self._raw_cap_buf[start:], self._raw_cap_buf[:pos]]).copy()

    def list_devices(self) -> AudioDevicesResponse:
        if self.dry_run:
            return AudioDevicesResponse(inputs=[], outputs=[], blackhole_detected=False)
        inputs: list[AudioDeviceInfo] = []
        outputs: list[AudioDeviceInfo] = []
        blackhole = False
        try:
            for idx, dev in enumerate(sd.query_devices()):
                name = str(dev["name"])
                if "blackhole" in name.lower():
                    blackhole = True
                info = AudioDeviceInfo(
                    index=idx,
                    name=name,
                    max_input_channels=int(dev["max_input_channels"]),
                    max_output_channels=int(dev["max_output_channels"]),
                    default_samplerate=float(dev["default_samplerate"]),
                )
                if info.max_input_channels > 0:
                    inputs.append(info)
                if info.max_output_channels > 0:
                    outputs.append(info)
        except Exception:
            pass
        return AudioDevicesResponse(
            inputs=inputs, outputs=outputs, blackhole_detected=blackhole
        )

    @staticmethod
    def _check_macos_mic_denied() -> bool:
        try:
            import AVFoundation  # type: ignore

            status = AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(
                AVFoundation.AVMediaTypeAudio
            )
            return int(status) in (1, 2)  # Restricted or Denied
        except Exception:
            return False

    def start_streams(self, routing: RoutingParams) -> RoutingStatus:
        with self._stream_lock:
            return self._start_streams_locked(routing)

    def _start_streams_locked(self, routing: RoutingParams) -> RoutingStatus:
        self._stop_streams_locked()
        warnings: list[str] = []

        if self.dry_run:
            if routing.input_device:
                warnings.append(
                    f"Input device '{routing.input_device}' not found (dry-run mode)."
                )
            if routing.monitor_device:
                warnings.append(
                    f"Monitor device '{routing.monitor_device}' not found (dry-run mode)."
                )
            if routing.stream_device:
                warnings.append(
                    f"Stream device '{routing.stream_device}' not found (dry-run mode)."
                )
            self._routing_status = RoutingStatus(
                monitor_active=False,
                stream_active=False,
                input_device=None,
                monitor_device=None,
                stream_device=None,
                blocksize=routing.blocksize,
                warning=" ".join(warnings) if warnings else None,
            )
            return self._routing_status

        if self._check_macos_mic_denied():
            warnings.append(
                "macOS đang chặn quyền Micro của Vocal Studio! Vào System Settings → Privacy & Security → Microphone để bật Vocal Studio."
            )

        devs = self.list_devices()

        def _pick(name: str | None, pool: list[AudioDeviceInfo]) -> int | None:
            if not name:
                return None
            for d in pool:
                if d.name == name:
                    return d.index
            for d in pool:
                if name.lower() in d.name.lower():
                    return d.index
            return None

        in_idx = _pick(routing.input_device, devs.inputs)
        mon_idx = _pick(routing.monitor_device, devs.outputs)
        str_idx = _pick(routing.stream_device, devs.outputs)

        resolved_in = routing.input_device if in_idx is not None else None
        resolved_mon = routing.monitor_device if mon_idx is not None else None

        if routing.input_device and in_idx is None:
            warnings.append(
                f"Không tìm thấy micro '{routing.input_device}', đang dùng micro mặc định."
            )
        if routing.monitor_device and mon_idx is None:
            warnings.append(
                f"Không tìm thấy tai nghe '{routing.monitor_device}', đang dùng loa mặc định."
            )
        if routing.stream_device and str_idx is None:
            warnings.append(
                f"Không tìm thấy thiết bị livestream '{routing.stream_device}'. Cài bằng: brew install blackhole-2ch"
            )

        monitor_active = False
        stream_active = False
        self._vocal_ring = StereoRingBuffer(capacity_frames=16384)

        # 1. Open Monitor OutputStream on its own native hardware clock (crystal-clear music + vocal)
        try:
            self._output_stream = sd.OutputStream(
                samplerate=self.sample_rate,
                blocksize=routing.blocksize,
                device=mon_idx,
                channels=2,
                dtype="float32",
                latency="low",
                callback=self._monitor_out_callback,
            )
            self._output_stream.start()
            monitor_active = True
        except Exception as exc:
            warnings.append(f"Không thể mở loa/tai nghe: {exc}")
            self._output_stream = None

        # 2. Open Mic InputStream independently on the mic's own clock (zero USB vs Built-in clock slip!)
        try:
            self._input_stream = sd.InputStream(
                samplerate=self.sample_rate,
                blocksize=routing.blocksize,
                device=in_idx,
                channels=1,
                dtype="float32",
                latency="low",
                callback=self._mic_in_callback,
            )
            self._input_stream.start()
        except Exception as exc:
            warnings.append(f"Không thể mở micro ({exc}) — nhạc nền vẫn phát bình thường.")
            self._input_stream = None

        # 3. Optional Stream OutputStream (BlackHole 2ch for OBS / TikTok Live)
        if str_idx is not None:
            try:
                self._stream_ring = StereoRingBuffer(capacity_frames=16384)
                self._stream_out = sd.OutputStream(
                    samplerate=self.sample_rate,
                    blocksize=routing.blocksize,
                    device=str_idx,
                    channels=2,
                    dtype="float32",
                    latency="low",
                    callback=self._stream_out_callback,
                )
                self._stream_out.start()
                stream_active = True
            except Exception as exc:
                warnings.append(f"Không thể mở luồng livestream: {exc}")
                self._stream_out = None

        self._routing_status = RoutingStatus(
            monitor_active=monitor_active,
            stream_active=stream_active,
            input_device=resolved_in,
            monitor_device=resolved_mon,
            stream_device=routing.stream_device if stream_active else None,
            blocksize=routing.blocksize,
            warning=" ".join(warnings) if warnings else None,
        )
        return self._routing_status

    def stop_streams(self) -> None:
        with self._stream_lock:
            self._stop_streams_locked()

    def _stop_streams_locked(self) -> None:
        for stream_attr in ("_input_stream", "_output_stream", "_stream_out"):
            st = getattr(self, stream_attr, None)
            if st is not None:
                try:
                    st.stop()
                    st.close()
                except Exception:
                    pass
                setattr(self, stream_attr, None)

    def load_pcm(self, wav_path: Path) -> float:
        return self.swap_pcm(wav_path, preserve_position=False)

    def swap_pcm(self, wav_path: Path, preserve_position: bool = True) -> float:
        audio, sr = sf.read(str(wav_path), dtype="float32", always_2d=True)
        if audio.shape[1] == 1:
            audio = np.repeat(audio, 2, axis=1)
        elif audio.shape[1] > 2:
            audio = audio[:, :2]
        pcm = np.ascontiguousarray(audio, dtype=np.float32)
        with self._lock:
            if preserve_position:
                clamped_pos = max(0, min(pcm.shape[0], self._play_pos))
                self._music_pcm = pcm
                self._play_pos = clamped_pos
            else:
                self._is_playing = False
                self._play_pos = 0
                self._music_pcm = pcm
        return round(float(pcm.shape[0]) / float(sr or self.sample_rate), 2)

    def play(self) -> None:
        with self._lock:
            if self._music_pcm is not None:
                if self._play_pos >= self._music_pcm.shape[0]:
                    self._play_pos = 0
                self._is_playing = True

    def pause(self) -> None:
        with self._lock:
            self._is_playing = False

    def seek(self, seconds: float) -> float:
        with self._lock:
            if self._music_pcm is None:
                return 0.0
            target = max(0, min(self._music_pcm.shape[0], int(seconds * self.sample_rate)))
            self._play_pos = target
            return round(float(self._play_pos) / float(self.sample_rate), 3)

    def get_clock_seconds(self) -> float:
        return round(float(self._play_pos) / float(self.sample_rate), 3)

    def get_duration_seconds(self) -> float:
        pcm = self._music_pcm
        if pcm is None:
            return 0.0
        return round(float(pcm.shape[0]) / float(self.sample_rate), 2)

    @staticmethod
    def _soft_limit(x: np.ndarray) -> np.ndarray:
        # Fast path: zero extra allocations when signal has headroom (<= 0.85)
        if x.size == 0 or float(np.max(np.abs(x))) <= 0.85:
            return x.astype(np.float32, copy=False)
        ax = np.abs(x)
        return np.where(
            ax <= 0.85,
            x,
            np.sign(x) * (0.85 + 0.13 * np.tanh((ax - 0.85) / 0.13)),
        ).astype(np.float32)

    @staticmethod
    def _rms_vu(buf: np.ndarray) -> float:
        flat = buf.reshape(-1)
        if flat.size == 0:
            return 0.0
        rms = float(np.sqrt(float(np.dot(flat, flat)) / float(flat.size) + 1e-12))
        return min(1.0, rms * 3.0)

    @staticmethod
    def mix_buses(
        vocal_stereo: np.ndarray,
        music_stereo: np.ndarray,
        mixer: MixerParams,
    ) -> tuple[np.ndarray, np.ndarray]:
        v_gain = 0.0 if mixer.vocal_muted else mixer.vocal_volume
        m_gain = 0.0 if mixer.music_muted else mixer.music_volume
        master_gain = 0.0 if mixer.master_muted else mixer.master_volume

        v_scaled = vocal_stereo * v_gain
        m_scaled = music_stereo * m_gain

        # Stream bus is ALWAYS clean Master Mix (unaffected by Monitor-only Solo or Mute Mic in Monitor)
        stream_raw = (v_scaled + m_scaled) * master_gain
        stream_out = StudioAudioEngine._soft_limit(stream_raw)

        # Monitor bus respects Monitor-only Solo and Mute Mic in Monitor
        mon_v = np.zeros_like(v_scaled) if mixer.mute_mic_in_monitor else v_scaled
        mon_m = m_scaled
        if mixer.solo_channel == "vocal":
            mon_m = np.zeros_like(m_scaled)
        elif mixer.solo_channel == "music":
            mon_v = np.zeros_like(v_scaled)

        mon_raw = (mon_v + mon_m) * master_gain
        mon_out = StudioAudioEngine._soft_limit(mon_raw)
        return mon_out, stream_out

    @staticmethod
    def select_record_block(
        vocal_stereo: np.ndarray,
        music_stereo: np.ndarray,
        mixer: MixerParams,
    ) -> np.ndarray:
        v_gain = 0.0 if mixer.vocal_muted else mixer.vocal_volume
        master_gain = 0.0 if mixer.master_muted else mixer.master_volume
        if mixer.record_source == "vocal_only":
            return StudioAudioEngine._soft_limit(vocal_stereo * v_gain * master_gain)
        m_gain = 0.0 if mixer.music_muted else mixer.music_volume
        return StudioAudioEngine._soft_limit(
            (vocal_stereo * v_gain + music_stereo * m_gain) * master_gain
        )

    def _read_music_block(self, frames: int) -> np.ndarray:
        pcm = self._music_pcm
        if pcm is None or not self._is_playing:
            return np.zeros((frames, 2), dtype=np.float32)
        pos = self._play_pos
        end = pos + frames
        total = pcm.shape[0]
        if pos >= total:
            self._is_playing = False
            return np.zeros((frames, 2), dtype=np.float32)
        if end <= total:
            block = pcm[pos:end]
            self._play_pos = end
            return block
        out = np.zeros((frames, 2), dtype=np.float32)
        rem = total - pos
        out[:rem] = pcm[pos:total]
        self._play_pos = total
        self._is_playing = False
        return out

    def _mic_in_callback(
        self,
        indata: np.ndarray,
        frames: int,
        _time_info: Any,
        _status: sd.CallbackFlags,
    ) -> None:
        mono_in = indata[:, 0] if indata.ndim > 1 else indata
        # Store raw mic audio into rolling 4s ring for 1-click Auto-Enhance
        n = mono_in.size
        if 0 < n <= self._raw_cap_len:
            p = self._raw_cap_pos
            first = min(n, self._raw_cap_len - p)
            self._raw_cap_buf[p : p + first] = mono_in[:first]
            rem = n - first
            if rem > 0:
                self._raw_cap_buf[0:rem] = mono_in[first:]
            self._raw_cap_pos = (p + n) % self._raw_cap_len
            self._raw_cap_filled = min(self._raw_cap_len, self._raw_cap_filled + n)
        vocal_stereo, pitch = self.dsp.process_block(mono_in)
        self._vocal_ring.write(vocal_stereo)
        self._vocal_vu = self._rms_vu(vocal_stereo)
        self._last_pitch = pitch

    def _monitor_out_callback(
        self,
        outdata: np.ndarray,
        frames: int,
        _time_info: Any,
        _status: sd.CallbackFlags,
    ) -> None:
        if self._input_stream is not None:
            # Keep vocal ring latency tight without allocating discard buffers
            avail = self._vocal_ring.available_read()
            if avail > frames * 6:
                self._vocal_ring.discard(avail - frames * 2)
            vocal_stereo = self._vocal_ring.read(frames)
        else:
            vocal_stereo = np.zeros((frames, 2), dtype=np.float32)
            self._vocal_vu = 0.0

        music_stereo = self._read_music_block(frames)
        mon_out, stream_out = self.mix_buses(
            vocal_stereo, music_stereo, self._config.mixer
        )

        outdata[:] = mon_out
        if self._stream_out is not None:
            self._stream_ring.write(stream_out)

        if self.recorder.is_recording:
            rec_block = self.select_record_block(
                vocal_stereo, music_stereo, self._config.mixer
            )
            self.recorder.push_block(rec_block)

        self._music_vu = self._rms_vu(music_stereo)
        self._master_vu = self._rms_vu(stream_out)

    def _stream_out_callback(
        self,
        outdata: np.ndarray,
        frames: int,
        _time_info: Any,
        _status: sd.CallbackFlags,
    ) -> None:
        outdata[:] = self._stream_ring.read(frames)

    def get_telemetry(self) -> TelemetryFrame:
        return TelemetryFrame(
            vocal_vu=round(self._vocal_vu, 3),
            music_vu=round(self._music_vu, 3),
            master_vu=round(self._master_vu, 3),
            pitch=self._last_pitch,
            is_playing=self._is_playing,
            clock_sec=self.get_clock_seconds(),
            duration_sec=self.get_duration_seconds(),
            is_recording=self.recorder.is_recording,
            record_sec=round(self.recorder.elapsed_sec, 1),
            talk_mode=self._talk_mode,
            bypass_ab=self._bypass_ab,
        )
