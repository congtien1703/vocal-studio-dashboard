from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf
from pydantic import BaseModel


class RecordingMeta(BaseModel):
    filename: str
    path: Path
    duration_sec: float
    size_bytes: int
    created_at: str


class AsyncAudioRecorder:
    def __init__(self, recordings_dir: Path, sample_rate: int = 48000) -> None:
        self.recordings_dir = recordings_dir
        self.recordings_dir.mkdir(parents=True, exist_ok=True)
        self.sample_rate = sample_rate
        self._lock = threading.Lock()
        self._queue: queue.Queue[np.ndarray | None] = queue.Queue(maxsize=256)
        self._thread: threading.Thread | None = None
        self._active = False
        self._export_mp3 = False
        self._current_path: Path | None = None
        self._frames_written = 0
        self._start_time = 0.0
        self._last_error: str | None = None

    @property
    def is_recording(self) -> bool:
        return self._active

    @property
    def elapsed_sec(self) -> float:
        if not self._active:
            return 0.0
        return max(0.0, time.monotonic() - self._start_time)

    def start(self, export_mp3: bool = False, prefix: str = "studio") -> Path:
        with self._lock:
            if self._active and self._current_path is not None:
                return self._current_path
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            wav_path = self.recordings_dir / f"{prefix}_{ts}.wav"
            suffix = 1
            while wav_path.exists():
                wav_path = self.recordings_dir / f"{prefix}_{ts}_{suffix}.wav"
                suffix += 1
            self._current_path = wav_path
            self._export_mp3 = export_mp3
            self._frames_written = 0
            self._last_error = None
            self._queue = queue.Queue(maxsize=256)
            self._active = True
            self._start_time = time.monotonic()

            def _writer() -> None:
                try:
                    with sf.SoundFile(
                        str(wav_path),
                        mode="w",
                        samplerate=self.sample_rate,
                        channels=2,
                        subtype="PCM_16",
                    ) as out_file:
                        while True:
                            block = self._queue.get()
                            if block is None:
                                break
                            out_file.write(block)
                            self._frames_written += int(block.shape[0])
                except Exception as exc:
                    self._last_error = str(exc)
                    self._active = False

            self._thread = threading.Thread(target=_writer, daemon=True)
            self._thread.start()
            return wav_path

    def push_block(self, stereo: np.ndarray) -> None:
        if not self._active:
            return
        try:
            self._queue.put_nowait(np.asarray(stereo, dtype=np.float32).copy())
        except queue.Full:
            pass

    def stop(self) -> RecordingMeta:
        with self._lock:
            if not self._active or self._current_path is None:
                if self._last_error:
                    raise RuntimeError(f"Recording failed: {self._last_error}")
                raise RuntimeError("Recorder is not active")
            self._active = False
            try:
                self._queue.put(None, timeout=1.0)
            except queue.Full:
                pass
            if self._thread is not None:
                self._thread.join(timeout=15.0)
                if self._thread.is_alive():
                    raise RuntimeError("Recorder flush timed out")
                self._thread = None

        final_path = self._current_path
        duration_sec = round(float(self._frames_written) / float(self.sample_rate), 2)

        if self._export_mp3 and shutil.which("ffmpeg"):
            mp3_path = final_path.with_suffix(".mp3")
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(final_path),
                    "-b:a",
                    "192k",
                    str(mp3_path),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if proc.returncode == 0 and mp3_path.exists():
                final_path.unlink(missing_ok=True)
                final_path = mp3_path

        stat = final_path.stat()
        self._current_path = None
        return RecordingMeta(
            filename=final_path.name,
            path=final_path,
            duration_sec=duration_sec,
            size_bytes=stat.st_size,
            created_at=datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
        )

    def list_recordings(self) -> list[RecordingMeta]:
        items: list[RecordingMeta] = []
        files = sorted(
            [
                p
                for p in self.recordings_dir.iterdir()
                if p.is_file() and p.suffix.lower() in {".wav", ".mp3"}
            ],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for p in files:
            stat = p.stat()
            dur = 0.0
            try:
                info = sf.info(str(p))
                dur = round(float(info.frames) / float(info.samplerate), 2)
            except Exception:
                pass
            items.append(
                RecordingMeta(
                    filename=p.name,
                    path=p,
                    duration_sec=dur,
                    size_bytes=stat.st_size,
                    created_at=datetime.fromtimestamp(stat.st_mtime).isoformat(
                        timespec="seconds"
                    ),
                )
            )
        return items

    def delete_recording(self, filename: str) -> bool:
        safe = Path(filename).name
        target = self.recordings_dir / safe
        if self._active and self._current_path and target.resolve() == self._current_path.resolve():
            return False
        if target.exists() and target.is_file():
            target.unlink()
            return True
        return False
