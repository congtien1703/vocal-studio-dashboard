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


def test_stream_ring_buffer_handles_variable_frame_sizes():
    from app.audio_engine import StereoRingBuffer

    rb = StereoRingBuffer(capacity_frames=4096)
    rb.write(np.ones((256, 2), dtype=np.float32) * 0.5)
    rb.write(np.ones((256, 2), dtype=np.float32) * 0.5)
    out = rb.read(128)
    assert out.shape == (128, 2)
    assert np.allclose(out, 0.5)
    out2 = rb.read(384)
    assert out2.shape == (384, 2)
    assert np.allclose(out2, 0.5)


def test_swap_pcm_preserves_playback_position_and_playing_state(tmp_path: Path):
    import soundfile as sf

    wav1 = tmp_path / "orig.wav"
    wav2 = tmp_path / "beat.wav"
    sf.write(wav1, np.zeros((48000 * 3, 2), dtype=np.float32), 48000)
    sf.write(wav2, np.ones((48000 * 3, 2), dtype=np.float32) * 0.1, 48000)

    engine = StudioAudioEngine(
        PresetStore(tmp_path / "p.json"), tmp_path / "rec", dry_run=True
    )
    engine.load_pcm(wav1)
    engine.seek(1.5)
    engine.play()
    engine.swap_pcm(wav2, preserve_position=True)
    assert engine.get_telemetry().is_playing is True
    assert abs(engine.get_clock_seconds() - 1.5) < 0.01


def test_missing_input_device_emits_warning_and_clears_stale_name(tmp_path: Path):
    engine = StudioAudioEngine(
        PresetStore(tmp_path / "p.json"), tmp_path / "rec", dry_run=True
    )
    status = engine.start_streams(
        RoutingParams(input_device="NonExistent USB Mic", monitor_device=None, stream_device=None)
    )
    assert status.warning is not None
    assert status.input_device is None


def test_record_block_defaults_to_vocal_only_excluding_music():
    vocal = np.ones((256, 2), dtype=np.float32) * 0.3
    music = np.ones((256, 2), dtype=np.float32) * 0.5
    mixer = MixerParams(vocal_volume=1.0, music_volume=1.0, master_volume=1.0)
    assert mixer.record_source == "vocal_only"
    rec_block = StudioAudioEngine.select_record_block(vocal, music, mixer)
    assert np.allclose(rec_block, vocal, atol=1e-3)

    mixer_mix = MixerParams(
        vocal_volume=1.0, music_volume=1.0, master_volume=1.0, record_source="master_mix"
    )
    rec_mix = StudioAudioEngine.select_record_block(vocal, music, mixer_mix)
    assert np.allclose(rec_mix, vocal + music, atol=1e-3)


