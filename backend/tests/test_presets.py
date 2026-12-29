from pathlib import Path

from app.presets import PresetStore


def test_default_modes_have_expected_fx_flags(tmp_path: Path):
    store = PresetStore(tmp_path / "presets.json")
    hat = store.get_mode("hat_live")
    live = store.get_mode("livestream")
    pod = store.get_mode("podcast")

    assert hat.auto_tune.enabled is True
    assert hat.space.reverb_wet > 0
    assert live.auto_tune.enabled is True
    assert pod.auto_tune.enabled is False
    assert pod.space.reverb_wet == 0.0
    assert pod.space.delay_division == "off"


def test_update_persists_and_reset_restores_default(tmp_path: Path):
    p = tmp_path / "presets.json"
    store = PresetStore(p)
    updated = store.update_mode("hat_live", {"space": {"reverb_wet": 0.65}})
    assert updated.space.reverb_wet == 0.65

    reloaded = PresetStore(p)
    assert reloaded.get_mode("hat_live").space.reverb_wet == 0.65

    reset = reloaded.reset_mode("hat_live")
    assert reset.space.reverb_wet != 0.65
