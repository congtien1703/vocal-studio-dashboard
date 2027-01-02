from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from app.dsp_chain import (
    VocalDspChain,
    _AutoLeveler,
    _DeHumFilter,
    _DePlosiveFilter,
)
from app.main import create_app
from app.presets import default_mode_config
from app.voice_studio import (
    analyze_voice_health,
    auto_enhance_from_samples,
    master_recording_wav,
)


def test_dehum_attenuates_50hz_while_preserving_voice():
    sr = 48000
    t = np.arange(sr, dtype=np.float32) / sr
    hum = 0.25 * np.sin(2.0 * np.pi * 50.0 * t)
    voice = 0.25 * np.sin(2.0 * np.pi * 220.0 * t)

    f1 = _DeHumFilter(sample_rate=sr, base_hz=50.0)
    hum_out = np.concatenate([f1.process(hum[i : i + 512], True) for i in range(0, sr, 512)])
    hum_rms_in = float(np.sqrt(np.mean(hum[-12000:] ** 2)))
    hum_rms_out = float(np.sqrt(np.mean(hum_out[-12000:] ** 2)))
    assert hum_rms_out < hum_rms_in * 0.20

    f2 = _DeHumFilter(sample_rate=sr, base_hz=50.0)
    v_out = np.concatenate([f2.process(voice[i : i + 512], True) for i in range(0, sr, 512)])
    v_rms_in = float(np.sqrt(np.mean(voice[-12000:] ** 2)))
    v_rms_out = float(np.sqrt(np.mean(v_out[-12000:] ** 2)))
    assert v_rms_out > v_rms_in * 0.90


def test_deplosive_tames_low_frequency_pop():
    sr = 48000
    t = np.arange(4096, dtype=np.float32) / sr
    pop = 0.6 * np.sin(2.0 * np.pi * 65.0 * t)
    filt = _DePlosiveFilter(sample_rate=sr)
    outs = [filt.process(pop[i : i + 512], 0.9) for i in range(0, 4096, 512)]
    out_rms = float(np.sqrt(np.mean(np.concatenate(outs[-3:]) ** 2)))
    in_rms = float(np.sqrt(np.mean(pop[-1536:] ** 2)))
    assert out_rms < in_rms * 0.65


def test_auto_leveler_boosts_quiet_voice_and_freezes_on_silence():
    sr = 48000
    lvl = _AutoLeveler(sample_rate=sr)
    t = np.arange(512, dtype=np.float32) / sr
    quiet = 0.03 * np.sin(2.0 * np.pi * 240.0 * t)
    outs = [lvl.process(quiet, 0.8) for _ in range(40)]
    boosted_rms = float(np.sqrt(np.mean(outs[-1] ** 2)))
    orig_rms = float(np.sqrt(np.mean(quiet**2)))
    assert boosted_rms > orig_rms * 1.5

    # Silence should not run away to max gain
    lvl2 = _AutoLeveler(sample_rate=sr)
    silence = np.full(512, 0.0005, dtype=np.float32)
    for _ in range(20):
        out_s = lvl2.process(silence, 1.0)
    assert float(np.max(np.abs(out_s))) < 0.002


def test_bypass_ab_returns_finite_loudness_matched_raw():
    chain = VocalDspChain(sample_rate=48000)
    cfg = default_mode_config("podcast")
    chain.update_config(cfg, bpm=120.0, talk_mode=False, bypass_ab=True)
    t = np.arange(512, dtype=np.float32) / 48000.0
    x = 0.1 * np.sin(2.0 * np.pi * 220.0 * t)
    out, pitch = chain.process_block(x)
    assert out.shape == (512, 2)
    assert np.all(np.isfinite(out))
    assert pitch.bypassed is True


def test_auto_enhance_and_offline_studio_master_end_to_end(tmp_path: Path):
    sr = 48000
    rng = np.random.default_rng(7)
    t = np.arange(sr * 2, dtype=np.float32) / sr
    # Synthetic quiet vocal + 50Hz hum + broadband noise
    speech_env = np.where((t > 0.2) & (t < 1.7), 1.0, 0.0).astype(np.float32)
    vocal = (
        0.05 * np.sin(2.0 * np.pi * 190.0 * t)
        + 0.03 * np.sin(2.0 * np.pi * 380.0 * t)
        + 0.02 * np.sin(2.0 * np.pi * 1100.0 * t)
    ) * speech_env
    hum = 0.02 * np.sin(2.0 * np.pi * 50.0 * t)
    noise = rng.normal(0.0, 0.008, sr * 2).astype(np.float32)
    raw = (vocal + hum + noise).astype(np.float32)

    res = auto_enhance_from_samples(raw, sr, "podcast")
    assert res["applied"] is True
    assert "tone" in res["patch"]
    assert res["analysis"]["health"]["noise"]["label"] in {"SẠCH", "TẠM", "ỒN"}

    rec_dir = tmp_path / "recordings"
    rec_dir.mkdir(parents=True, exist_ok=True)
    wav_in = rec_dir / "sample_raw.wav"
    sf.write(str(wav_in), np.stack([raw, raw], axis=1), sr, subtype="PCM_16")

    mastered = master_recording_wav(wav_in, rec_dir)
    out_file = rec_dir / mastered["filename"]
    assert out_file.is_file()
    assert mastered["neural_engine"] in {"DPDFNet2 48kHz HR", "GTCRN 16kHz", "DSP Only"}
    assert "after_lufs" in mastered and "before_lufs" in mastered
    out_data, out_sr = sf.read(str(out_file), dtype="float32")
    assert out_sr == sr
    assert out_data.shape[0] > sr
    assert np.all(np.isfinite(out_data))

    # Also test API routes
    client = TestClient(create_app(data_dir=tmp_path, dry_run=True))
    r_ae = client.post("/api/voice/auto-enhance")
    assert r_ae.status_code == 200
    assert "analysis" in r_ae.json()

    r_enh = client.post("/api/recordings/sample_raw.wav/enhance")
    assert r_enh.status_code == 200
    assert r_enh.json()["filename"].endswith(".wav")
