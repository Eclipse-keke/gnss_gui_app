from __future__ import annotations

"""Shared constants for the GNSS analysis toolkit."""

import datetime
from typing import Tuple

GRACE_EPOCH = datetime.datetime(2000, 1, 1, 12, 0, 0)
GPS_EPOCH = datetime.datetime(1980, 1, 6, 0, 0, 0)
MJD_EPOCH = datetime.datetime(1858, 11, 17, 0, 0, 0)
SUMMARY_TAIL_PROBS: Tuple[float, ...] = (0.1, 0.01, 0.001, 0.0001)
DEFAULT_RESIDUAL_LIMIT = 10

__all__ = [
    "GRACE_EPOCH",
    "GPS_EPOCH",
    "MJD_EPOCH",
    "SUMMARY_TAIL_PROBS",
    "DEFAULT_RESIDUAL_LIMIT",
]
