from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

VIDEO_EXTENSIONS_BY_MIME = {
    "video/mp4": ".mp4",
    "video/x-matroska": ".mkv",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
    "video/x-msvideo": ".avi",
}

_UNSAFE_CHARS_RE = re.compile(r"[^A-Za-z0-9._ -]+")
_SPACE_RE = re.compile(r"\s+")


def ensure_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def sanitize_filename(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    cleaned = _UNSAFE_CHARS_RE.sub("_", normalized)
    cleaned = _SPACE_RE.sub(" ", cleaned).strip(" .")
    return cleaned or "video"


def resolve_output_path(destination: Path, original_name: str | None, mime_type: str | None, file_unique_id: str) -> Path:
    filename = sanitize_filename(original_name or "")
    suffix = Path(filename).suffix
    if not suffix:
        filename = f"{filename}{VIDEO_EXTENSIONS_BY_MIME.get(mime_type or '', '.bin')}"
    candidate = destination / filename
    if not candidate.exists():
        return candidate

    stem = candidate.stem
    suffix = candidate.suffix
    return destination / f"{stem}_{file_unique_id}{suffix}"


def reserve_output_path(destination: Path, original_name: str | None, mime_type: str | None, file_unique_id: str) -> Path:
    candidate = resolve_output_path(destination, original_name, mime_type, file_unique_id)
    stem = candidate.stem
    suffix = candidate.suffix
    attempt = 0

    while True:
        reserved = candidate if attempt == 0 else destination / f"{stem}_{file_unique_id}_{attempt}{suffix}"
        try:
            fd = os.open(reserved, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o640)
        except FileExistsError:
            attempt += 1
            continue
        os.close(fd)
        return reserved
