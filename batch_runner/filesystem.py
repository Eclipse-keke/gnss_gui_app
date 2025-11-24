from __future__ import annotations

"""Filesystem helpers for locating and preparing GNSS comparison inputs."""

from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional
import re

SUPPORTED_SUFFIXES = {".pos", ".txt", ".gnv1b", ".gz"}
DATE_TOKEN_RE = re.compile(r"(20\d{2})(\d{2})(\d{2})")
DATE_WITH_SEP_RE = re.compile(r"(20\d{2})\D+(\d{2})\D+(\d{2})")
DATE_DOY_RE = re.compile(r"(20\d{2})\D+(\d{3})(?!\d)")


def normalise_suffix(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".gz":
        suffix = Path(path.stem).suffix.lower() or ".gz"
    return suffix


def _valid_date(year: str, month: str, day: str) -> bool:
    try:
        datetime.strptime(f"{year}{month}{day}", "%Y%m%d")
        return True
    except ValueError:
        return False


def extract_date_token(path: Path) -> Optional[str]:
    """Attempt to recover a YYYYMMDD token from the file path."""
    candidates: List[str] = [path.name]
    candidates.extend(path.parts)

    for text in candidates:
        if not text:
            continue
        for match in DATE_TOKEN_RE.finditer(text):
            year, month, day = match.groups()
            if _valid_date(year, month, day):
                return f"{year}{month}{day}"
        match = DATE_WITH_SEP_RE.search(text)
        if match:
            year, month, day = match.groups()
            if _valid_date(year, month, day):
                return f"{year}{month}{day}"
        doy_match = DATE_DOY_RE.search(text)
        if doy_match:
            year, doy = doy_match.groups()
            try:
                dt = datetime.strptime(f"{year}{doy}", "%Y%j")
                return dt.strftime("%Y%m%d")
            except ValueError:
                pass

    parts = list(path.parts)
    for i in range(len(parts) - 2):
        y, m, d = parts[i : i + 3]
        if re.fullmatch(r"20\d{2}", y) and re.fullmatch(r"\d{1,2}", m) and re.fullmatch(r"\d{1,2}", d):
            month = f"{int(m):02d}"
            day = f"{int(d):02d}"
            if _valid_date(y, month, day):
                return f"{y}{month}{day}"
    for i in range(len(parts) - 1):
        y, doy = parts[i : i + 2]
        if re.fullmatch(r"20\d{2}", y) and re.fullmatch(r"\d{3}", doy):
            try:
                dt = datetime.strptime(f"{y}{doy}", "%Y%j")
                return dt.strftime("%Y%m%d")
            except ValueError:
                continue
    return None


def index_daily_files(root: Path) -> Dict[str, List[Path]]:
    """Return a mapping of YYYYMMDD -> candidate files under ``root``."""
    result: Dict[str, List[Path]] = {}
    if not root.exists():
        return result

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        suffix = normalise_suffix(path)
        if suffix not in SUPPORTED_SUFFIXES:
            continue
        token = extract_date_token(path)
        if not token:
            continue
        result.setdefault(token, []).append(path)
    return result


def pick_file(candidates: Iterable[Path]) -> Optional[Path]:
    """Select a deterministic file from a candidate collection."""

    def _score(path: Path) -> tuple[int, int, str]:
        name = path.name.upper()
        priority = 0 if "GNV1B" in name else 1
        return priority, len(path.parts), path.as_posix()

    paths = sorted(candidates, key=_score)
    return paths[0] if paths else None


def ensure_output_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


__all__ = ["ensure_output_dir", "extract_date_token", "index_daily_files", "pick_file", "SUPPORTED_SUFFIXES"]
