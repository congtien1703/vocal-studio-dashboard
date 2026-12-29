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
            auto_tune=AutoTuneParams(enabled=True, retune_speed=0.55, humanize=0.35),
            space=SpaceParams(
                reverb_style="plate",
                reverb_wet=0.28,
                reverb_decay=0.58,
                delay_division="1/8d",
                delay_wet=0.14,
                delay_feedback=0.24,
            ),
            tone=ToneParams(
                input_gain_db=8.0,
                highpass_hz=100.0,
                gate_threshold_db=-36.0,
                noise_reduction=0.65,
                eq_low_db=-0.5,
                eq_mid_db=2.0,
                eq_high_db=2.5,
                compressor_amount=0.50,
                deesser_amount=0.30,
            ),
            mixer=MixerParams(vocal_volume=1.0, music_volume=0.55, master_volume=0.92),
        )
    if mode == "livestream":
        return ModeConfig(
            auto_tune=AutoTuneParams(enabled=True, retune_speed=0.50, humanize=0.40),
            space=SpaceParams(
                reverb_style="room",
                reverb_wet=0.22,
                reverb_decay=0.48,
                delay_division="1/8",
                delay_wet=0.10,
                delay_feedback=0.20,
            ),
            tone=ToneParams(
                input_gain_db=9.0,
                highpass_hz=100.0,
                gate_threshold_db=-34.0,
                noise_reduction=0.72,
                eq_low_db=0.5,
                eq_mid_db=2.0,
                eq_high_db=2.0,
                compressor_amount=0.58,
                deesser_amount=0.35,
            ),
            mixer=MixerParams(vocal_volume=1.0, music_volume=0.50, master_volume=0.92),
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
            input_gain_db=10.0,
            highpass_hz=90.0,
            gate_threshold_db=-32.0,
            noise_reduction=0.80,
            eq_low_db=2.0,
            eq_mid_db=2.0,
            eq_high_db=1.5,
            compressor_amount=0.65,
            deesser_amount=0.40,
        ),
        mixer=MixerParams(
            vocal_volume=1.05,
            music_volume=0.25,
            master_volume=0.92,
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
