from __future__ import annotations

"""Helpers responsible for invoking the GnssComparisonTool."""

import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from gnss_analysis.constants import DEFAULT_RESIDUAL_LIMIT
from gnss_analysis.tool import GnssComparisonTool


def capture_run(
    reference: Path,
    compare_files: Sequence[Path],
    labels: Optional[Sequence[str]],
    output_dir: Path,
    *,
    cdf_options: Optional[Dict[str, Any]] = None,
    capture_output: bool = False,
    residual_limit: float = DEFAULT_RESIDUAL_LIMIT,
) -> Tuple[str, str, GnssComparisonTool]:
    tool = GnssComparisonTool()
    stdout_buf: Optional[io.StringIO] = io.StringIO() if capture_output else None
    stderr_buf: Optional[io.StringIO] = io.StringIO() if capture_output else None

    context_stdout = redirect_stdout(stdout_buf) if stdout_buf else ContextlibNull()
    context_stderr = redirect_stderr(stderr_buf) if stderr_buf else ContextlibNull()

    with context_stdout, context_stderr:
        tool.runComparison(
            reference,
            list(compare_files),
            list(labels) if labels else None,
            output_dir,
            cdf_options=cdf_options,
            residual_limit=residual_limit,
        )

    stdout_value = stdout_buf.getvalue() if stdout_buf else ""
    stderr_value = stderr_buf.getvalue() if stderr_buf else ""
    return stdout_value, stderr_value, tool


class ContextlibNull:
    """Minimal context manager used when we skip redirection."""

    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        return False


__all__ = ["ContextlibNull", "capture_run"]
