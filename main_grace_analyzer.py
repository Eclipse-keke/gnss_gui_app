from __future__ import annotations

"""Legacy compatibility layer for the reorganised GNSS analysis package."""

from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from gnss_analysis.constants import (
    DEFAULT_RESIDUAL_LIMIT,
    GPS_EPOCH,
    GRACE_EPOCH,
    MJD_EPOCH,
    SUMMARY_TAIL_PROBS,
)
from gnss_analysis.logging import Log, Logger
from gnss_analysis.models import PositionData, ResidualData, ResidualMatchStats, StatsResult
from gnss_analysis.plotting import generate_cdf_outputs as _generate_cdf_outputs
from gnss_analysis.plotting import plot_residuals as _plot_residuals
from gnss_analysis.reports import write_residuals_to_file as writeResidualsToFile
from gnss_analysis.stats import (
    calculate_stats as calculateStats,
    compare_satellite_counts,
    detect_jump_points,
    summary_metrics_from_residuals,
)
from gnss_analysis.tool import GnssComparisonTool
from gnss_analysis.cli import main as _cli_main, parse_arguments as _parse_arguments
from gnss_analysis.utils import ensure_unique_labels, mjd_to_datetime, xyz_to_rtn

# Backwards-compatible names -------------------------------------------------
parseArguments = _parse_arguments
main = _cli_main


def plotResidualsComparison(
    residualsList: List[List[ResidualData]],
    labels: List[str],
    outputDir: Path,
    hoursPerSegment: int = 24,
    jump_results: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    residual_limit: float = DEFAULT_RESIDUAL_LIMIT,
) -> None:
    """Compatibility wrapper that dispatches to the refactored plotting helper."""
    include_overview = outputDir.name != "plot"
    include_individual = outputDir.name != "diff"
    _plot_residuals(
        residualsList,
        labels,
        outputDir,
        include_overview=include_overview,
        include_individual=include_individual,
        hours_per_segment=hoursPerSegment,
        jump_results=jump_results,
        residual_limit=residual_limit,
    )


def generate_cdf_outputs(
    residuals_list: List[List[ResidualData]],
    labels: List[str],
    plot_dir: Path,
    diff_dir: Path,
    report_dir: Path,
    cdf_options: Optional[Dict[str, Any]],
) -> None:
    """Expose the refactored CDF helper under its historical name."""
    _generate_cdf_outputs(residuals_list, labels, plot_dir, diff_dir, report_dir, cdf_options)


def generateReport(
    stats: Dict[str, StatsResult],
    residualsList: List[List[ResidualData]],
    labels: List[str],
    outputDir: Path,
) -> None:
    tool = GnssComparisonTool()
    tool.generateReport(stats, residualsList, labels, outputDir)


def runComparison(
    referenceFile: Path,
    compareFiles: List[Path],
    labels: Optional[List[str]],
    outputDir: Path,
    cdf_options: Optional[Dict[str, Any]] = None,
    residual_limit: float = DEFAULT_RESIDUAL_LIMIT,
) -> None:
    tool = GnssComparisonTool()
    try:
        tool.runComparison(
            referenceFile,
            compareFiles,
            labels,
            outputDir,
            cdf_options=cdf_options,
            residual_limit=residual_limit,
        )
    finally:
        tool.cleanupTempFiles()


__all__ = [
    "DEFAULT_RESIDUAL_LIMIT",
    "GPS_EPOCH",
    "GRACE_EPOCH",
    "MJD_EPOCH",
    "SUMMARY_TAIL_PROBS",
    "Logger",
    "Log",
    "PositionData",
    "ResidualData",
    "ResidualMatchStats",
    "StatsResult",
    "GnssComparisonTool",
    "mjd_to_datetime",
    "xyz_to_rtn",
    "ensure_unique_labels",
    "detect_jump_points",
    "compare_satellite_counts",
    "calculateStats",
    "summary_metrics_from_residuals",
    "writeResidualsToFile",
    "plotResidualsComparison",
    "generate_cdf_outputs",
    "generateReport",
    "runComparison",
    "parseArguments",
    "main",
]
