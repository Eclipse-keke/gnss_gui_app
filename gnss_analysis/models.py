from __future__ import annotations

"""Data models used by the GNSS analysis toolkit."""

from dataclasses import dataclass
import datetime


@dataclass
class PositionData:
    datetime: datetime.datetime
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    sdx: float
    sdy: float
    sdz: float
    ns: int
    lineNumber: int
    type: str


@dataclass
class ResidualData:
    datetime: datetime.datetime
    r: float
    t: float
    n: float
    sdx: float
    sdy: float
    sdz: float
    ns: int
    type: str
    lineRef: int
    lineData: int


@dataclass
class StatsResult:
    rRmse: float
    tRmse: float
    nRmse: float
    rMax: float
    tMax: float
    nMax: float
    count: int


@dataclass
class ResidualMatchStats:
    matched: int
    reference_total: int
    compare_total: int
    missing_from_compare: int
    missing_from_reference: int


__all__ = [
    "PositionData",
    "ResidualData",
    "StatsResult",
    "ResidualMatchStats",
]
