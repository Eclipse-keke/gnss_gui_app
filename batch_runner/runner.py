from __future__ import annotations

"""Public APIs for running single or batch GNSS comparisons."""

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import threading
import traceback

from gnss_analysis.constants import DEFAULT_RESIDUAL_LIMIT

from .constants import LABEL_SAFE_RE, METRICS_HEADER
from .execution import capture_run
from .filesystem import ensure_output_dir, index_daily_files, pick_file
from .metrics import flatten_metrics, format_metrics_row, safe_write_csv
from .models import DayResult, OperationCancelled


def run_single(
    reference_file: Path,
    compare_files: Sequence[Path],
    labels: Optional[Sequence[str]],
    output_dir: Path,
    *,
    capture_output: bool = False,
    stop_event: Optional[threading.Event] = None,
    cdf_options: Optional[Dict[str, Any]] = None,
    residual_limit: float = DEFAULT_RESIDUAL_LIMIT,
) -> Tuple[str, str]:
    """Execute a single comparison synchronously."""
    if stop_event and stop_event.is_set():
        raise OperationCancelled()

    ensure_output_dir(output_dir)

    tool = None
    try:
        stdout_text, stderr_text, tool = capture_run(
            reference_file,
            compare_files,
            labels,
            output_dir,
            cdf_options=cdf_options,
            capture_output=capture_output,
            residual_limit=residual_limit,
        )
        if stop_event and stop_event.is_set():
            raise OperationCancelled()
        return stdout_text, stderr_text
    finally:
        if tool is not None:
            try:
                tool.cleanupTempFiles()
            except Exception:
                pass


