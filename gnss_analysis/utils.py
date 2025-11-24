from __future__ import annotations

"""Utility helpers for time conversion and labelling."""

from collections import Counter
from pathlib import Path
from typing import List, Optional, Tuple
import datetime

import numpy as np

from .constants import MJD_EPOCH


def mjd_to_datetime(mjd: float) -> datetime.datetime:
    """Convert a Modified Julian Date value into a ``datetime`` instance."""
    return MJD_EPOCH + datetime.timedelta(days=float(mjd))


def xyz_to_rtn(pos: Tuple[float, float, float],
               vel: Tuple[float, float, float],
               error: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """Project XYZ error components into the RTN frame."""
    r_vec = np.array(pos)
    r_norm = np.linalg.norm(r_vec)
    if r_norm == 0:
        return 0.0, 0.0, 0.0

    v_vec = np.array(vel)
    v_norm = np.linalg.norm(v_vec)
    if v_norm == 0:
        return 0.0, 0.0, 0.0

    r_hat = r_vec / r_norm
    v_r = np.dot(v_vec, r_hat) * r_hat
    v_t = v_vec - v_r
    v_t_norm = np.linalg.norm(v_t)
    if v_t_norm < 1e-5:
        return 0.0, 0.0, 0.0
    t_hat = v_t / v_t_norm

    n_hat = np.cross(r_hat, t_hat)
    n_norm = np.linalg.norm(n_hat)
    if n_norm > 0:
        n_hat = n_hat / n_norm

    error_vec = np.array(error)
    dr = np.dot(error_vec, r_hat)
    dt = np.dot(error_vec, t_hat)
    dn = np.dot(error_vec, n_hat)
    return float(dr), float(dt), float(dn)


def _derive_label_from_path(path: Path) -> str:
    """Build a readable label from a file path."""
    stem = path.stem.replace(".rnx", "")
    parent = path.parent.name or "FILE"
    return f"{stem}_{parent}"


def ensure_unique_labels(files: List[Path], labels: Optional[List[str]]) -> List[str]:
    """Ensure the comparison labels are present and unique."""
    base = labels[:] if labels else [_derive_label_from_path(f) for f in files]

    counts = Counter()
    unique: List[str] = []
    for label in base:
        counts[label] += 1
        if counts[label] == 1:
            unique.append(label)
        else:
            unique.append(f"{label}#{counts[label]}")
    return unique


__all__ = [
    "mjd_to_datetime",
    "xyz_to_rtn",
    "ensure_unique_labels",
]
