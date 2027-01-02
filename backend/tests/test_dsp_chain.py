import time
import numpy as np

from app.dsp_chain import VocalDspChain
from app.presets import default_mode_config


def test_dsp_chain_processes_block_fast_and_finite():
    chain = VocalDspChain(sample_rate=48000)
    chain.update_config(default_mode_config("hat_live"), bpm=120.0, talk_mode=False)
    t = np.arange(256, dtype=np.float32) / 48000.0
    sig = 0.25 * np.sin(2 * np.pi * 274.0 * t).astype(np.float32)

    # Warm up 1 block (C++ pedalboard buffer allocation), then measure steady-state speed
    chain.process_block(sig)
    t0 = time.perf_counter()
    out, pitch = chain.process_block(sig)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert out.shape == (256, 2)
    assert np.all(np.isfinite(out))
    assert elapsed_ms < 5.0


def test_talk_mode_bypasses_reverb_and_autotune_without_nans():
    chain = VocalDspChain(sample_rate=48000)
    cfg = default_mode_config("livestream_ca_nhac")
    chain.update_config(cfg, bpm=120.0, talk_mode=True)
    sig = 0.2 * np.sin(
        2 * np.pi * 220.0 * np.arange(512, dtype=np.float32) / 48000.0
    ).astype(np.float32)

    out, pitch = chain.process_block(sig)
    assert out.shape == (512, 2)
    assert np.all(np.isfinite(out))
    assert pitch.bypassed is True


def test_talk_mode_does_not_blast_stale_speech_into_reverb_when_resuming_sing():
    chain = VocalDspChain(sample_rate=48000)
    cfg = default_mode_config("livestream_ca_nhac")
    chain.update_config(cfg, bpm=120.0, talk_mode=True)

    # Feed loud speech during talk_mode=True
    t = np.arange(256, dtype=np.float32) / 48000.0
    speech = 0.5 * np.sin(2 * np.pi * 220.0 * t).astype(np.float32)
    for _ in range(40):
        chain.process_block(speech)

    # Pause ~106ms (20 blocks) to flush neural GTCRN 1536-sample FIFO + gate release, then switch back to sing mode
    silence = np.zeros(256, dtype=np.float32)
    for _ in range(20):
        chain.process_block(silence)
    chain.update_config(cfg, bpm=120.0, talk_mode=False)
    tail_peak = 0.0
    for _ in range(10):
        out, _ = chain.process_block(silence)
        tail_peak = max(tail_peak, float(np.max(np.abs(out))))
    assert tail_peak < 0.015


def test_noise_gate_and_denoise_suppresses_room_noise_while_boosting_voice():
    rng = np.random.default_rng(42)
    chain = VocalDspChain(sample_rate=48000)
    cfg = default_mode_config("hat_live")
    assert hasattr(cfg.tone, "noise_reduction")
    assert 0.0 <= cfg.tone.noise_reduction <= 1.0
    chain.update_config(cfg, bpm=120.0, talk_mode=True)

    # Simulate AKG Ara room noise floor (~ -43 dBFS, rms=0.007)
    noise_blocks = []
    for _ in range(30):
        noise = rng.normal(0.0, 0.007, 256).astype(np.float32)
        out, _ = chain.process_block(noise)
        noise_blocks.append(out)
    steady_noise_rms = float(np.sqrt(np.mean(np.concatenate(noise_blocks[-10:]) ** 2)))
    assert steady_noise_rms < 0.004

    # Simulate normal singing voice (~ -20 dBFS, rms=0.10) — should come out strong & present
    t = np.arange(256, dtype=np.float32) / 48000.0
    voice_blocks = []
    for i in range(30):
        phase = i * 256 / 48000.0
        voice = (0.14 * np.sin(2 * np.pi * 261.63 * (t + phase))).astype(np.float32)
        out, _ = chain.process_block(voice)
        voice_blocks.append(out)
    steady_voice_rms = float(np.sqrt(np.mean(np.concatenate(voice_blocks[-10:]) ** 2)))
    assert steady_voice_rms > 0.14


def test_adaptive_denoiser_has_no_block_boundary_buzz():
    from app.dsp_chain import _AdaptiveDenoiser

    t = np.arange(256 * 20, dtype=np.float32) / 48000.0
    sine = 0.2 * np.sin(2 * np.pi * 261.63 * t).astype(np.float32)
    denoiser = _AdaptiveDenoiser()
    out = np.concatenate(
        [denoiser.process(sine[i : i + 256], 0.65) for i in range(0, len(sine), 256)]
    )
    # Skip first 2 warmup blocks, check steady-state block boundary smoothness
    steady = out[512:]
    diffs = np.abs(np.diff(steady))
    edge_diffs = diffs[255::256]
    inner_diffs = np.delete(diffs, np.arange(255, len(diffs), 256))
    assert float(edge_diffs.max()) <= float(inner_diffs.max()) * 1.35


def test_voice_isolator_rejects_loud_broadband_noise():
    rng = np.random.default_rng(123)
    chain = VocalDspChain(sample_rate=48000)
    cfg = default_mode_config("podcast")
    assert cfg.tone.voice_only_filter is True
    chain.update_config(cfg, bpm=120.0, talk_mode=True)

    # Loud non-voice broadband noise (-20 dBFS, far louder than amplitude gate -35 dB)
    outs = []
    for _ in range(40):
        loud_noise = rng.normal(0.0, 0.08, 512).astype(np.float32)
        out, _ = chain.process_block(loud_noise)
        outs.append(out)
    steady_rms = float(np.sqrt(np.mean(np.concatenate(outs[-10:]) ** 2)))
    assert steady_rms < 0.01


def test_neural_gtcrn_isolator_suppresses_loud_noise_in_realtime():
    from app.dsp_chain import _NeuralVoiceIsolator

    iso = _NeuralVoiceIsolator(sample_rate=48000)
    assert iso.available is True
    rng = np.random.default_rng(7)
    # Warmup 2 blocks (ONNX resampler init), then measure steady-state speed
    for _ in range(2):
        iso.process(rng.normal(0.0, 0.06, 512).astype(np.float32), strength=1.0)
    outs = []
    t0 = time.perf_counter()
    for _ in range(25):
        loud_noise = rng.normal(0.0, 0.06, 512).astype(np.float32)
        out = iso.process(loud_noise, strength=1.0)
        assert out.shape == (512,)
        assert np.all(np.isfinite(out))
        outs.append(out)
    avg_ms = (time.perf_counter() - t0) * 1000.0 / 25.0
    assert avg_ms < 10.67
    steady_rms = float(np.sqrt(np.mean(np.concatenate(outs[-10:]) ** 2)))
    # Input RMS is 0.06 (-24.4 dB); neural GTCRN must crush it by > 25 dB (< 0.003)
    assert steady_rms < 0.003





