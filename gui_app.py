"""Entry point for the GNSS residual comparison GUI."""

from __future__ import annotations

from pathlib import Path
import sys

# Ensure batch_runner can be imported even when launched from other directories
sys.path.insert(0, str(Path(__file__).parent.resolve()))

from gnss_gui import App, run_app  # noqa: E402

__all__ = ["App", "run_app"]


if __name__ == "__main__":
    run_app()
