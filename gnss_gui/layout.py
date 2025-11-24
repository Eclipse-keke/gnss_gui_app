from __future__ import annotations

"""UI construction helpers for the GNSS GUI."""

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .controller import AppController
    from .state import ApplicationState


def build_interface(app: tk.Tk, state: "ApplicationState", controller: "AppController") -> None:
    notebook = ttk.Notebook(app)
    notebook.pack(fill=tk.BOTH, expand=True)

    frm_single = ttk.Frame(notebook)
    frm_batch = ttk.Frame(notebook)
    notebook.add(frm_single, text="Single Run")
    notebook.add(frm_batch, text="Batch Run")

    btn_single = build_single_tab(frm_single, state, controller)
    btn_batch = build_batch_tab(frm_batch, state, controller)

    progressbar, btn_stop = build_bottom_bar(app, state, controller)
    log_widget = build_log_panel(app)

    controller.register_widgets(
        progressbar=progressbar,
        log_widget=log_widget,
        stop_button=btn_stop,
        single_button=btn_single,
        batch_button=btn_batch,
    )


def build_single_tab(parent: ttk.Frame, state: "ApplicationState", controller: "AppController") -> ttk.Button:
    pad = dict(padx=8, pady=6)

    row1 = ttk.Frame(parent)
    row1.pack(fill=tk.X, **pad)
    ttk.Label(row1, text="Reference file (GNV1B .txt):").pack(side=tk.LEFT)
    ttk.Entry(row1, textvariable=state.ref).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
    ttk.Button(
        row1,
        text="Browse...",
        command=lambda: controller.choose_file(state.ref, [("Text", "*.txt"), ("All", "*.*")]),
    ).pack(side=tk.LEFT)

    row2 = ttk.Frame(parent)
    row2.pack(fill=tk.X, **pad)
    ttk.Label(row2, text="Comparison files (.pos, multiple allowed):").pack(side=tk.LEFT)
    ttk.Entry(row2, textvariable=state.comps).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
    ttk.Button(row2, text="Browse...", command=controller.choose_many_pos).pack(side=tk.LEFT)

    row3 = ttk.Frame(parent)
    row3.pack(fill=tk.X, **pad)
    ttk.Label(row3, text="Output directory:").pack(side=tk.LEFT)
    ttk.Entry(row3, textvariable=state.single_out).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
    ttk.Button(row3, text="Choose...", command=lambda: controller.choose_dir(state.single_out)).pack(side=tk.LEFT)

    row_limit = ttk.Frame(parent)
    row_limit.pack(fill=tk.X, **pad)
    ttk.Label(row_limit, text="Residual axis limit (+/- m):").pack(side=tk.LEFT)
    ttk.Spinbox(
        row_limit,
        from_=0.5,
        to=500.0,
        increment=0.5,
        width=8,
        textvariable=state.residual_limit,
    ).pack(side=tk.LEFT, padx=6)
    ttk.Label(row_limit, text="Applies to all plots").pack(side=tk.LEFT, padx=(4, 0))

    row4 = ttk.Frame(parent)
    row4.pack(fill=tk.X, **pad)
    btn_single = ttk.Button(row4, text="Run Single Comparison", command=controller.on_run_single)
    btn_single.pack(side=tk.RIGHT)
    return btn_single


