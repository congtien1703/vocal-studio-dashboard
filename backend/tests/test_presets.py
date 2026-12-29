from pathlib import Path

from app.presets import MODE_METADATA, PresetStore


def test_default_modes_have_expected_fx_flags(tmp_path: Path):
    store = PresetStore(tmp_path / "presets.json")
    assert len(MODE_METADATA) == 5

    hat = store.get_mode("hat_live")
    gv = store.get_mode("livestream_giao_vien")
    bh = store.get_mode("livestream_ban_hang")
    cn = store.get_mode("livestream_ca_nhac")
    pod = store.get_mode("podcast")

    # Singing modes have Auto-Tune + Reverb
    assert hat.auto_tune.enabled is True
    assert hat.space.reverb_wet > 0
    assert cn.auto_tune.enabled is True

    # Teacher livestream: ultra-clean speech, no reverb/auto-tune, voice-only isolation
    assert gv.auto_tune.enabled is False
    assert gv.space.reverb_wet == 0.0
    assert gv.tone.voice_only_filter is True
    assert gv.mixer.mute_mic_in_monitor is True

    # Sales livestream: high energy compression + stronger noise gate + voice-only
    assert bh.auto_tune.enabled is False
    assert bh.tone.compressor_amount >= 0.7
    assert bh.tone.noise_reduction >= 0.75
    assert bh.tone.voice_only_filter is True

    # Podcast: warm, clean, no reverb/delay
    assert pod.auto_tune.enabled is False
    assert pod.space.reverb_wet == 0.0
    assert pod.space.delay_division == "off"
    assert pod.mixer.record_source == "vocal_only"


def test_update_persists_and_reset_restores_default(tmp_path: Path):
    p = tmp_path / "presets.json"
    store = PresetStore(p)
    updated = store.update_mode("hat_live", {"space": {"reverb_wet": 0.65}})
    assert updated.space.reverb_wet == 0.65

    reloaded = PresetStore(p)
    assert reloaded.get_mode("hat_live").space.reverb_wet == 0.65

    reset = reloaded.reset_mode("hat_live")
    assert reset.space.reverb_wet != 0.65
