from __future__ import annotations

"""State container for Tkinter variables used across the GNSS GUI."""

from pathlib import Path
import tkinter as tk

from gnss_analysis.constants import DEFAULT_RESIDUAL_LIMIT


class ApplicationState:
    """Encapsulates all Tkinter variables required by the GUI."""

    def __init__(self, master: tk.Misc) -> None:
        self.ref = tk.StringVar(master)
        self.comps = tk.StringVar(master)
        self.single_out = tk.StringVar(master)
        self.gracefo = tk.StringVar(master)
        self.comp1_label = tk.StringVar(master)
        self.comp1_path = tk.StringVar(master)
        self.comp2_label = tk.StringVar(master)
        self.comp2_path = tk.StringVar(master)
        self.extra = tk.StringVar(master)
        self.start = tk.StringVar(master)
        self.end = tk.StringVar(master)
        self.out = tk.StringVar(master)
        self.workers = tk.IntVar(master, value=5)
        self.dry = tk.BooleanVar(master, value=False)
        self.enable_metrics_csv = tk.BooleanVar(master, value=False)
        self.status = tk.StringVar(master, value="Ready")
        self.residual_limit = tk.StringVar(master, value=str(DEFAULT_RESIDUAL_LIMIT))

    def apply_defaults(self) -> None:
        """Populate default values for newly created widgets."""
        cwd = Path.cwd()
        self.gracefo.set("F:/grace_2020_batch/gracefo")
        self.out.set(str((cwd / "gnss_batch_outputs").resolve()))
        self.single_out.set(str((cwd / "gnss_single_output").resolve()))
        self.start.set("2020-01-01")
        self.end.set("2020-12-31")
        self.workers.set(5)
        self.comp1_label.set("")
        self.comp1_path.set("")
        self.comp2_label.set("")
        self.comp2_path.set("")
        self.extra.set("")
        self.ref.set("")
        self.comps.set("")


__all__ = ["ApplicationState"]
