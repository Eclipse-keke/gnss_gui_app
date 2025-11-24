from __future__ import annotations

"""Metrics helpers for CSV generation and summary handling."""

import csv
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .constants import SUMMARY_TAIL_PROBS


def format_metrics_row(date_str: str, metrics: Optional[Dict[str, Any]]) -> Optional[List[Any]]:
    if not metrics:
        return None

    def _fmt_float(value: Optional[float]) -> str:
        if value is None:
            return ""
        if isinstance(value, (int, float)):
            if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                return ""
            return f"{float(value):.6g}"
        return str(value)

    quantiles = metrics.get("quantiles") or {}
    row = [
        date_str,
        _fmt_float(metrics.get("rmse_r")),
        _fmt_float(metrics.get("rmse_t")),
        _fmt_float(metrics.get("rmse_n")),
        _fmt_float(metrics.get("rmse_total")),
    ]
    for prob in SUMMARY_TAIL_PROBS:
        key = f"{prob:g}"
        row.append(_fmt_float(quantiles.get(key)))

    def _fmt_int(value: Optional[Any]) -> Any:
        if value is None:
            return ""
        if isinstance(value, (int, float)):
            return int(value)
        return value

    row.append(_fmt_int(metrics.get("missing_epochs")))
    row.append(_fmt_int(metrics.get("jump_points")))
    return row


def flatten_metrics(entry: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not entry:
        return None
    metrics = dict(entry.get("metrics") or {})
    if "missing_epochs" not in metrics:
        metrics["missing_epochs"] = entry.get("missing_epochs")
    if "jump_points" not in metrics:
        metrics["jump_points"] = entry.get("jump_points")
    return metrics


def safe_write_csv(path: Path, header: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        if not file_exists:
            writer.writerow(header)
        writer.writerows(rows)


__all__ = ["flatten_metrics", "format_metrics_row", "safe_write_csv"]
