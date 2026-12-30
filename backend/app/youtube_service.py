from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlparse

from pydantic import BaseModel

from app.analyzer_service import analyze_audio_file
from app.models import AudioSourceMode, TrackInfo

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_ALLOWED_YT_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}


def resolve_demucs_bin() -> str | None:
    sibling = Path(sys.executable).parent / "demucs"
    if sibling.is_file() and os.access(sibling, os.X_OK):
        return str(sibling)
    return shutil.which("demucs")


def resolve_yt_dlp_bin() -> str:
    sibling = Path(sys.executable).parent / "yt-dlp"
    if sibling.is_file() and os.access(sibling, os.X_OK):
        return str(sibling)
    return shutil.which("yt-dlp") or "yt-dlp"


def build_yt_dlp_base_cmd() -> list[str]:
    cmd = [resolve_yt_dlp_bin(), "--no-warnings"]
    if shutil.which("node"):
        cmd.extend(["--js-runtimes", "node", "--remote-components", "ejs:github"])
    return cmd


class SearchResult(BaseModel):
    video_id: str
    title: str
    channel: str = ""
    duration_sec: float = 0.0
    thumbnail: str = ""
    url: str


class SeparationStatus(BaseModel):
    video_id: str
    status: Literal["ready", "processing", "unavailable", "error"]
    message: str = ""


def extract_video_id(url_or_id: str) -> str:
    raw = url_or_id.strip()
    if _VIDEO_ID_RE.match(raw):
        return raw
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in _ALLOWED_YT_HOSTS:
        raise ValueError(f"Invalid YouTube URL or video ID: {url_or_id!r}")

    candidate: str | None = None
    path_parts = [p for p in parsed.path.split("/") if p]

    if host.endswith("youtu.be"):
        if len(path_parts) >= 1:
            candidate = path_parts[0]
    else:
        if parsed.path == "/watch":
            v_list = parse_qs(parsed.query).get("v")
            if v_list:
                candidate = v_list[0]
        elif len(path_parts) >= 2 and path_parts[0] in {"shorts", "embed", "live"}:
            candidate = path_parts[1]

    if candidate and _VIDEO_ID_RE.match(candidate):
        return candidate
    raise ValueError(f"Invalid YouTube URL or video ID: {url_or_id!r}")