def build_batch_tab(parent: ttk.Frame, state: "ApplicationState", controller: "AppController") -> ttk.Button:
    pad = dict(padx=8, pady=6)

    row1 = ttk.Frame(parent)
    row1.pack(fill=tk.X, **pad)
    ttk.Label(row1, text="GRACEFO root directory:").pack(side=tk.LEFT)
    ttk.Entry(row1, textvariable=state.gracefo).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
    ttk.Button(row1, text="Browse...", command=lambda: controller.choose_dir(state.gracefo)).pack(side=tk.LEFT)

    row2 = ttk.Frame(parent)
    row2.pack(fill=tk.X, **pad)
    ttk.Label(row2, text="Comparison 1 label:").pack(side=tk.LEFT)
    ttk.Entry(row2, width=12, textvariable=state.comp1_label).pack(side=tk.LEFT)
    ttk.Label(row2, text="Directory:").pack(side=tk.LEFT, padx=(10, 0))
    ttk.Entry(row2, textvariable=state.comp1_path).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
    ttk.Button(row2, text="Browse...", command=lambda: controller.choose_dir(state.comp1_path)).pack(side=tk.LEFT)

    row3 = ttk.Frame(parent)
    row3.pack(fill=tk.X, **pad)
    ttk.Label(row3, text="Comparison 2 label:").pack(side=tk.LEFT)
    ttk.Entry(row3, width=12, textvariable=state.comp2_label).pack(side=tk.LEFT)
    ttk.Label(row3, text="Directory:").pack(side=tk.LEFT, padx=(10, 0))
    ttk.Entry(row3, textvariable=state.comp2_path).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
    ttk.Button(row3, text="Browse...", command=lambda: controller.choose_dir(state.comp2_path)).pack(side=tk.LEFT)

    row_extra = ttk.Frame(parent)
    row_extra.pack(fill=tk.X, **pad)
    ttk.Label(row_extra, text="Additional comparisons (optional, label=path;label=path):").pack(side=tk.LEFT)
    ttk.Entry(row_extra, textvariable=state.extra).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)

    row4 = ttk.Frame(parent)
    row4.pack(fill=tk.X, **pad)
    ttk.Label(row4, text="Start date:").pack(side=tk.LEFT)
    ttk.Entry(row4, width=12, textvariable=state.start).pack(side=tk.LEFT)
    ttk.Label(row4, text="End date:").pack(side=tk.LEFT, padx=(12, 0))
    ttk.Entry(row4, width=12, textvariable=state.end).pack(side=tk.LEFT, padx=(0, 12))

    row5 = ttk.Frame(parent)
    row5.pack(fill=tk.X, **pad)
    ttk.Label(row5, text="Output root directory:").pack(side=tk.LEFT)
    ttk.Entry(row5, textvariable=state.out).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
    ttk.Button(row5, text="Choose...", command=lambda: controller.choose_dir(state.out)).pack(side=tk.LEFT)

    row6 = ttk.Frame(parent)
    row6.pack(fill=tk.X, **pad)
    ttk.Label(row6, text="Worker threads:").pack(side=tk.LEFT)
    ttk.Spinbox(row6, from_=1, to=32, width=6, textvariable=state.workers).pack(side=tk.LEFT)
    ttk.Checkbutton(row6, text="Dry run (no execution)", variable=state.dry).pack(side=tk.LEFT, padx=20)

    row_limit = ttk.Frame(parent)
    row_limit.pack(fill=tk.X, **pad)
    ttk.Label(row_limit, text="Residual axis limit (+/- m):").pack(side=tk.LEFT)
    ttk.Spinbox(
        row_limit,
        from_=0.5,
        to=500.0,
        increment=0.5,
        width=8,
        textvariable=state.residual_limit,
    ).pack(side=tk.LEFT, padx=6)
    ttk.Label(row_limit, text="Used for both single and batch runs").pack(side=tk.LEFT, padx=(4, 0))

    row7 = ttk.Frame(parent)
    row7.pack(fill=tk.X, **pad)
    btn_batch = ttk.Button(row7, text="Run Batch", command=controller.on_run_batch)
    btn_batch.pack(side=tk.RIGHT)
    return btn_batch


def build_bottom_bar(app: tk.Tk, state: "ApplicationState", controller: "AppController") -> tuple[ttk.Progressbar, ttk.Button]:
    bottom = ttk.Frame(app)
    bottom.pack(fill=tk.X, side=tk.BOTTOM, padx=8, pady=6)

    progressbar = ttk.Progressbar(bottom, orient=tk.HORIZONTAL, mode="determinate", length=280)
    progressbar.pack(side=tk.LEFT)

    ttk.Label(bottom, textvariable=state.status, width=18).pack(side=tk.LEFT, padx=(10, 0))

    ttk.Button(bottom, text="Open Output Directory", command=controller.open_output_dir).pack(side=tk.RIGHT, padx=(6, 10))

    ttk.Checkbutton(
        bottom,
        text="Export Daily Metrics CSV",
        variable=state.enable_metrics_csv,
    ).pack(side=tk.RIGHT, padx=(6, 0))

    btn_stop = ttk.Button(bottom, text="Stop Current Task", command=controller.on_stop, state=tk.DISABLED)
    btn_stop.pack(side=tk.RIGHT, padx=(6, 0))
    return progressbar, btn_stop


def build_log_panel(app: tk.Tk) -> tk.Text:
    text = tk.Text(app, height=18, wrap="word")
    text.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
    text.tag_configure("INFO", foreground="#1f77b4")
    text.tag_configure("WARN", foreground="#ff7f0e")
    text.tag_configure("ERR", foreground="#d62728")
    return text


__all__ = ["build_interface"]
