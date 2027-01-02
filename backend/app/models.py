from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

ModeName = Literal[
    "hat_live",
    "livestream_giao_vien",
    "livestream_ban_hang",
    "livestream_ca_nhac",
    "podcast",
]
ScaleType = Literal["major", "minor"]
DelayDivision = Literal["off", "1/4", "1/8", "1/8d"]
ReverbStyle = Literal["room", "hall", "plate"]
SoloChannel = Literal["none", "vocal", "music"]
AudioSourceMode = Literal["original", "beat"]
RecordSource = Literal["vocal_only", "master_mix"]
VoiceStyle = Literal["neutral", "broadcast", "warm", "crisp", "clear", "dense"]


class AutoTuneParams(BaseModel):
    enabled: bool = True
    key: str = "C"
    scale: ScaleType = "major"
    retune_speed: float = Field(default=0.55, ge=0.0, le=1.0)
    humanize: float = Field(default=0.35, ge=0.0, le=1.0)
    plugin_path: str | None = None


class SpaceParams(BaseModel):
    reverb_style: ReverbStyle = "plate"
    reverb_wet: float = Field(default=0.28, ge=0.0, le=1.0)
    reverb_decay: float = Field(default=0.55, ge=0.05, le=0.98)
    delay_division: DelayDivision = "1/8d"
    delay_wet: float = Field(default=0.14, ge=0.0, le=1.0)
    delay_feedback: float = Field(default=0.25, ge=0.0, le=0.85)


class ToneParams(BaseModel):
    input_gain_db: float = Field(default=4.5, ge=-12.0, le=24.0)
    highpass_hz: float = Field(default=100.0, ge=20.0, le=300.0)
    gate_threshold_db: float = Field(default=-38.0, ge=-70.0, le=-10.0)
    noise_reduction: float = Field(default=0.45, ge=0.0, le=1.0)
    voice_only_filter: bool = True
    voice_style: VoiceStyle = "neutral"
    de_hum: bool = True
    de_plosive: float = Field(default=0.35, ge=0.0, le=1.0)
    de_reverb: float = Field(default=0.0, ge=0.0, le=1.0)
    auto_leveler: float = Field(default=0.35, ge=0.0, le=1.0)
    eq_low_db: float = Field(default=-1.0, ge=-12.0, le=12.0)
    eq_low_mid_db: float = Field(default=-1.5, ge=-12.0, le=12.0)
    eq_mid_db: float = Field(default=1.5, ge=-12.0, le=12.0)
    eq_presence_db: float = Field(default=1.5, ge=-12.0, le=12.0)
    eq_high_db: float = Field(default=2.0, ge=-12.0, le=12.0)
    compressor_amount: float = Field(default=0.45, ge=0.0, le=1.0)
    deesser_amount: float = Field(default=0.35, ge=0.0, le=1.0)
    de_harsh: float = Field(default=0.20, ge=0.0, le=1.0)
    saturation: float = Field(default=0.08, ge=0.0, le=1.0)
    air_amount: float = Field(default=0.15, ge=0.0, le=1.0)


class MixerParams(BaseModel):
    vocal_volume: float = Field(default=0.85, ge=0.0, le=1.5)
    music_volume: float = Field(default=0.75, ge=0.0, le=1.5)
    master_volume: float = Field(default=0.9, ge=0.0, le=1.5)
    vocal_muted: bool = False
    music_muted: bool = False
    master_muted: bool = False
    solo_channel: SoloChannel = "none"
    mute_mic_in_monitor: bool = False
    record_source: RecordSource = "vocal_only"


class ModeConfig(BaseModel):
    auto_tune: AutoTuneParams = Field(default_factory=AutoTuneParams)
    space: SpaceParams = Field(default_factory=SpaceParams)
    tone: ToneParams = Field(default_factory=ToneParams)
    mixer: MixerParams = Field(default_factory=MixerParams)


class RoutingParams(BaseModel):
    input_device: str | None = None
    monitor_device: str | None = None
    stream_device: str | None = None
    blocksize: int = Field(default=512, ge=64, le=1024)


class RoutingStatus(BaseModel):
    monitor_active: bool = False
    stream_active: bool = False
    input_device: str | None = None
    monitor_device: str | None = None
    stream_device: str | None = None
    blocksize: int = 512
    warning: str | None = None


class TrackInfo(BaseModel):
    video_id: str
    title: str
    channel: str = ""
    thumbnail: str = ""
    duration_sec: float = 0.0
    bpm: float = 120.0
    key: str = "C"
    scale: ScaleType = "major"
    source_mode: AudioSourceMode = "original"
    beat_ready: bool = False
    video_ready: bool = False


class PitchTelemetry(BaseModel):
    detected_hz: float = 0.0
    target_hz: float = 0.0
    input_note: str = "--"
    target_note: str = "--"
    cents_error: float = 0.0
    bypassed: bool = False


class TelemetryFrame(BaseModel):
    vocal_vu: float = 0.0
    music_vu: float = 0.0
    master_vu: float = 0.0
    pitch: PitchTelemetry = Field(default_factory=PitchTelemetry)
    is_playing: bool = False
    clock_sec: float = 0.0
    duration_sec: float = 0.0
    is_recording: bool = False
    record_sec: float = 0.0
    talk_mode: bool = False
    bypass_ab: bool = False


class StudioState(BaseModel):
    active_mode: ModeName = "hat_live"
    config: ModeConfig = Field(default_factory=ModeConfig)
    talk_mode: bool = False
    bypass_ab: bool = False
    routing: RoutingStatus = Field(default_factory=RoutingStatus)
    track: TrackInfo | None = None
    bpm_override: float | None = None
    neural_gtcrn_available: bool = False
