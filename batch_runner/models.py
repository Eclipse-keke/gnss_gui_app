from __future__ import annotations

"""Data structures and exceptions used by the batch runner."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


class OperationCancelled(Exception):
    """Raised when a background operation is cancelled externally."""


@dataclass
class DayResult:
    """Summary of the processing outcome for a single day."""

    date_str: str
    status: str
    returncode: Optional[int]
    gnv_exists: bool
    used: Dict[str, bool]
    gnv_path: Optional[str]
    comp_paths: Dict[str, Optional[str]]
    used_labels: List[str]
    stdout_log_path: Optional[str]
    stderr_log_path: Optional[str]
    message: str
    summary: Optional[Dict[str, Any]] = None
    aggregate_metrics: Optional[Dict[str, Any]] = None
    label_metrics: Optional[Dict[str, Dict[str, Any]]] = None


__all__ = ["DayResult", "OperationCancelled"]
