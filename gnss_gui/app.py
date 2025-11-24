from __future__ import annotations

"""Tkinter application bootstrap for the GNSS GUI."""

import tkinter as tk

from .controller import AppController
from .layout import build_interface
from .state import ApplicationState


class App(tk.Tk):
    """Tk application wrapping the batch runner for interactive use."""

    def __init__(self) -> None:
        super().__init__()

        self.title("GNSS Residual Comparison (GUI + Batch)")
        self.geometry("1280x700")
        try:
            # Placeholder icon; ignore errors if the platform does not support ico files
            self.iconbitmap("")
        except Exception:
            pass

        self.state_vars = ApplicationState(self)
        self.controller = AppController(self, self.state_vars)

        build_interface(self, self.state_vars, self.controller)
        self.state_vars.apply_defaults()
        self.controller.log_info("Welcome to the GNSS residual comparison GUI.")

        self.after(100, self.controller.drain_queue)
        self.protocol("WM_DELETE_WINDOW", self.controller.on_close)


def run_app() -> None:
    """Convenience wrapper to launch the GUI."""
    App().mainloop()


__all__ = ["App", "run_app"]
