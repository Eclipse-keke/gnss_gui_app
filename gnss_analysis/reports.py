from __future__ import annotations

"""Reporting helpers for GNSS analysis outputs."""

from pathlib import Path
from typing import Dict, List
import datetime

from .logging import Log
from .models import ResidualData, StatsResult


def write_residuals_to_file(residuals: List[ResidualData], output_file: Path) -> None:
    """Write residual records to disk."""
    try:
        with open(output_file, "w", encoding="utf-8") as handle:
            handle.write("# Residuals in RTN coordinate frame\n")
            handle.write("# Columns: Datetime(UTC), R[m], T[m], N[m], SDX[m], SDY[m], SDZ[m], NS, Type\n")
            handle.write("# -------------------------------------------------------------\n")
            for res in residuals:
                handle.write(
                    f"{res.datetime.strftime('%Y-%m-%d %H:%M:%S.%f')}, "
                    f"{res.r:.6f}, {res.t:.6f}, {res.n:.6f}, "
                    f"{res.sdx:.6f}, {res.sdy:.6f}, {res.sdz:.6f}, "
                    f"{res.ns}, {res.type}\n"
                )
        Log.info(f"Residual data written to: {output_file}")
    except Exception as exc:
        Log.error(f"Failed to write residual data file: {exc}")
        raise


def write_summary_report(
    report_path: Path,
    labels: List[str],
    stats_map: Dict[str, StatsResult],
    jump_results: Dict[str, List[Dict]],
    ns_diffs_summary: Dict[str, int],
    parse_anomalies: Dict[str, List[str]],
) -> None:
    """Generate the human-readable summary report."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    anomalies_present = any(parse_anomalies.values())

    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write("GNSS residual comparison report (RTN frame)")
        handle.write("=" * 50 + "\n\n")
        handle.write(f"Generated on: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        handle.write("Statistics:\n")
        handle.write("-" * 30 + "\n")
        for label in labels:
            if label not in stats_map:
                continue
            stat = stats_map[label]
            handle.write(f"\n{label}:\n")
            handle.write(f"{'':<10} {'R':>10} {'T':>10} {'N':>10}\n")
            handle.write(f"{'RMSE':<10} {stat.rRmse:>10.3f} {stat.tRmse:>10.3f} {stat.nRmse:>10.3f}\n")
            handle.write(f"{'Max':<10} {stat.rMax:>10.3f} {stat.tMax:>10.3f} {stat.nMax:>10.3f}\n")
            handle.write(f"Record count: {stat.count}\n")

        handle.write("\n\nJump Detection (RTN):\n")
        handle.write("-" * 30 + "\n")
        for label in labels:
            jumps = jump_results.get(label, [])
            handle.write(f"{label}: {len(jumps)} jumps detected\n")

        handle.write("\n\nSatellite count differences:\n")
        handle.write("-" * 30 + "\n")
        for label in labels:
            count = ns_diffs_summary.get(label, 0)
            if count > 0:
                handle.write(
                    f"{label}: {count} epochs with different satellite counts (see {label}_ns_diff.txt)\n"
                )
            else:
                handle.write(f"{label}: no satellite count differences found compared to reference\n")

        handle.write("\n\nParsing anomalies:\n")
        handle.write("-" * 30 + "\n")
        if anomalies_present:
            for source_label in sorted(parse_anomalies.keys()):
                notes = parse_anomalies[source_label]
                if not notes:
                    continue
                handle.write(
                    f"{source_label}: {len(notes)} line(s) skipped because parts[5] == 0 (see parse_anomalies.txt)\n"
                )
        else:
            handle.write("No parsing anomalies detected.\n")

    Log.info(f"Report written to: {report_path}")

    if anomalies_present:
        anomalies_file = report_path.parent / "parse_anomalies.txt"
        with open(anomalies_file, "w", encoding="utf-8") as handle:
            handle.write("# Lines skipped during parsing because parts[5] == 0\n")
            for source_label in sorted(parse_anomalies.keys()):
                notes = parse_anomalies[source_label]
                if not notes:
                    continue
                handle.write(f"\n[{source_label}]\n")
                for note in notes:
                    handle.write(f"{note}\n")
        Log.info(f"Parse anomalies written to: {anomalies_file}")
    else:
        Log.info("No parsing anomalies detected.")


__all__ = ["write_residuals_to_file", "write_summary_report"]
