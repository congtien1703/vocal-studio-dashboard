from __future__ import annotations

import math
from dataclasses import dataclass

from app.models import DelayDivision, ScaleType

NOTE_NAMES: tuple[str, ...] = (
    "C",
    "C#",
    "D",
    "D#",
    "E",
    "F",
    "F#",
    "G",
    "G#",
    "A",
    "A#",
    "B",
)

_FLAT_ALIASES: dict[str, str] = {
    "DB": "C#",
    "EB": "D#",
    "GB": "F#",
    "AB": "G#",
    "BB": "A#",
}

_SCALE_INTERVALS: dict[ScaleType, tuple[int, ...]] = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
}


@dataclass(frozen=True)
class QuantizedPitch:
    input_hz: float
    target_hz: float
    input_note: str
    target_note: str
    semitone_shift: float
    cents_error: float


def normalize_key(key: str) -> str:
    cleaned = key.strip().upper().replace("♭", "B").replace("♯", "#")
    if cleaned in _FLAT_ALIASES:
        return _FLAT_ALIASES[cleaned]
    if cleaned in NOTE_NAMES:
        return cleaned
    return "C"


def hz_to_midi(freq_hz: float) -> float:
    if freq_hz <= 0.0:
        return 0.0
    return 69.0 + 12.0 * math.log2(freq_hz / 440.0)


def midi_to_hz(midi_note: float) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


def midi_to_note_name(midi_note: int) -> str:
    pc = midi_note % 12
    octave = (midi_note // 12) - 1
    return f"{NOTE_NAMES[pc]}{octave}"


def quantize_pitch_to_scale(
    freq_hz: float, key: str, scale: ScaleType
) -> QuantizedPitch:
    if freq_hz <= 20.0:
        return QuantizedPitch(
            input_hz=freq_hz,
            target_hz=0.0,
            input_note="--",
            target_note="--",
            semitone_shift=0.0,
            cents_error=0.0,
        )

    root_pc = NOTE_NAMES.index(normalize_key(key))
    allowed_pcs = {(root_pc + iv) % 12 for iv in _SCALE_INTERVALS[scale]}

    midi_float = hz_to_midi(freq_hz)
    nearest_chromatic = int(round(midi_float))
    input_note = midi_to_note_name(nearest_chromatic)

    best_midi = nearest_chromatic
    best_dist = float("inf")
    for candidate in range(nearest_chromatic - 3, nearest_chromatic + 4):
        if (candidate % 12) in allowed_pcs:
            dist = abs(candidate - midi_float)
            if dist < best_dist:
                best_dist = dist
                best_midi = candidate

    shift = float(best_midi) - midi_float
    target_hz = midi_to_hz(float(best_midi))
    return QuantizedPitch(
        input_hz=freq_hz,
        target_hz=target_hz,
        input_note=input_note,
        target_note=midi_to_note_name(best_midi),
        semitone_shift=shift,
        cents_error=-shift * 100.0,
    )


def bpm_to_delay_ms(bpm: float, division: DelayDivision) -> float:
    if division == "off" or bpm <= 0.0:
        return 0.0
    quarter_ms = 60000.0 / bpm
    multipliers: dict[DelayDivision, float] = {
        "off": 0.0,
        "1/4": 1.0,
        "1/8": 0.5,
        "1/8d": 0.75,
    }
    raw_ms = quarter_ms * multipliers[division]
    return max(20.0, min(2000.0, raw_ms))