def run_batch(
    start: date,
    end: date,
    gracefo_root: Path,
    compare_roots: Dict[str, Path],
    output_root: Path,
    *,
    max_workers: int = 1,
    dry_run: bool = False,
    on_progress: Optional[Callable[[float, str], None]] = None,
    csv_log_path: Optional[Path] = None,
    collect_daily_metrics: bool = False,
    daily_metrics_csv_path: Optional[Path] = None,
    stop_event: Optional[threading.Event] = None,
    cdf_options: Optional[Dict[str, Any]] = None,
    residual_limit: float = DEFAULT_RESIDUAL_LIMIT,
) -> Dict[str, Any]:
    """Run comparisons for each day in the provided range (inclusive)."""
    if start > end:
        raise ValueError("Start date must be earlier than or equal to end date.")

    reference_index = index_daily_files(gracefo_root)
    compare_indices = {label: index_daily_files(path) for label, path in compare_roots.items()}

    days: List[date] = []
    cursor = start
    while cursor <= end:
        days.append(cursor)
        cursor += timedelta(days=1)

    results: List[DayResult] = []
    csv_rows: List[List[Any]] = []
    per_label_rows: Dict[str, List[List[Any]]] = {}
    completed = 0
    skipped = 0
    errors = 0

    for idx, day in enumerate(days, start=1):
        if stop_event and stop_event.is_set():
            raise OperationCancelled()

        date_token = day.strftime("%Y%m%d")
        date_str = day.isoformat()
        ref_candidates = reference_index.get(date_token, [])
        reference_file = pick_file(ref_candidates)

        comp_paths: Dict[str, Optional[Path]] = {}
        for label, index in compare_indices.items():
            comp_paths[label] = pick_file(index.get(date_token, []))

        message_parts = [f"{date_str}: "]
        if not reference_file:
            skipped += 1
            status = "SKIP"
            message_parts.append("reference not found")
            results.append(
                DayResult(
                    date_str=date_str,
                    status=status,
                    returncode=None,
                    gnv_exists=False,
                    used={label: False for label in comp_paths},
                    gnv_path=None,
                    comp_paths={label: path.as_posix() if path else None for label, path in comp_paths.items()},
                    used_labels=list(comp_paths.keys()),
                    stdout_log_path=None,
                    stderr_log_path=None,
                    message=" ".join(message_parts),
                )
            )
            if on_progress:
                on_progress(idx / len(days) * 100.0, results[-1].message)
            continue

        missing_labels = [label for label, path in comp_paths.items() if path is None]
        if missing_labels:
            skipped += 1
            status = "SKIP"
            message_parts.append(f"missing comparisons: {', '.join(missing_labels)}")
            results.append(
                DayResult(
                    date_str=date_str,
                    status=status,
                    returncode=None,
                    gnv_exists=True,
                    used={label: path is not None for label, path in comp_paths.items()},
                    gnv_path=reference_file.as_posix(),
                    comp_paths={label: path.as_posix() if path else None for label, path in comp_paths.items()},
                    used_labels=list(comp_paths.keys()),
                    stdout_log_path=None,
                    stderr_log_path=None,
                    message=" ".join(message_parts),
                )
            )
            if on_progress:
                on_progress(idx / len(days) * 100.0, results[-1].message)
            continue

        day_output_dir = output_root / date_str.replace("-", "")
        ensure_output_dir(day_output_dir)

        try:
            if dry_run:
                stdout_text = ""
                stderr_text = ""
                tool_summary = None
                stdout_path = None
                stderr_path = None
            else:
                compare_list: List[Path] = [comp_paths[label] for label in comp_paths]  # type: ignore[list-item]
                stdout_text, stderr_text, tool = capture_run(
                    reference_file,
                    compare_list,
                    list(comp_paths.keys()),
                    day_output_dir,
                    cdf_options=cdf_options,
                    capture_output=True,
                    residual_limit=residual_limit,
                )
                tool_summary = getattr(tool, "latest_summary", None)
                stdout_path = day_output_dir / "stdout.log"
                stderr_path = day_output_dir / "stderr.log"
                stdout_path.write_text(stdout_text, encoding="utf-8")
                stderr_path.write_text(stderr_text, encoding="utf-8")
                try:
                    tool.cleanupTempFiles()
                except Exception:
                    pass

            status = "OK"
            completed += 1
            message_parts.append("processed")

            label_metrics: Dict[str, Dict[str, Any]] = {}
            aggregate_entry = tool_summary.get("aggregate") if tool_summary else None
            aggregate_metrics_flat = flatten_metrics(aggregate_entry)
            if tool_summary:
                for label, entry in (tool_summary.get("per_label") or {}).items():
                    flattened = flatten_metrics(entry)
                    if flattened:
                        label_metrics[label] = flattened

                row = format_metrics_row(date_str, aggregate_metrics_flat)
                if row:
                    csv_rows.append(row)

                for label, entry in label_metrics.items():
                    label_row = format_metrics_row(date_str, entry)
                    if label_row:
                        per_label_rows.setdefault(label, []).append(label_row)

            result = DayResult(
                date_str=date_str,
                status=status,
                returncode=0,
                gnv_exists=True,
                used={label: True for label in comp_paths},
                gnv_path=reference_file.as_posix(),
                comp_paths={label: path.as_posix() if path else None for label, path in comp_paths.items()},
                used_labels=list(comp_paths.keys()),
                stdout_log_path=None if dry_run else stdout_path.as_posix(),
                stderr_log_path=None if dry_run else stderr_path.as_posix(),
                message=" ".join(message_parts),
                summary=tool_summary,
                aggregate_metrics=aggregate_entry,
                label_metrics=label_metrics if label_metrics else None,
            )
            results.append(result)
            if on_progress:
                on_progress(idx / len(days) * 100.0, result.message)
        except OperationCancelled:
            raise
        except Exception:
            errors += 1
            status = "ERROR"
            tb = traceback.format_exc()
            message_parts.append("failed")
            results.append(
                DayResult(
                    date_str=date_str,
                    status=status,
                    returncode=1,
                    gnv_exists=True,
                    used={label: True for label in comp_paths},
                    gnv_path=reference_file.as_posix(),
                    comp_paths={label: path.as_posix() if path else None for label, path in comp_paths.items()},
                    used_labels=list(comp_paths.keys()),
                    stdout_log_path=None,
                    stderr_log_path=tb,
                    message=" ".join(message_parts),
                )
            )
            if on_progress:
                on_progress(idx / len(days) * 100.0, results[-1].message)

    if csv_log_path and csv_rows:
        safe_write_csv(csv_log_path, METRICS_HEADER, csv_rows)

    if collect_daily_metrics and daily_metrics_csv_path:
        for label, rows in per_label_rows.items():
            label_safe = LABEL_SAFE_RE.sub("_", label)
            path = daily_metrics_csv_path.with_name(f"{daily_metrics_csv_path.stem}_{label_safe}.csv")
            safe_write_csv(path, METRICS_HEADER, rows)

    summary = {
        "total_days": len(days),
        "completed": completed,
        "skipped": skipped,
        "errors": errors,
        "results": results,
        "cancelled": False,
        "max_workers": max_workers,
    }
    return summary


__all__ = ["run_batch", "run_single"]
