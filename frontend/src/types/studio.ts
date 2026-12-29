export type ModeName = "hat_live" | "livestream" | "podcast";
export type ScaleType = "major" | "minor";
export type DelayDivision = "off" | "1/4" | "1/8" | "1/8d";
export type ReverbStyle = "room" | "hall" | "plate";
export type SoloChannel = "none" | "vocal" | "music";
export type AudioSourceMode = "original" | "beat";
export type RecordSource = "vocal_only" | "master_mix";

export interface AutoTuneParams {
  enabled: boolean;
  key: string;
  scale: ScaleType;
  retune_speed: number;
  humanize: number;
  plugin_path: string | null;
}

export interface SpaceParams {
  reverb_style: ReverbStyle;
  reverb_wet: number;
  reverb_decay: number;
  delay_division: DelayDivision;
  delay_wet: number;
  delay_feedback: number;
}

export interface ToneParams {
  input_gain_db: number;
  highpass_hz: number;
  gate_threshold_db: number;
  noise_reduction: number;
  voice_only_filter: boolean;
  eq_low_db: number;
  eq_mid_db: number;
  eq_high_db: number;
  compressor_amount: number;
  deesser_amount: number;
}

export interface MixerParams {
  vocal_volume: number;
  music_volume: number;
  master_volume: number;
  vocal_muted: boolean;
  music_muted: boolean;
  master_muted: boolean;
  solo_channel: SoloChannel;
  mute_mic_in_monitor: boolean;
  record_source: RecordSource;
}

export interface ModeConfig {
  auto_tune: AutoTuneParams;
  space: SpaceParams;
  tone: ToneParams;
  mixer: MixerParams;
}

export interface RoutingStatus {
  monitor_active: boolean;
  stream_active: boolean;
  input_device: string | null;
  monitor_device: string | null;
  stream_device: string | null;
  blocksize: number;
  warning: string | null;
}

export interface TrackInfo {
  video_id: string;
  title: string;
  channel: string;
  thumbnail: string;
  duration_sec: number;
  bpm: number;
  key: string;
  scale: ScaleType;
  source_mode: AudioSourceMode;
  beat_ready: boolean;
}

export interface PitchTelemetry {
  detected_hz: number;
  target_hz: number;
  input_note: string;
  target_note: string;
  cents_error: number;
  bypassed: boolean;
}

export interface TelemetryFrame {
  vocal_vu: number;
  music_vu: number;
  master_vu: number;
  pitch: PitchTelemetry;
  is_playing: boolean;
  clock_sec: number;
  duration_sec: number;
  is_recording: boolean;
  record_sec: number;
  talk_mode: boolean;
}

export interface StudioState {
  active_mode: ModeName;
  config: ModeConfig;
  talk_mode: boolean;
  routing: RoutingStatus;
  track: TrackInfo | null;
  bpm_override: number | null;
}

export interface SearchResult {
  video_id: string;
  title: string;
  channel: string;
  duration_sec: number;
  thumbnail: string;
  url: string;
}

export interface AudioDeviceInfo {
  index: number;
  name: string;
  max_input_channels: number;
  max_output_channels: number;
  default_samplerate: number;
}

export interface AudioDevicesResponse {
  inputs: AudioDeviceInfo[];
  outputs: AudioDeviceInfo[];
  blackhole_detected: boolean;
}

export interface PluginInfo {
  name: string;
  path: string;
  format: "AU" | "VST3";
}

export interface RecordingMeta {
  filename: string;
  duration_sec: number;
  size_bytes: number;
  created_at: string;
}