class YouTubeService:
    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir
        self.tracks_dir = cache_dir / "tracks"
        self.tracks_dir.mkdir(parents=True, exist_ok=True)
        self._sep_lock = threading.Lock()
        self._in_flight_sep: set[str] = set()
        self._sep_errors: dict[str, str] = {}

    def search(self, query: str, limit: int = 8) -> list[SearchResult]:
        q = query.strip()
        if not q:
            return []
        cmd = [
            *build_yt_dlp_base_cmd(),
            "--dump-json",
            "--flat-playlist",
            f"ytsearch{limit}:{q}",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "yt-dlp search failed")

        results: list[SearchResult] = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            vid = item.get("id")
            if not vid or not _VIDEO_ID_RE.match(str(vid)):
                continue
            thumb = item.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
            results.append(
                SearchResult(
                    video_id=vid,
                    title=item.get("title") or "Untitled",
                    channel=item.get("channel") or item.get("uploader") or "",
                    duration_sec=float(item.get("duration") or 0.0),
                    thumbnail=thumb,
                    url=f"https://www.youtube.com/watch?v={vid}",
                )
            )
        return results

    def _track_dir(self, video_id: str) -> Path:
        d = self.tracks_dir / video_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def get_audio_path(self, video_id: str, mode: AudioSourceMode = "original") -> Path:
        tdir = self._track_dir(video_id)
        if mode == "beat":
            beat_path = tdir / "beat.wav"
            if beat_path.exists():
                return beat_path
        return tdir / "original.wav"

    def get_video_path(self, video_id: str) -> Path:
        vid = extract_video_id(video_id)
        return self._track_dir(vid) / "video.mp4"

    def _ensure_local_video(self, video_id: str, tdir: Path) -> bool:
        video_path = tdir / "video.mp4"
        if video_path.exists() and video_path.stat().st_size > 10_000:
            return True
        url = f"https://www.youtube.com/watch?v={video_id}"
        tmp_path = tdir / "video.tmp.mp4"
        tmp_path.unlink(missing_ok=True)
        try:
            proc = subprocess.run(
                [
                    *build_yt_dlp_base_cmd(),
                    "-f",
                    "bestvideo[height<=720][vcodec^=avc1][ext=mp4]/best[height<=720][ext=mp4]/best[ext=mp4]",
                    "--no-playlist",
                    "-o",
                    str(tmp_path),
                    url,
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode == 0 and tmp_path.exists() and tmp_path.stat().st_size > 10_000:
                tmp_path.replace(video_path)
                return True
        except Exception:
            pass
        tmp_path.unlink(missing_ok=True)
        return False

    def load_track(self, url_or_id: str) -> TrackInfo:
        video_id = extract_video_id(url_or_id)
        tdir = self._track_dir(video_id)
        wav_path = tdir / "original.wav"
        meta_path = tdir / "meta.json"
        beat_path = tdir / "beat.wav"

        if wav_path.exists() and meta_path.exists():
            video_ready = self._ensure_local_video(video_id, tdir)
            data = json.loads(meta_path.read_text(encoding="utf-8"))
            data["beat_ready"] = beat_path.exists()
            data["video_ready"] = video_ready
            return TrackInfo.model_validate(data)

        url = f"https://www.youtube.com/watch?v={video_id}"
        info_proc = subprocess.run(
            [*build_yt_dlp_base_cmd(), "--dump-single-json", "--no-playlist", url],
            capture_output=True,
            text=True,
            timeout=30,
        )
        title = video_id
        channel = ""
        thumbnail = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
        if info_proc.returncode == 0 and info_proc.stdout.strip():
            try:
                info = json.loads(info_proc.stdout)
                title = info.get("title") or title
                channel = info.get("channel") or info.get("uploader") or ""
                thumbnail = info.get("thumbnail") or thumbnail
            except json.JSONDecodeError:
                pass

        if not wav_path.exists():
            raw_tpl = str(tdir / "raw.%(ext)s")
            try:
                dl_proc = subprocess.run(
                    [
                        *build_yt_dlp_base_cmd(),
                        "-f",
                        "bestaudio/best",
                        "--no-playlist",
                        "-o",
                        raw_tpl,
                        url,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                if dl_proc.returncode != 0:
                    raise RuntimeError(dl_proc.stderr.strip() or "Failed to download YouTube audio")

                raw_files = [
                    p
                    for p in tdir.glob("raw.*")
                    if p.is_file() and p.suffix.lower() not in {".part", ".ytdl"}
                ]
                if not raw_files:
                    raise RuntimeError("Downloaded audio file not found")

                wav_tmp = tdir / "original.tmp.wav"
                ff_proc = subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        str(raw_files[0]),
                        "-ar",
                        "48000",
                        "-ac",
                        "2",
                        "-c:a",
                        "pcm_s16le",
                        str(wav_tmp),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
                if ff_proc.returncode != 0:
                    wav_tmp.unlink(missing_ok=True)
                    raise RuntimeError(ff_proc.stderr.strip() or "ffmpeg conversion failed")
                wav_tmp.replace(wav_path)
            finally:
                for rf in tdir.glob("raw.*"):
                    rf.unlink(missing_ok=True)

        video_ready = self._ensure_local_video(video_id, tdir)
        analysis = analyze_audio_file(wav_path)
        track = TrackInfo(
            video_id=video_id,
            title=title,
            channel=channel,
            thumbnail=thumbnail,
            duration_sec=analysis.duration_sec,
            bpm=analysis.bpm,
            key=analysis.key,
            scale=analysis.scale,
            source_mode="original",
            beat_ready=beat_path.exists(),
            video_ready=video_ready,
        )
        meta_path.write_text(track.model_dump_json(indent=2), encoding="utf-8")
        return track

    def start_vocal_separation(self, video_id: str) -> SeparationStatus:
        vid = extract_video_id(video_id)
        tdir = self._track_dir(vid)
        beat_path = tdir / "beat.wav"
        orig_path = tdir / "original.wav"

        if beat_path.exists():
            return SeparationStatus(video_id=vid, status="ready", message="Beat ready")

        demucs_bin = resolve_demucs_bin()
        if demucs_bin is None:
            return SeparationStatus(
                video_id=vid,
                status="unavailable",
                message="Chưa cài demucs. Chạy: backend/.venv/bin/pip install demucs để bật tách giọng ca sĩ.",
            )

        if not orig_path.exists():
            return SeparationStatus(
                video_id=vid, status="error", message="Track audio not downloaded yet"
            )

        with self._sep_lock:
            if vid in self._in_flight_sep:
                return SeparationStatus(
                    video_id=vid, status="processing", message="Đang tách giọng..."
                )
            self._in_flight_sep.add(vid)
            self._sep_errors.pop(vid, None)

        def _worker() -> None:
            try:
                out_dir = tdir / "demucs_out"
                proc = subprocess.run(
                    [
                        demucs_bin,
                        "--two-stems=vocals",
                        "-o",
                        str(out_dir),
                        str(orig_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
                if proc.returncode != 0:
                    with self._sep_lock:
                        self._sep_errors[vid] = proc.stderr.strip() or "demucs failed"
                    return
                no_vocals = list(out_dir.rglob("no_vocals.wav"))
                if not no_vocals:
                    with self._sep_lock:
                        self._sep_errors[vid] = "Instrumental stem not produced"
                    return
                beat_tmp = tdir / "beat.tmp.wav"
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        str(no_vocals[0]),
                        "-ar",
                        "48000",
                        "-ac",
                        "2",
                        "-c:a",
                        "pcm_s16le",
                        str(beat_tmp),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=True,
                )
                beat_tmp.replace(beat_path)
                shutil.rmtree(out_dir, ignore_errors=True)
            except Exception as exc:  # pragma: no cover
                with self._sep_lock:
                    self._sep_errors[vid] = str(exc)
            finally:
                with self._sep_lock:
                    self._in_flight_sep.discard(vid)

        threading.Thread(target=_worker, daemon=True).start()
        return SeparationStatus(
            video_id=vid, status="processing", message="Đang tách giọng ca sĩ lấy beat..."
        )

    def get_separation_status(self, video_id: str) -> SeparationStatus:
        vid = extract_video_id(video_id)
        if (self._track_dir(vid) / "beat.wav").exists():
            return SeparationStatus(video_id=vid, status="ready", message="Beat ready")
        with self._sep_lock:
            if vid in self._in_flight_sep:
                return SeparationStatus(
                    video_id=vid, status="processing", message="Đang tách giọng..."
                )
            if vid in self._sep_errors:
                return SeparationStatus(
                    video_id=vid, status="error", message=self._sep_errors[vid]
                )
        if resolve_demucs_bin() is None:
            return SeparationStatus(
                video_id=vid,
                status="unavailable",
                message="Chưa cài demucs.",
            )
        return SeparationStatus(video_id=vid, status="error", message="Chưa tách beat")
