from pathlib import Path
import numpy as np

from app.audio_engine import StudioAudioEngine
from app.models import MixerParams, RoutingParams
from app.presets import PresetStore
from app.recorder import AsyncAudioRecorder


def test_mute_mic_in_monitor_does_not_mute_stream_bus():
    vocal = np.ones((256, 2), dtype=np.float32) * 0.4
    music = np.ones((256, 2), dtype=np.float32) * 0.2
    mixer = MixerParams(
        vocal_volume=1.0,
        music_volume=1.0,
        master_volume=1.0,
        mute_mic_in_monitor=True,
    )
    mon, stream = StudioAudioEngine.mix_buses(vocal, music, mixer)
    assert np.allclose(mon, music, atol=1e-3)
    assert np.allclose(stream, vocal + music, atol=1e-3)


def test_monitor_only_solo_does_not_cut_stream_bus():
    vocal = np.ones((256, 2), dtype=np.float32) * 0.4
    music = np.ones((256, 2), dtype=np.float32) * 0.2
    mixer = MixerParams(
        vocal_volume=1.0,
        music_volume=1.0,
        master_volume=1.0,
        solo_channel="vocal",
    )
    mon, stream = StudioAudioEngine.mix_buses(vocal, music, mixer)
    assert np.allclose(mon, vocal, atol=1e-3)
    assert np.allclose(stream, vocal + music, atol=1e-3)


def test_engine_handles_missing_stream_device_gracefully(tmp_path: Path):
    engine = StudioAudioEngine(
        PresetStore(tmp_path / "p.json"), tmp_path / "rec", dry_run=True
    )
    status = engine.start_streams(
        RoutingParams(
            input_device=None, monitor_device=None, stream_device="BlackHole 2ch"
        )
    )
    assert status.stream_active is False
    assert status.warning is not None


def test_async_recorder_writes_valid_wav(tmp_path: Path):
    rec = AsyncAudioRecorder(tmp_path, sample_rate=48000)
    rec.start(export_mp3=False)
    for _ in range(10):
        rec.push_block(np.zeros((256, 2), dtype=np.float32))
    meta = rec.stop()
    assert meta.path.exists()
    assert meta.duration_sec > 0
