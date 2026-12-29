from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

_SEARCH_ROOTS: tuple[tuple[Path, Literal["AU", "VST3"], str], ...] = (
    (Path("/Library/Audio/Plug-Ins/Components"), "AU", "*.component"),
    (Path.home() / "Library/Audio/Plug-Ins/Components", "AU", "*.component"),
    (Path("/Library/Audio/Plug-Ins/VST3"), "VST3", "*.vst3"),
    (Path.home() / "Library/Audio/Plug-Ins/VST3", "VST3", "*.vst3"),
)


class PluginInfo(BaseModel):
    name: str
    path: str
    format: Literal["AU", "VST3"]


def scan_macos_plugins() -> list[PluginInfo]:
    found: list[PluginInfo] = []
    seen: set[str] = set()
    for root, fmt, pattern in _SEARCH_ROOTS:
        if not root.exists():
            continue
        for entry in sorted(root.glob(pattern)):
            resolved = str(entry.resolve())
            if resolved in seen:
                continue
            seen.add(resolved)
            found.append(PluginInfo(name=entry.stem, path=resolved, format=fmt))
    return found


def is_allowed_plugin_path(path: str) -> bool:
    try:
        target = str(Path(path).resolve())
    except OSError:
        return False
    allowed = {p.path for p in scan_macos_plugins()}
    return target in allowed


def load_audio_plugin(path: str) -> Any | None:
    if not is_allowed_plugin_path(path):
        return None
    try:
        from pedalboard import load_plugin

        return load_plugin(str(Path(path).resolve()))
    except Exception:
        return None
