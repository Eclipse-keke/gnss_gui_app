from __future__ import annotations

"""Statistical routines used by the GNSS analysis toolkit."""

import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .logging import Log
from .models import PositionData, ResidualData, ResidualMatchStats, StatsResult


def detect_jump_points(times: List[datetime.datetime],
                       comp_errors: Dict[str, List[float]],
                       window_size: int = 30,
                       threshold: float = 6.0) -> List[Dict[str, Any]]:
    """Detect large deviations ("jumps") in the error time series."""
    jump_points: List[Dict[str, Any]] = []
    for component in ("R", "T", "N"):
        if component not in comp_errors:
            continue
        errors = comp_errors[component]
        n = len(errors)
        if n < window_size + 1:
            continue

        for idx in range(window_size, n):
            window = errors[idx - window_size:idx]
            window_mean = float(np.mean(window))
            window_std = float(np.std(window))
            if window_std < 1e-6:
                continue
            diff = errors[idx] - window_mean
            if abs(diff) > threshold * window_std:
                jump_points.append({
                    "time": times[idx],
                    "component": component,
                    "error_value": float(errors[idx]),
                    "window_mean": window_mean,
                    "window_std": window_std,
                    "diff": float(diff),
                })

    jump_points.sort(key=lambda d: d["time"])
    return jump_points


def compare_satellite_counts(ref_data: List[PositionData],
                              comp_data: List[PositionData],
                              time_tolerance: float = 1.0) -> List[Tuple[datetime.datetime, int, int]]:
    """Compare number of tracked satellites between reference and comparison solutions."""
    diffs: List[Tuple[datetime.datetime, int, int]] = []
    i = j = 0
    n_ref = len(ref_data)
    n_comp = len(comp_data)
    while i < n_ref and j < n_comp:
        reference = ref_data[i]
        compare = comp_data[j]
        delta = (reference.datetime - compare.datetime).total_seconds()
        if abs(delta) <= time_tolerance:
            if reference.ns != compare.ns:
                diffs.append((reference.datetime, reference.ns, compare.ns))
            i += 1
            j += 1
        elif delta < 0:
            i += 1
        else:
            j += 1
    return diffs


def calculate_stats(residuals: List[ResidualData]) -> Dict[str, StatsResult]:
    """Compute per-solution residual statistics."""
    stats: Dict[str, StatsResult] = {}
    if not residuals:
        return stats

    grouped: Dict[str, List[ResidualData]] = {}
    for residual in residuals:
        grouped.setdefault(residual.type, []).append(residual)

    for sol_type, group in grouped.items():
        r_err = np.array([item.r for item in group], dtype=float)
        t_err = np.array([item.t for item in group], dtype=float)
        n_err = np.array([item.n for item in group], dtype=float)

        stats[sol_type] = StatsResult(
            rRmse=float(np.sqrt(np.mean(r_err ** 2)) if r_err.size else np.nan),
            tRmse=float(np.sqrt(np.mean(t_err ** 2)) if t_err.size else np.nan),
            nRmse=float(np.sqrt(np.mean(n_err ** 2)) if n_err.size else np.nan),
            rMax=float(np.max(np.abs(r_err)) if r_err.size else np.nan),
            tMax=float(np.max(np.abs(t_err)) if t_err.size else np.nan),
            nMax=float(np.max(np.abs(n_err)) if n_err.size else np.nan),
            count=len(group),
        )
    return stats


def summary_metrics_from_residuals(residuals: Sequence[ResidualData],
                                   tail_probs: Sequence[float]) -> Optional[Dict[str, Any]]:
    """Aggregate residuals into summary metrics for reports."""
    if not residuals:
        return None

    r_all = np.asarray([res.r for res in residuals], dtype=float)
    t_all = np.asarray([res.t for res in residuals], dtype=float)
    n_all = np.asarray([res.n for res in residuals], dtype=float)

    def rmse(values: np.ndarray) -> float:
        if values.size == 0:
            return float("nan")
        return float(np.sqrt(np.mean(values ** 2)))

    r_vals = r_all[np.isfinite(r_all)]
    t_vals = t_all[np.isfinite(t_all)]
    n_vals = n_all[np.isfinite(n_all)]

    combined_mask = np.isfinite(r_all) & np.isfinite(t_all) & np.isfinite(n_all)
    if np.any(combined_mask):
        r_comb = r_all[combined_mask]
        t_comb = t_all[combined_mask]
        n_comb = n_all[combined_mask]
        total_rmse = float(np.sqrt(np.mean(r_comb ** 2 + t_comb ** 2 + n_comb ** 2)))
        magnitudes = np.sqrt(r_comb ** 2 + t_comb ** 2 + n_comb ** 2)
    else:
        total_rmse = float("nan")
        magnitudes = np.array([], dtype=float)

    quantiles: Dict[str, float] = {}
    if magnitudes.size:
        abs_magnitudes = np.abs(magnitudes)
        for tail in tail_probs:
            level = max(0.0, min(1.0, 1.0 - float(tail)))
            quantiles[f"{float(tail):g}"] = float(np.quantile(abs_magnitudes, level))
    else:
        for tail in tail_probs:
            quantiles[f"{float(tail):g}"] = float("nan")

    return {
        "rmse_r": rmse(r_vals),
        "rmse_t": rmse(t_vals),
        "rmse_n": rmse(n_vals),
        "rmse_total": total_rmse,
        "quantiles": quantiles,
        "count": int(combined_mask.sum()),
    }


__all__ = [
    "detect_jump_points",
    "compare_satellite_counts",
    "calculate_stats",
    "summary_metrics_from_residuals",
]
