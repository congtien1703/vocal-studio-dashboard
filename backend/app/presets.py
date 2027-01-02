from __future__ import annotations

import json
import os
import threading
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
                gate_threshold_db=-36.0,
                noise_reduction=0.65,
                voice_only_filter=True,
                voice_style="clear",
                de_hum=True,
                de_plosive=0.35,
                de_reverb=0.0,
                auto_leveler=0.25,
                eq_low_db=1.5,
                eq_low_mid_db=-1.5,
                eq_mid_db=1.5,
                eq_presence_db=2.0,
                eq_high_db=2.5,
                compressor_amount=0.42,
                deesser_amount=0.30,
                de_harsh=0.20,
                saturation=0.10,
                air_amount=0.22,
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
                voice_style="crisp",
                de_hum=True,
                de_plosive=0.48,
                de_reverb=0.22,
                auto_leveler=0.45,
                eq_low_db=0.5,
                eq_low_mid_db=-1.5,
                eq_mid_db=1.5,
                eq_presence_db=2.5,
                eq_high_db=1.5,
                compressor_amount=0.55,
                deesser_amount=0.42,
                de_harsh=0.25,
                saturation=0.06,
                air_amount=0.15,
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
                highpass_hz=100.0,
                gate_threshold_db=-32.0,
                noise_reduction=0.78,
                voice_only_filter=True,
                voice_style="dense",
                de_hum=True,
                de_plosive=0.55,
                de_reverb=0.28,
                auto_leveler=0.60,
                eq_low_db=1.5,
                eq_low_mid_db=-1.5,
                eq_mid_db=2.0,
                eq_presence_db=2.5,
                eq_high_db=2.0,
                compressor_amount=0.70,
                deesser_amount=0.45,
                de_harsh=0.35,
                saturation=0.12,
                air_amount=0.18,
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
                gate_threshold_db=-36.0,
                noise_reduction=0.65,
                voice_only_filter=True,
                voice_style="warm",
                de_hum=True,
                de_plosive=0.40,
                de_reverb=0.10,
                auto_leveler=0.35,
                eq_low_db=1.0,
                eq_low_mid_db=-1.5,
                eq_mid_db=1.5,
                eq_presence_db=2.0,
                eq_high_db=2.0,
                compressor_amount=0.48,
                deesser_amount=0.35,
                de_harsh=0.22,
                saturation=0.10,
                air_amount=0.18,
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
            voice_style="broadcast",
            de_hum=True,
            de_plosive=0.50,
            de_reverb=0.24,
            auto_leveler=0.55,
            eq_low_db=2.0,
            eq_low_mid_db=-1.5,
            eq_mid_db=1.0,
            eq_presence_db=2.0,
            eq_high_db=1.0,
            compressor_amount=0.62,
            deesser_amount=0.48,
            de_harsh=0.25,
            saturation=0.12,
            air_amount=0.14,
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
        self._lock = threading.Lock()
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

    def _save_unlocked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(self._overrides, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def get_mode(self, mode: ModeName) -> ModeConfig:
        with self._lock:
            base = default_mode_config(mode).model_dump()
            override = self._overrides.get(mode)
            if override:
                base = _deep_merge(base, override)
        return ModeConfig.model_validate(base)

    def update_mode(self, mode: ModeName, patch: dict[str, Any]) -> ModeConfig:
        with self._lock:
            base = default_mode_config(mode).model_dump()
            override = self._overrides.get(mode)
            if override:
                base = _deep_merge(base, override)
            merged = _deep_merge(base, patch)
            validated = ModeConfig.model_validate(merged)
            self._overrides[mode] = validated.model_dump()
            self._save_unlocked()
            return validated

    def reset_mode(self, mode: ModeName) -> ModeConfig:
        with self._lock:
            self._overrides.pop(mode, None)
            self._save_unlocked()
            return default_mode_config(mode)
