from __future__ import annotations

"""Command-line interface helpers for the GNSS analysis toolkit."""

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from .logging import Log
from .tool import GnssComparisonTool


def parse_arguments(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "GRACE GNSS position residual comparison tool. "
            "Compares multiple POS files against a reference and analyses the RTN residuals."
        )
    )

    parser.add_argument("reference", type=Path, help="Path to the reference POS file.")
    parser.add_argument("files", type=Path, nargs="+", help="POS files to compare with the reference.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("gnss_comparison_results"),
        help="Directory to save comparison results (default: gnss_comparison_results).",
    )
    parser.add_argument(
        "--labels",
        nargs="+",
        help="Optional custom labels for each compared POS file (must match the number of input files).",
    )
    parser.add_argument(
        "--enable-cdf",
        action="store_true",
        help="Generate CDF plots and quantile statistics for the residuals.",
    )
    parser.add_argument(
        "--cdf-tail",
        type=float,
        action="append",
        help="Additional CDF tail probabilities (0 < p < 1). Can be specified multiple times.",
    )

    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point for the command-line interface."""
    tool = GnssComparisonTool()
    try:
        args = parse_arguments(argv)
        cdf_options = None
        if args.enable_cdf:
            tails = args.cdf_tail or []
            tail_probs = []
            try:
                tail_probs = sorted({float(t) for t in tails if 0.0 < float(t) < 1.0}, reverse=True)
            except Exception:
                tail_probs = []
            cdf_options = {"enabled": True}
            if tail_probs:
                cdf_options["tail_probs"] = tuple(tail_probs)

        tool.runComparison(args.reference, args.files, args.labels, args.output, cdf_options=cdf_options)
        return 0
    except KeyboardInterrupt:
        Log.warning("Operation cancelled!")
        return 130
    except Exception as exc:
        Log.error(f"Processing encountered an error: {exc}")
        return 1
    finally:
        tool.cleanupTempFiles()


__all__ = ["parse_arguments", "main"]
