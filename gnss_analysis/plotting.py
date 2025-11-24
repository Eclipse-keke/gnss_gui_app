from __future__ import annotations

"""Plotting utilities for GNSS residual analysis."""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple
import datetime

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.dates import DateFormatter, HourLocator

from .constants import DEFAULT_RESIDUAL_LIMIT
from .logging import Log
from .models import ResidualData
from .stats import calculate_stats

PLOT_STYLE = {
    "font.size": 10,
    "axes.labelsize": 10,
    "axes.titlesize": 12,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "font.family": "serif",
    "grid.alpha": 0.3,
}


def _draw_vertical_jump_lines(axes: Sequence, jump_times: Iterable[datetime.datetime]) -> None:
    times = list(jump_times)
    if not times:
        return
    for axis in axes:
        for instant in times:
            axis.axvline(
                instant,
                linestyle="--",
                linewidth=0.8,
                color="k",
                alpha=0.3,
                ymin=0.0,
                ymax=1.0,
            )


def _split_into_contiguous_segments(times: List[datetime.datetime], values: List[float]) -> List[Tuple[List[datetime.datetime], List[float]]]:
    if not times:
        return []

    paired = sorted(zip(times, values), key=lambda pair: pair[0])
    times_sorted = [p[0] for p in paired]
    vals_sorted = [p[1] for p in paired]
    if len(times_sorted) == 1:
        return [(times_sorted, vals_sorted)]

    deltas = [
        max((times_sorted[i] - times_sorted[i - 1]).total_seconds(), 0.0)
        for i in range(1, len(times_sorted))
    ]
    median_delta = float(np.median(deltas)) if deltas else 1.0
    if median_delta <= 0.0:
        median_delta = 1.0
    max_gap_seconds = max(1.0, median_delta * 3.0)

    segments: List[Tuple[List[datetime.datetime], List[float]]] = []
    start_idx = 0
    for i in range(1, len(times_sorted)):
        gap = (times_sorted[i] - times_sorted[i - 1]).total_seconds()
        if gap > max_gap_seconds:
            segments.append((times_sorted[start_idx:i], vals_sorted[start_idx:i]))
            start_idx = i
    segments.append((times_sorted[start_idx:], vals_sorted[start_idx:]))
    return segments


