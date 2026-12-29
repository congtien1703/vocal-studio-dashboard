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


def default_mode_config(mode: ModeName) -> ModeConfig:
    if mode == "hat_live":
        return ModeConfig(
            auto_tune=AutoTuneParams(enabled=True, retune_speed=0.45, humanize=0.45),
            space=SpaceParams(
                reverb_style="plate",
                reverb_wet=0.26,
                reverb_decay=0.56,
                delay_division="1/8d",
                delay_wet=0.12,
                delay_feedback=0.22,
            ),
            tone=ToneParams(
                input_gain_db=4.5,
                highpass_hz=100.0,
                gate_threshold_db=-38.0,
                noise_reduction=0.45,
                eq_low_db=-1.0,
                eq_mid_db=1.5,
                eq_high_db=2.0,
                compressor_amount=0.45,
                deesser_amount=0.35,
            ),
            mixer=MixerParams(vocal_volume=0.95, music_volume=0.55, master_volume=0.90),
        )
    if mode == "livestream":
        return ModeConfig(
            auto_tune=AutoTuneParams(enabled=True, retune_speed=0.40, humanize=0.50),
            space=SpaceParams(
                reverb_style="room",
                reverb_wet=0.18,
                reverb_decay=0.45,
                delay_division="1/8",
                delay_wet=0.08,
                delay_feedback=0.18,
            ),
            tone=ToneParams(
                input_gain_db=5.5,
                highpass_hz=100.0,
                gate_threshold_db=-36.0,
                noise_reduction=0.55,
                eq_low_db=0.5,
                eq_mid_db=2.0,
                eq_high_db=1.5,
                compressor_amount=0.55,
                deesser_amount=0.35,
            ),
            mixer=MixerParams(vocal_volume=0.95, music_volume=0.48, master_volume=0.90),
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
            highpass_hz=85.0,
            gate_threshold_db=-35.0,
            noise_reduction=0.65,
            eq_low_db=2.0,
            eq_mid_db=1.5,
            eq_high_db=1.0,
            compressor_amount=0.65,
            deesser_amount=0.45,
        ),
        mixer=MixerParams(
            vocal_volume=1.0,
            music_volume=0.22,
            master_volume=0.90,
            mute_mic_in_monitor=True,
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
            "livestream": default_mode_config("livestream"),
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
