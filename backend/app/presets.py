from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.models import (
    AutoTuneParams,
    MixerParams,
    ModeConfig,
    ModeName,
    SpaceParams,
    ToneParams,
)

MODE_METADATA: list[dict[str, str]] = [
    {
        "id": "hat_live",
        "label": "Hát Karaoke",
        "desc": "Chuẩn vang số X5/JBL: Echo nhại mượt + Hall Reverb bay bổng 48kHz",
    },
    {
        "id": "livestream_giao_vien",
        "label": "Giảng Dạy (Thầy Cô)",
        "desc": "Rõ chữ, êm tai học viên, cắt sạch tiếng quạt/gõ phím",
    },
    {
        "id": "livestream_ban_hang",
        "label": "Bán Hàng (Chốt Đơn)",
        "desc": "Giọng dày có lực, nén chống vỡ khi hô to, lọc ồn gắt",
    },
    {
        "id": "livestream_ca_nhac",
        "label": "Live Ca Nhạc",
        "desc": "Vừa giao lưu (phím T) vừa hát Auto-Tune đẩy sang OBS",
    },
    {
        "id": "podcast",
        "label": "Podcast / Thu Âm",
        "desc": "Giọng trầm ấm chuẩn phát thanh, sạch tuyệt đối",
    },
]


def default_mode_config(mode: ModeName) -> ModeConfig:
    if mode == "hat_live":
        return ModeConfig(
            auto_tune=AutoTuneParams(enabled=True, retune_speed=0.28, humanize=0.68),
            space=SpaceParams(
                reverb_style="hall",
                reverb_wet=0.42,
                reverb_decay=0.72,
                delay_division="1/8",
                delay_wet=0.34,
                delay_feedback=0.46,
            ),
            tone=ToneParams(
                input_gain_db=5.5,
                highpass_hz=85.0,
                gate_threshold_db=-35.0,
                noise_reduction=0.25,
                voice_only_filter=False,
                eq_low_db=1.5,
                eq_mid_db=2.0,
                eq_high_db=3.0,
                compressor_amount=0.42,
                deesser_amount=0.30,
            ),
            mixer=MixerParams(
                vocal_volume=1.0,
                music_volume=0.50,
                master_volume=0.92,
                record_source="master_mix",
            ),
        )
    if mode == "livestream_giao_vien":
        return ModeConfig(
            auto_tune=AutoTuneParams(enabled=False, retune_speed=0.0, humanize=1.0),
            space=SpaceParams(
                reverb_style="room",
                reverb_wet=0.0,
                reverb_decay=0.20,
                delay_division="off",
                delay_wet=0.0,
                delay_feedback=0.0,
            ),
            tone=ToneParams(
                input_gain_db=6.0,
                highpass_hz=95.0,
                gate_threshold_db=-35.0,
                noise_reduction=0.72,
                voice_only_filter=True,
                eq_low_db=0.5,
                eq_mid_db=2.5,
                eq_high_db=1.5,
                compressor_amount=0.60,
                deesser_amount=0.45,
            ),
            mixer=MixerParams(
                vocal_volume=1.0,
                music_volume=0.18,
                master_volume=0.90,
                mute_mic_in_monitor=True,
                record_source="vocal_only",
            ),
        )
    if mode == "livestream_ban_hang":
        return ModeConfig(
            auto_tune=AutoTuneParams(enabled=False, retune_speed=0.0, humanize=1.0),
            space=SpaceParams(
                reverb_style="room",
                reverb_wet=0.06,
                reverb_decay=0.25,
                delay_division="off",
                delay_wet=0.0,
                delay_feedback=0.0,
            ),
            tone=ToneParams(
                input_gain_db=7.0,
                highpass_hz=105.0,
                gate_threshold_db=-32.0,
                noise_reduction=0.78,
                voice_only_filter=True,
                eq_low_db=1.5,
                eq_mid_db=2.5,
                eq_high_db=2.5,
                compressor_amount=0.72,
                deesser_amount=0.45,
            ),
            mixer=MixerParams(
                vocal_volume=1.05,
                music_volume=0.32,
                master_volume=0.92,
                mute_mic_in_monitor=True,
                record_source="vocal_only",
            ),
        )
    if mode == "livestream_ca_nhac":
        return ModeConfig(
            auto_tune=AutoTuneParams(enabled=True, retune_speed=0.28, humanize=0.68),
            space=SpaceParams(
                reverb_style="hall",
                reverb_wet=0.34,
                reverb_decay=0.64,
                delay_division="1/8",
                delay_wet=0.24,
                delay_feedback=0.38,
            ),
            tone=ToneParams(
                input_gain_db=5.5,
                highpass_hz=90.0,
                gate_threshold_db=-42.0,
                noise_reduction=0.30,
                voice_only_filter=False,
                eq_low_db=1.0,
                eq_mid_db=2.0,
                eq_high_db=2.5,
                compressor_amount=0.48,
                deesser_amount=0.35,
            ),
            mixer=MixerParams(
                vocal_volume=1.0,
                music_volume=0.48,
                master_volume=0.92,
                record_source="master_mix",
            ),
        )
    return ModeConfig(
        auto_tune=AutoTuneParams(enabled=False, retune_speed=0.0, humanize=1.0),
        space=SpaceParams(
            reverb_style="room",
            reverb_wet=0.0,
            reverb_decay=0.20,
            delay_division="off",
            delay_wet=0.0,
            delay_feedback=0.0,
        ),
        tone=ToneParams(
            input_gain_db=6.5,
            highpass_hz=80.0,
            gate_threshold_db=-36.0,
            noise_reduction=0.70,
            voice_only_filter=True,
            eq_low_db=2.5,
            eq_mid_db=1.5,
            eq_high_db=1.0,
            compressor_amount=0.65,
            deesser_amount=0.50,
        ),
        mixer=MixerParams(
            vocal_volume=1.0,
            music_volume=0.15,
            master_volume=0.90,
            mute_mic_in_monitor=True,
            record_source="vocal_only",
        ),
    )


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, val in patch.items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], val)
        else:
            out[key] = val
    return out


class PresetStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._overrides: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._overrides = data
        except (OSError, json.JSONDecodeError):
            self._overrides = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._overrides, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def list_defaults(self) -> dict[ModeName, ModeConfig]:
        return {
            "hat_live": default_mode_config("hat_live"),
            "livestream_giao_vien": default_mode_config("livestream_giao_vien"),
            "livestream_ban_hang": default_mode_config("livestream_ban_hang"),
            "livestream_ca_nhac": default_mode_config("livestream_ca_nhac"),
            "podcast": default_mode_config("podcast"),
        }

    def get_mode(self, mode: ModeName) -> ModeConfig:
        base = default_mode_config(mode).model_dump()
        override = self._overrides.get(mode)
        if override:
            base = _deep_merge(base, override)
        return ModeConfig.model_validate(base)

    def update_mode(self, mode: ModeName, patch: dict[str, Any]) -> ModeConfig:
        current = self.get_mode(mode).model_dump()
        merged = _deep_merge(current, patch)
        validated = ModeConfig.model_validate(merged)
        self._overrides[mode] = validated.model_dump()
        self._save()
        return validated

    def reset_mode(self, mode: ModeName) -> ModeConfig:
        self._overrides.pop(mode, None)
        self._save()
        return default_mode_config(mode)