def plot_residuals(
    residuals_list: List[List[ResidualData]],
    labels: List[str],
    output_dir,
    *,
    include_overview: bool,
    include_individual: bool,
    hours_per_segment: int = 24,
    jump_results: Optional[Dict[str, List[Dict]]]=None,
    residual_limit: float = DEFAULT_RESIDUAL_LIMIT,
) -> None:
    """Generate residual plots grouped by time segments."""
    plt.rcParams.update(PLOT_STYLE)

    if not residuals_list or not any(residuals_list):
        Log.error("No valid residual data available for plotting")
        return

    output_dir.mkdir(parents=True, exist_ok=True)

    flattened = [item for residuals in residuals_list for item in residuals]
    stats_map = calculate_stats(flattened)

    all_times = [res.datetime for res in flattened]
    if not all_times:
        Log.warning("Unable to determine plotting range: no timestamps found")
        return

    start_time = min(all_times)
    end_time = max(all_times)

    segments: List[Tuple[datetime.datetime, datetime.datetime]] = []
    current = start_time
    delta = datetime.timedelta(hours=hours_per_segment)
    while current < end_time:
        segments.append((current, current + delta))
        current += delta
    if not segments:
        segments.append((start_time, end_time))

    colors = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#8c564b"]
    line_styles = ["-", "--", ":", "-.", (0, (3, 1, 1, 1))]

    for seg_idx, (seg_start, seg_end) in enumerate(segments):
        segmented = []
        for residuals in residuals_list:
            segmented.append([r for r in residuals if seg_start <= r.datetime < seg_end])

        if not any(segmented):
            continue

        if include_overview:
            fig, axes = plt.subplots(4, 1, figsize=(16, 10), sharex=True)
            fig.suptitle(
                f"Error Comparison: {seg_start.strftime('%Y-%m-%d %H:%M')} to {seg_end.strftime('%H:%M')}"
            )

            for ax_idx, component in enumerate(("r", "t", "n")):
                axis = axes[ax_idx]
                for idx, (residuals, label) in enumerate(zip(segmented, labels)):
                    if not residuals:
                        continue
                    times = [res.datetime for res in residuals]
                    values = [getattr(res, component) for res in residuals]
                    segments_to_plot = _split_into_contiguous_segments(times, values)
                    first_segment = True
                    for t_seg, v_seg in segments_to_plot:
                        if not t_seg:
                            continue
                        axis.plot(
                            t_seg,
                            v_seg,
                            color=colors[idx % len(colors)],
                            linestyle=line_styles[idx % len(line_styles)],
                            linewidth=1.2,
                            label=label if first_segment else "_nolegend_",
                        )
                        first_segment = False

                axis.set_ylabel(f"{component.upper()} (m)")
                axis.grid(True, linestyle=":", alpha=0.5)
                axis.axhline(0, color="black", linestyle="--", linewidth=0.8)
                axis.set_ylim(-residual_limit, residual_limit)
                if seg_idx == 0:
                    axis.legend()

            sat_axis = axes[3]
            for idx, (residuals, label) in enumerate(zip(segmented, labels)):
                if not residuals:
                    continue
                times = [res.datetime for res in residuals]
                values = [res.ns for res in residuals]
                segments_to_plot = _split_into_contiguous_segments(times, values)
                first_segment = True
                for t_seg, v_seg in segments_to_plot:
                    sat_axis.plot(
                        t_seg,
                        v_seg,
                        color=colors[idx % len(colors)],
                        linewidth=1.2,
                        label=label if first_segment else "_nolegend_",
                    )
                    first_segment = False
            sat_axis.set_ylabel("PRN")
            sat_axis.grid(True, linestyle=":", alpha=0.5)
            sat_axis.xaxis.set_major_locator(HourLocator(interval=1))
            sat_axis.xaxis.set_major_formatter(DateFormatter("%H:%M"))
            plt.xticks(rotation=45)
            plt.tight_layout()

            filename = output_dir / f"residuals_compare_{seg_idx + 1:02d}.png"
            fig.savefig(filename, dpi=300, bbox_inches="tight")
            plt.close(fig)
            Log.info(f"Saved comparison figure: {filename}")

        if include_individual:
            for idx, (residuals, label) in enumerate(zip(segmented, labels)):
                if not residuals:
                    continue
                fig, axes = plt.subplots(4, 1, figsize=(16, 10), sharex=True)
                fig.suptitle(
                    f"{label} Error: {seg_start.strftime('%Y-%m-%d %H:%M')} to {seg_end.strftime('%H:%M')}"
                )

                for ax_idx, component in enumerate(("r", "t", "n")):
                    axis = axes[ax_idx]
                    times = [res.datetime for res in residuals]
                    values = [getattr(res, component) for res in residuals]
                    segments_to_plot = _split_into_contiguous_segments(times, values)
                    first_segment = True
                    for t_seg, v_seg in segments_to_plot:
                        if not t_seg:
                            continue
                        axis.plot(
                            t_seg,
                            v_seg,
                            color=colors[idx % len(colors)],
                            linewidth=1.2,
                            label=label if first_segment else "_nolegend_",
                        )
                        first_segment = False

                    axis.set_ylabel(f"{component.upper()} (m)")
                    axis.grid(True, linestyle=":", alpha=0.5)
                    axis.axhline(0, color="black", linestyle="--", linewidth=0.8)
                    axis.set_ylim(-residual_limit, residual_limit)

                    if stats_map and label in stats_map:
                        stat = stats_map[label]
                        text = (
                            f"RMSE: {getattr(stat, f'{component}Rmse'):.3f}m\n"
                            f"Max: {getattr(stat, f'{component}Max'):.3f}m"
                        )
                        axis.text(
                            0.02,
                            0.95,
                            text,
                            transform=axis.transAxes,
                            va="top",
                            ha="left",
                            bbox=dict(facecolor="white", alpha=0.8),
                        )

                sat_axis = axes[3]
                times = [res.datetime for res in residuals]
                values = [res.ns for res in residuals]
                segments_to_plot = _split_into_contiguous_segments(times, values)
                first_segment = True
                for t_seg, v_seg in segments_to_plot:
                    sat_axis.plot(
                        t_seg,
                        v_seg,
                        color=colors[idx % len(colors)],
                        linewidth=1.2,
                        label=label if first_segment else "_nolegend_",
                    )
                    first_segment = False

                sat_axis.set_ylabel("PRN")
                sat_axis.grid(True, linestyle=":", alpha=0.5)

                if jump_results:
                    jump_times = [
                        entry["time"]
                        for entry in jump_results.get(label, [])
                        if seg_start <= entry["time"] < seg_end
                    ]
                    _draw_vertical_jump_lines(axes, sorted(set(jump_times)))

                sat_axis.xaxis.set_major_locator(HourLocator(interval=1))
                sat_axis.xaxis.set_major_formatter(DateFormatter("%H:%M"))
                plt.xticks(rotation=45)
                plt.tight_layout()

                filename = output_dir / f"{label}_residuals_{seg_idx + 1:02d}.png"
                fig.savefig(filename, dpi=300, bbox_inches="tight")
                plt.close(fig)
                Log.info(f"Saved individual figure: {filename}")


