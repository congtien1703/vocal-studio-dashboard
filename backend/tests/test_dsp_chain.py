import time
import numpy as np

from app.dsp_chain import VocalDspChain
from app.presets import default_mode_config


def test_dsp_chain_processes_block_fast_and_finite():
    chain = VocalDspChain(sample_rate=48000)
    chain.update_config(default_mode_config("hat_live"), bpm=120.0, talk_mode=False)
    t = np.arange(256, dtype=np.float32) / 48000.0
    sig = 0.25 * np.sin(2 * np.pi * 274.0 * t).astype(np.float32)

    t0 = time.perf_counter()
    out, pitch = chain.process_block(sig)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert out.shape == (256, 2)
    assert np.all(np.isfinite(out))
    assert elapsed_ms < 20.0


def test_talk_mode_bypasses_reverb_and_autotune_without_nans():
    chain = VocalDspChain(sample_rate=48000)
    cfg = default_mode_config("livestream")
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
    cfg = default_mode_config("livestream")
    chain.update_config(cfg, bpm=120.0, talk_mode=True)

    # Feed loud speech during talk_mode=True
    t = np.arange(256, dtype=np.float32) / 48000.0
    speech = 0.5 * np.sin(2 * np.pi * 220.0 * t).astype(np.float32)
    for _ in range(40):
        chain.process_block(speech)

    # Switch back to sing mode into silence — must NOT blast buffered speech tail
    chain.update_config(cfg, bpm=120.0, talk_mode=False)
    silence = np.zeros(256, dtype=np.float32)
    first_out, _ = chain.process_block(silence)
    assert float(np.max(np.abs(first_out))) < 0.03
    tail_peak = 0.0
    for _ in range(10):
        out, _ = chain.process_block(silence)
        tail_peak = max(tail_peak, float(np.max(np.abs(out))))
    assert tail_peak < 0.005

