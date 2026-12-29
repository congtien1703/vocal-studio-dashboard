import pytest

from app.music_theory import bpm_to_delay_ms, quantize_pitch_to_scale


def test_quantize_snaps_off_key_note_into_c_major():
    q = quantize_pitch_to_scale(274.0, "C", "major")
    assert q.target_note == "C4"
    assert abs(q.target_hz - 261.63) < 0.1
    assert q.semitone_shift < 0


def test_quantize_keeps_in_scale_note_stable():
    q = quantize_pitch_to_scale(440.0, "A", "minor")
    assert q.target_note == "A4"
    assert abs(q.semitone_shift) < 0.01


def test_bpm_to_delay_ms_divisions():
    assert bpm_to_delay_ms(120.0, "off") == 0.0
    assert bpm_to_delay_ms(120.0, "1/4") == pytest.approx(500.0)
    assert bpm_to_delay_ms(120.0, "1/8") == pytest.approx(250.0)
    assert bpm_to_delay_ms(120.0, "1/8d") == pytest.approx(375.0)