def generate_cdf_outputs(
    residuals_list: List[List[ResidualData]],
    labels: List[str],
    plot_dir,
    diff_dir,
    report_dir,
    cdf_options: Optional[Dict[str, any]],
) -> None:
    """Generate CDF plot assets and quantile summaries."""
    options = cdf_options or {}
    tail_candidates = options.get("tail_probs")
    tail_probs: List[float] = []
    if tail_candidates:
        try:
            tail_probs = sorted(
                {float(prob) for prob in tail_candidates if 0.0 < float(prob) < 1.0},
                reverse=True,
            )
        except Exception:
            tail_probs = []
    if not tail_probs:
        tail_probs = [0.1, 0.01, 0.001, 0.0001, 0.00001, 0.000001]

    magnitude_map: Dict[str, np.ndarray] = {}
    component_map: Dict[str, Dict[str, np.ndarray]] = {}

    for label, residuals in zip(labels, residuals_list):
        if not residuals:
            continue
        r_vals = np.asarray([res.r for res in residuals], dtype=float)
        t_vals = np.asarray([res.t for res in residuals], dtype=float)
        n_vals = np.asarray([res.n for res in residuals], dtype=float)

        mask_mag = np.isfinite(r_vals) & np.isfinite(t_vals) & np.isfinite(n_vals)
        magnitudes = np.sqrt(r_vals[mask_mag] ** 2 + t_vals[mask_mag] ** 2 + n_vals[mask_mag] ** 2)
        if magnitudes.size == 0:
            continue

        magnitude_map[label] = np.abs(magnitudes)
        component_map[label] = {
            "R": np.abs(r_vals[np.isfinite(r_vals)]),
            "T": np.abs(t_vals[np.isfinite(t_vals)]),
            "N": np.abs(n_vals[np.isfinite(n_vals)]),
        }

    if not magnitude_map:
        Log.warning("CDF generation skipped: no valid residual data.")
        return

    plt.rcParams.update(PLOT_STYLE)
    fig, axis = plt.subplots(figsize=(8, 5))
    for label, values in magnitude_map.items():
        if values.size == 0:
            continue
        sorted_vals = np.sort(values)
        y = np.arange(1, sorted_vals.size + 1, dtype=float) / sorted_vals.size
        axis.step(sorted_vals, y, where="post", label=label)

    axis.set_xlabel("|RTN| residual magnitude (m)")
    axis.set_ylabel("CDF")
    axis.set_title("Residual magnitude CDF")
    axis.set_ylim(0.0, 1.0)
    axis.grid(True, linestyle=":", alpha=0.4)
    axis.legend()

    for target_dir in (plot_dir, diff_dir):
        try:
            target_path = target_dir / "cdf_methods.png"
            fig.savefig(target_path, dpi=300, bbox_inches="tight")
            Log.info(f"CDF figure saved: {target_path}")
        except Exception as exc:
            Log.warning(f"Failed to save CDF figure at {target_path}: {exc}")
    plt.close(fig)

    quant_levels = [max(0.0, min(1.0, 1.0 - tail)) for tail in tail_probs]
    quant_file = report_dir / "cdf_quantiles.txt"
    with open(quant_file, "w", encoding="utf-8") as handle:
        handle.write("Tail probability (1-CDF) quantiles for |RTN| magnitude and |R|/|T|/|N| (unit: m)\n")
        for label in labels:
            if label not in magnitude_map:
                continue
            mags = magnitude_map[label]
            comps = component_map[label]
            handle.write(f"\n{label}:\n")
            handle.write("tail_prob,|RTN|,|R|,|T|,|N|\n")
            for tail_prob, level in zip(tail_probs, quant_levels):
                level = max(0.0, min(1.0, level))

                def _quant(arr: np.ndarray) -> float:
                    if arr.size == 0:
                        return float("nan")
                    return float(np.quantile(arr, level))

                mag_val = _quant(mags)
                r_val = _quant(comps["R"])
                t_val = _quant(comps["T"])
                n_val = _quant(comps["N"])
                handle.write(f"{tail_prob:.6g},{mag_val:.6e},{r_val:.6e},{t_val:.6e},{n_val:.6e}\n")
    Log.info(f"CDF quantiles saved: {quant_file}")


__all__ = [
    "plot_residuals",
    "generate_cdf_outputs",
]
