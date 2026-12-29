from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.analyzer_service import analyze_audio_file
from app.youtube_service import YouTubeService, extract_video_id


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RD123", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ?t=15", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ],
)
def test_extract_video_id_variants(url: str, expected: str):
    assert extract_video_id(url) == expected


def test_extract_video_id_rejects_invalid_url():
    with pytest.raises(ValueError):
        extract_video_id("https://example.com/not-youtube")


def test_analyze_detects_key_from_synthetic_chord(tmp_path: Path):
    sr = 22050
    t = np.linspace(0, 4.0, sr * 4, endpoint=False)
    chord = (
        np.sin(2 * np.pi * 261.63 * t)
        + np.sin(2 * np.pi * 329.63 * t)
        + np.sin(2 * np.pi * 392.00 * t)
    ) / 3.0
    env = 0.5 + 0.5 * (np.sin(2 * np.pi * 2.0 * t) > 0)
    wav = tmp_path / "c_major.wav"
    sf.write(wav, chord * env, sr)

    res = analyze_audio_file(wav)
    assert res.key == "C"
    assert res.scale == "major"
    assert 60.0 <= res.bpm <= 180.0
    assert res.duration_sec == pytest.approx(4.0, abs=0.05)


def test_vocal_separation_reports_unavailable_when_demucs_missing(
    tmp_path: Path, monkeypatch
):
    svc = YouTubeService(tmp_path)
    monkeypatch.setattr(
        "shutil.which", lambda cmd: None if cmd == "demucs" else f"/usr/bin/{cmd}"
    )
    status = svc.start_vocal_separation("dQw4w9WgXcQ")
    assert status.status == "unavailable"


def test_extract_video_id_accepts_live_and_rejects_spoofed_urls():
    assert extract_video_id("https://www.youtube.com/live/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    for bad in (
        "https://youtu.be/dQw4w9WgXcQEXTRA123",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQEXTRA",
        "https://evil.example/?u=https://youtu.be/dQw4w9WgXcQ",
    ):
        with pytest.raises(ValueError):
            extract_video_id(bad)


def test_resolve_demucs_finds_venv_sibling_binary(tmp_path: Path, monkeypatch):
    from app.youtube_service import resolve_demucs_bin

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_py = fake_bin / "python"
    fake_demucs = fake_bin / "demucs"
    fake_py.write_text("", encoding="utf-8")
    fake_demucs.write_text("#!/bin/sh\n", encoding="utf-8")
    fake_demucs.chmod(0o755)

    monkeypatch.setattr("sys.executable", str(fake_py))
    monkeypatch.setattr("shutil.which", lambda _cmd: None)
    assert resolve_demucs_bin() == str(fake_demucs)


def test_build_yt_dlp_base_cmd_uses_venv_and_node_runtime(tmp_path: Path, monkeypatch):
    from app.youtube_service import build_yt_dlp_base_cmd

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_py = fake_bin / "python"
    fake_ytdlp = fake_bin / "yt-dlp"
    fake_py.write_text("", encoding="utf-8")
    fake_ytdlp.write_text("#!/bin/sh\n", encoding="utf-8")
    fake_ytdlp.chmod(0o755)

    monkeypatch.setattr("sys.executable", str(fake_py))
    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/local/bin/node" if cmd == "node" else None)
    cmd = build_yt_dlp_base_cmd()
    assert cmd[0] == str(fake_ytdlp)
    assert "--js-runtimes" in cmd
    assert "node" in cmd


