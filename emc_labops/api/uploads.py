"""Upload hardening: size limit, extension whitelist, no filesystem writes."""

from __future__ import annotations

from pathlib import PurePath

import yaml
from fastapi import HTTPException, UploadFile
from pydantic import ValidationError

from emc_labops.core.meta import RunMeta

SCAN_EXT = {".csv", ".dat", ".txt", ".asc"}
META_EXT = {".yaml", ".yml"}


def safe_name(filename: str | None, allowed: set[str]) -> str:
    """Basename only (strips any directory part, incl. Windows paths); checks extension."""
    if not filename:
        raise HTTPException(400, "missing filename")
    name = PurePath(filename.replace("\\", "/")).name
    if not name or name in {".", ".."} or "\x00" in name:
        raise HTTPException(400, "invalid filename")
    ext = PurePath(name).suffix.lower()
    if ext not in allowed:
        raise HTTPException(415, f"extension {ext or '(none)'} not allowed; use {sorted(allowed)}")
    return name


async def read_limited(f: UploadFile, max_bytes: int) -> bytes:
    data = await f.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"file larger than {max_bytes // (1024 * 1024)} MB")
    return data


def parse_meta(data: bytes, overrides: dict[str, object] | None = None) -> RunMeta:
    try:
        raw = yaml.safe_load(data.decode("utf-8")) if data else {}
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise HTTPException(422, f"metadata YAML could not be parsed: {exc}") from exc
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise HTTPException(422, "metadata YAML must be a mapping")
    raw.update({k: v for k, v in (overrides or {}).items() if v not in (None, "")})
    try:
        return RunMeta.model_validate(raw)
    except ValidationError as exc:
        raise HTTPException(422, f"invalid metadata: {exc.errors(include_url=False)}") from exc
