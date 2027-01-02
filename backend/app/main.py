from __future__ import annotations

import asyncio
import json
import math
import subprocess
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import Body, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from app.audio_engine import StudioAudioEngine
from app.models import (
    AudioSourceMode,
    ModeName,
    RoutingParams,
    StudioState,
    TrackInfo,
)
from app.plugin_scanner import is_allowed_plugin_path, scan_macos_plugins
from app.presets import MODE_METADATA, PresetStore
from app.voice_studio import auto_enhance_from_samples, master_recording_wav
from app.youtube_service import YouTubeService


class SearchRequest(BaseModel):
    query: str
    limit: int = Field(default=8, ge=1, le=25)


class LoadTrackRequest(BaseModel):
    url_or_id: str


class SourceModeRequest(BaseModel):
    source_mode: AudioSourceMode


class SeekRequest(BaseModel):
    seconds: float


class PluginSelectRequest(BaseModel):
    plugin_path: str | None = None


class RecordStartRequest(BaseModel):
    export_mp3: bool = False


def create_app(data_dir: Path | None = None, dry_run: bool = False) -> FastAPI:
    root = data_dir or Path(__file__).resolve().parent.parent
    presets = PresetStore(root / "data" / "presets.json")
    youtube = YouTubeService(root / "cache")
    engine = StudioAudioEngine(
        presets=presets,
        recordings_dir=root / "recordings",
        dry_run=dry_run,
    )

    state_holder: dict[str, Any] = {"track": None, "bpm_override": None}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if not dry_run:
            devs = engine.list_devices()
            akg = next((d.name for d in devs.inputs if "akg" in d.name.lower()), None)
            bh = next((d.name for d in devs.outputs if "blackhole" in d.name.lower()), None)
            engine.start_streams(
                RoutingParams(input_device=akg, monitor_device=None, stream_device=bh)
            )
        try:
            yield
        finally:
            if engine.recorder.is_recording:
                try:
                    engine.recorder.stop()
                except Exception:
                    pass
            engine.stop_streams()

    app = FastAPI(title="Vocal Studio Dashboard API", lifespan=lifespan)

    _LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "testserver"})

    @app.middleware("http")
    async def loopback_security_and_cache(request, call_next):
        host = (request.url.hostname or "").lower()
        if host and host not in _LOOPBACK_HOSTS:
            return JSONResponse({"detail": "Forbidden host"}, status_code=403)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                orig_host = (urlparse(origin).hostname or "").lower()
                if orig_host not in _LOOPBACK_HOSTS:
                    return JSONResponse({"detail": "Cross-origin write forbidden"}, status_code=403)
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response

    def _safe_recording_path(filename: str) -> Path:
        base = engine.recorder.recordings_dir.resolve()
        candidate = base / Path(filename).name
        if (
            candidate.is_symlink()
            or not candidate.is_file()
            or candidate.resolve().parent != base
            or candidate.suffix.lower() not in {".wav", ".mp3"}
        ):
            raise HTTPException(status_code=404, detail="Không tìm thấy file thu âm hợp lệ")
        return candidate

    def _current_state() -> StudioState:
        return StudioState(
            active_mode=engine.active_mode,
            config=engine.config,
            talk_mode=engine.talk_mode,
            bypass_ab=engine.bypass_ab,
            routing=engine.routing_status,
            track=state_holder["track"],
            bpm_override=state_holder["bpm_override"],
            neural_gtcrn_available=engine.dsp._neural_isolator.available,
        )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/modes")
    def get_modes():
        return {"modes": MODE_METADATA}

    @app.get("/api/state", response_model=StudioState)
    def get_state() -> StudioState:
        return _current_state()

    @app.get("/api/devices")
    def get_devices():
        return engine.list_devices()

    @app.get("/api/plugins")
    def get_plugins():
        return {"plugins": scan_macos_plugins()}

    @app.post("/api/plugin")
    def select_plugin(req: PluginSelectRequest):
        if req.plugin_path and not is_allowed_plugin_path(req.plugin_path):
            raise HTTPException(status_code=400, detail="Plugin không nằm trong thư mục AU/VST3 hợp lệ")
        ok = engine.dsp.set_plugin(req.plugin_path)
        if not ok:
            raise HTTPException(status_code=400, detail="Không thể nạp plugin đã chọn")
        engine.update_params({"auto_tune": {"plugin_path": req.plugin_path}})
        return _current_state()

    @app.post("/api/routing")
    def set_routing(req: RoutingParams):
        status = engine.start_streams(req)
        return status

    def _apply_patch_safe(raw_patch: dict[str, Any]) -> None:
        patch = dict(raw_patch)
        # Never allow arbitrary plugin_path injection via generic patch or WebSocket
        if isinstance(patch.get("auto_tune"), dict) and "plugin_path" in patch["auto_tune"]:
            at_clean = dict(patch["auto_tune"])
            at_clean.pop("plugin_path", None)
            patch["auto_tune"] = at_clean
        if "bpm" in patch:
            raw_bpm = patch["bpm"]
            if raw_bpm is None or isinstance(raw_bpm, bool):
                raise ValueError("BPM phải là số hợp lệ từ 40 đến 240")
            bpm_val = float(raw_bpm)
            if not math.isfinite(bpm_val):
                raise ValueError("BPM phải là số hữu hạn")
            bpm_val = max(40.0, min(240.0, bpm_val))
            patch["bpm"] = bpm_val
            state_holder["bpm_override"] = bpm_val
        engine.update_params(patch)

    @app.post("/api/mode/{mode}", response_model=StudioState)
    def switch_mode(mode: ModeName) -> StudioState:
        engine.set_mode(mode)
        return _current_state()

    @app.post("/api/mode/{mode}/reset", response_model=StudioState)
    def reset_mode(mode: ModeName) -> StudioState:
        engine.reset_mode(mode)
        return _current_state()

    @app.post("/api/params", response_model=StudioState)
    def patch_params(patch: dict[str, Any]) -> StudioState:
        try:
            _apply_patch_safe(patch)
        except (TypeError, ValueError, ValidationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return _current_state()

    @app.post("/api/voice/auto-enhance")
    async def voice_auto_enhance():
        samples = engine.get_recent_mic_samples(seconds=4.0)
        result = await asyncio.to_thread(
            auto_enhance_from_samples, samples, engine.sample_rate, engine.active_mode
        )
        if result["applied"] and result["patch"]:
            _apply_patch_safe(result["patch"])
        return {
            "applied": result["applied"],
            "analysis": result["analysis"],
            "state": _current_state().model_dump(),
        }

    @app.post("/api/youtube/search")
    async def yt_search(req: SearchRequest):
        if not req.query.strip():
            raise HTTPException(status_code=400, detail="Vui lòng nhập từ khóa tìm kiếm")
        try:
            results = await asyncio.to_thread(youtube.search, req.query, req.limit)
            return {"results": results}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/youtube/load")
    async def yt_load(req: LoadTrackRequest):
        try:
            track = await asyncio.to_thread(youtube.load_track, req.url_or_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        wav_path = youtube.get_audio_path(track.video_id, "original")
        await asyncio.to_thread(engine.load_pcm, wav_path)
        state_holder["track"] = track
        state_holder["bpm_override"] = None
        engine.set_track_musical_context(track.bpm, track.key, track.scale)
        return _current_state()

    @app.get("/api/youtube/video/{video_id}")
    def yt_video(video_id: str):
        try:
            video_path = youtube.get_video_path(video_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not video_path.is_file():
            raise HTTPException(status_code=404, detail="Video chưa sẵn sàng")
        return FileResponse(str(video_path), media_type="video/mp4")

    @app.post("/api/youtube/separate")
    def yt_separate():
        track: TrackInfo | None = state_holder["track"]
        if track is None:
            raise HTTPException(status_code=400, detail="Chưa chọn bài nhạc YouTube")
        return youtube.start_vocal_separation(track.video_id)

    @app.get("/api/youtube/separate/status")
    def yt_separate_status(video_id: str | None = None):
        track: TrackInfo | None = state_holder["track"]
        target_vid = video_id or (track.video_id if track else None)
        if not target_vid:
            raise HTTPException(status_code=400, detail="Chưa chọn bài nhạc YouTube")
        try:
            status = youtube.get_separation_status(target_vid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if status.status == "ready" and track and track.video_id == target_vid:
            track.beat_ready = True
        return status

    @app.post("/api/youtube/source")
    async def yt_switch_source(req: SourceModeRequest):
        track: TrackInfo | None = state_holder["track"]
        if track is None:
            raise HTTPException(status_code=400, detail="Chưa chọn bài nhạc YouTube")
        target_path = youtube.get_audio_path(track.video_id, req.source_mode)
        if req.source_mode == "beat" and target_path.name != "beat.wav":
            raise HTTPException(
                status_code=400, detail="Beat tách giọng chưa sẵn sàng"
            )
        await asyncio.to_thread(engine.swap_pcm, target_path, True)
        track.source_mode = req.source_mode
        return _current_state()

    @app.post("/api/transport/play")
    def transport_play():
        engine.play()
        return {"is_playing": True, "clock_sec": engine.get_clock_seconds()}

    @app.post("/api/transport/pause")
    def transport_pause():
        engine.pause()
        return {"is_playing": False, "clock_sec": engine.get_clock_seconds()}

    @app.post("/api/transport/seek")
    def transport_seek(req: SeekRequest):
        sec = engine.seek(req.seconds)
        return {"clock_sec": sec}

    @app.post("/api/record/start")
    def record_start(req: RecordStartRequest = Body(default_factory=RecordStartRequest)):
        path = engine.recorder.start(
            export_mp3=req.export_mp3, prefix=engine.active_mode
        )
        return {"recording": True, "filename": path.name}

    @app.post("/api/record/stop")
    async def record_stop():
        if not engine.recorder.is_recording:
            raise HTTPException(status_code=400, detail="Không có bản thu đang chạy")
        meta = await asyncio.to_thread(engine.recorder.stop)
        return meta

    @app.get("/api/recordings")
    def list_recordings():
        return {"recordings": engine.recorder.list_recordings()}

    @app.get("/api/recordings/{filename}")
    def download_recording(filename: str):
        target = _safe_recording_path(filename)
        return FileResponse(str(target), filename=target.name)

    @app.post("/api/recordings/{filename}/reveal")
    def reveal_recording_in_finder(filename: str):
        target = _safe_recording_path(filename)
        subprocess.run(["open", "-R", str(target)], timeout=5, check=False)
        return {"revealed": target.name}

    @app.post("/api/recordings/{filename}/enhance")
    async def enhance_recording(filename: str):
        target = _safe_recording_path(filename)
        if target.suffix.lower() != ".wav":
            raise HTTPException(
                status_code=400, detail="Chỉ hỗ trợ Studio Master cho file WAV"
            )
        try:
            result = await asyncio.to_thread(
                master_recording_wav, target, engine.recorder.recordings_dir
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return result

    @app.delete("/api/recordings/{filename}")
    def delete_recording(filename: str):
        target = _safe_recording_path(filename)
        if not engine.recorder.delete_recording(target.name):
            raise HTTPException(status_code=404, detail="Không tìm thấy file thu âm")
        return {"deleted": target.name}

    @app.websocket("/ws/studio")
    async def studio_ws(ws: WebSocket):
        origin = ws.headers.get("origin")
        if origin:
            host = (urlparse(origin).hostname or "").lower()
            if host not in {"127.0.0.1", "localhost"}:
                await ws.close(code=1008)
                return
        await ws.accept()

        async def _sender() -> None:
            while True:
                await ws.send_json(
                    {
                        "type": "telemetry",
                        "payload": engine.get_telemetry().model_dump(),
                    }
                )
                await asyncio.sleep(1.0 / 30.0)

        send_task = asyncio.create_task(_sender())
        try:
            while True:
                try:
                    msg = await ws.receive_json()
                except json.JSONDecodeError:
                    await ws.send_json({"type": "error", "detail": "Invalid JSON"})
                    continue
                if isinstance(msg, dict) and msg.get("type") == "patch" and isinstance(msg.get("payload"), dict):
                    try:
                        _apply_patch_safe(msg["payload"])
                    except (TypeError, ValueError, ValidationError) as exc:
                        await ws.send_json({"type": "error", "detail": str(exc)})
        except WebSocketDisconnect:
            pass
        finally:
            send_task.cancel()
            with suppress(asyncio.CancelledError):
                await send_task

    # Serve pure native HTML/CSS/JS UI directly from backend/static (zero React/Node required)
    static_dir = Path(__file__).resolve().parent.parent / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

        @app.get("/", include_in_schema=False)
        def serve_index():
            return FileResponse(str(static_dir / "index.html"))

    return app


app = create_app()
