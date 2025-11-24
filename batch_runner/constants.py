from __future__ import annotations

"""Shared constants for the batch runner package."""

import re
from typing import List, Tuple

SUMMARY_TAIL_PROBS: Tuple[float, ...] = (0.1, 0.01, 0.001, 0.0001)
METRICS_HEADER: List[str] = [
    "date",
    "rmse_r",
    "rmse_t",
    "rmse_n",
    "rmse_total",
    "p0.1",
    "p0.01",
    "p0.001",
    "p0.0001",
    "missing_epochs",
    "jump_points",
]
LABEL_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")

__all__ = ["SUMMARY_TAIL_PROBS", "METRICS_HEADER", "LABEL_SAFE_RE"]
