from __future__ import annotations

"""Controller containing the UI logic for the GNSS GUI."""

import os
import queue
import sys
import threading
import webbrowser
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from batch_runner import OperationCancelled, run_batch, run_single  # type: ignore

from .state import ApplicationState


class AppController:
    """Coordinates UI interactions, background work, and logging."""

    def __init__(self, app: tk.Tk, state: ApplicationState) -> None:
        self.app = app
        self.state = state
        self.msg_queue: "queue.Queue[str]" = queue.Queue()
        self._current_thread: Optional[threading.Thread] = None
        self._cancel_event: Optional[threading.Event] = None
        self._closing = False

        self.progressbar: Optional[ttk.Progressbar] = None
        self.log_widget: Optional[tk.Text] = None
        self.btn_stop: Optional[ttk.Button] = None
        self.btn_single: Optional[ttk.Button] = None
        self.btn_batch: Optional[ttk.Button] = None

    def register_widgets(
        self,
        *,
        progressbar: ttk.Progressbar,
        log_widget: tk.Text,
        stop_button: ttk.Button,
        single_button: ttk.Button,
        batch_button: ttk.Button,
    ) -> None:
        self.progressbar = progressbar
        self.log_widget = log_widget
        self.btn_stop = stop_button
        self.btn_single = single_button
        self.btn_batch = batch_button

    # ------------------------------------------------------------------ logging
    def log(self, msg: str, level: str = "INFO") -> None:
        if not self.log_widget:
            return
        tag = {"INFO": "INFO", "WARN": "WARN", "ERROR": "ERR"}.get(level.upper(), "INFO")
        self.log_widget.insert(tk.END, msg + "\n", tag)
        self.log_widget.see(tk.END)

    def log_info(self, msg: str) -> None:
        self.log(msg, "INFO")

    def log_warn(self, msg: str) -> None:
        self.log(msg, "WARN")

    def log_error(self, msg: str) -> None:
        self.log(msg, "ERROR")

    def drain_queue(self) -> None:
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                self.log_info(msg)
        except queue.Empty:
            pass
        finally:
            self.app.after(120, self.drain_queue)

    # -------------------------------------------------------------- UI helpers
    def choose_file(self, var: tk.StringVar, filetypes) -> None:
        path = filedialog.askopenfilename(title="Choose File", filetypes=filetypes)
        if path:
            var.set(path)

    def choose_many_pos(self) -> None:
        files = filedialog.askopenfilenames(
            title="Choose .pos Files", filetypes=[("POS", "*.pos"), ("All", "*.*")]
        )
        if files:
            self.state.comps.set(";".join(files))

    def choose_dir(self, var: tk.StringVar) -> None:
        directory = filedialog.askdirectory(title="Choose Directory")
        if directory:
            var.set(directory)

    def open_output_dir(self) -> None:
        directory = self.state.out.get().strip() or self.state.single_out.get().strip()
        if not directory:
            messagebox.showinfo("Notice", "Please choose an output directory first.")
            return
        Path(directory).mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform.startswith("win"):
                os.startfile(directory)
            elif sys.platform == "darwin":
                os.system(f"open '{directory}'")
            else:
                os.system(f"xdg-open '{directory}'")
        except Exception:
            webbrowser.open(f"file://{Path(directory).resolve()}")

    # ------------------------------------------------------------------- tasks
    def on_run_single(self) -> None:
        ref = Path(self.state.ref.get().strip())
        comps = [Path(p.strip()) for p in self.state.comps.get().split(";") if p.strip()]
        out_dir = Path(self.state.single_out.get().strip())

        if not ref.exists():
            messagebox.showerror("Error", "Reference file does not exist.")
            return
        if not comps:
            messagebox.showerror("Error", "Please select at least one comparison file.")
            return
        if not out_dir:
            messagebox.showerror("Error", "Please specify an output directory.")
            return

        labels = self._derive_labels(comps)
        try:
            residual_limit = self._get_residual_limit()
        except ValueError as exc:
            messagebox.showerror("Error", str(exc))
            return

        self.log_info(
            "Starting single comparison:\n  REF={}\n  COMPARISONS={}\n  OUT={}".format(ref, comps, out_dir)
        )
        self._run_in_thread(self._task_single, ref, comps, labels, out_dir, residual_limit)

    def _task_single(
        self,
        cancel_event: threading.Event,
        ref: Path,
        comps: List[Path],
        labels: List[str],
        out_dir: Path,
        residual_limit: float,
    ) -> None:
        status_text = "Completed"
        self._set_running(True, "Running single comparison...")
        try:
            stdout_text, stderr_text = run_single(
                ref,
                comps,
                labels,
                out_dir,
                capture_output=True,
                stop_event=cancel_event,
                cdf_options=self._build_cdf_options(),
                residual_limit=residual_limit,
            )
            if stdout_text:
                self.msg_queue.put(stdout_text)
            if stderr_text.strip():
                self.msg_queue.put("[STDERR]\n" + stderr_text)

            if cancel_event.is_set():
                status_text = "Cancelled"
                self.log_warn("Single comparison cancelled.")
            else:
                self.log_info("Single comparison completed.")
        except OperationCancelled:
            status_text = "Cancelled"
            self.log_warn("Single comparison cancelled.")
        except Exception as exc:
            status_text = "Error"
            self.log_error(f"Single comparison failed: {exc}")
        finally:
            self._set_running(False, status_text)

    def on_run_batch(self) -> None:
        try:
            gracefo = Path(self.state.gracefo.get().strip())
            out_root = Path(self.state.out.get().strip())
            start = datetime.strptime(self.state.start.get().strip(), "%Y-%m-%d").date()
            end = datetime.strptime(self.state.end.get().strip(), "%Y-%m-%d").date()
            workers = max(1, int(self.state.workers.get()))
            dry = bool(self.state.dry.get())

            compare_bases: Dict[str, Path] = {}
            primary_pairs = [
                (self.state.comp1_label.get().strip(), self.state.comp1_path.get().strip()),
                (self.state.comp2_label.get().strip(), self.state.comp2_path.get().strip()),
            ]
            for label, path_str in primary_pairs:
                if not label and not path_str:
                    continue
                if not label or not path_str:
                    messagebox.showerror("Error", "Please provide both label and directory for primary comparisons.")
                    return
                compare_bases[label] = Path(path_str)

            compare_bases.update(self._parse_extra_pairs(self.state.extra.get()))

            if not compare_bases:
                messagebox.showerror("Error", "Please provide at least one comparison directory.")
                return

            try:
                residual_limit = self._get_residual_limit()
            except ValueError as exc:
                messagebox.showerror("Error", str(exc))
                return

            self.log_info("Starting batch processing...")
            self.log_info(f"GRACEFO root: {gracefo}")
            self.log_info(f"Comparisons: {compare_bases}")
            self.log_info(f"Dates: {start} -> {end} | workers={workers} | dry_run={dry}")
            self._run_in_thread(
                self._task_batch,
                start,
                end,
                gracefo,
                compare_bases,
                out_root,
                workers,
                dry,
                residual_limit,
            )
        except ValueError as exc:
            messagebox.showerror("Error", f"Invalid date or numeric format: {exc}")
        except Exception as exc:
            messagebox.showerror("Error", f"Invalid input: {exc}")

    def _task_batch(
        self,
        cancel_event: threading.Event,
        start: date,
        end: date,
        gracefo: Path,
        compare_bases: Dict[str, Path],
        out_root: Path,
        workers: int,
        dry: bool,
        residual_limit: float,
    ) -> None:
        status_text = "Batch complete"
        self._set_running(True, "Batch processing...")
        if self.progressbar:
            self.progressbar["value"] = 0.0

        def on_progress(percent: float, message: str) -> None:
            if self.progressbar:
                self.progressbar["value"] = percent
            self.state.status.set(f"{percent:.1f}%  {message}")
            self.msg_queue.put(message)

        summary = None
        collect_metrics = self.state.enable_metrics_csv.get()
        metrics_path = (out_root / "batch_daily_metrics.csv") if collect_metrics else None
        if collect_metrics and metrics_path:
            pattern_example = metrics_path.with_name(f"{metrics_path.stem}_<label>.csv")
            self.log_info(f"Daily metrics CSV (aggregate): {metrics_path}")
            self.log_info(f"Per-method metrics CSVs follow: {pattern_example}")
        try:
            summary = run_batch(
                start,
                end,
                gracefo,
                compare_bases,
                out_root,
                max_workers=workers,
                dry_run=dry,
                on_progress=on_progress,
                csv_log_path=None,
                collect_daily_metrics=collect_metrics,
                daily_metrics_csv_path=metrics_path,
                stop_event=cancel_event,
                cdf_options=self._build_cdf_options(),
                residual_limit=residual_limit,
            )
            if cancel_event.is_set() or (summary and summary.get("cancelled")):
                status_text = "Cancelled"
                self.log_warn("Batch processing cancelled.")
            else:
                self.log_info(f"SUMMARY: {summary}")
        except OperationCancelled:
            status_text = "Cancelled"
            self.log_warn("Batch processing cancelled.")
        except Exception as exc:
            status_text = "Error"
            self.log_error(f"Batch processing failed: {exc}")
        finally:
            self._set_running(False, status_text)

    # ------------------------------------------------------------- threading ---
    def _run_in_thread(self, target, *args) -> None:
        if self._current_thread and self._current_thread.is_alive():
            messagebox.showwarning("Notice", "Another task is running. Stop it or wait for it to finish.")
            return

        cancel_event = threading.Event()
        self._cancel_event = cancel_event

        def runner() -> None:
            try:
                target(cancel_event, *args)
            finally:
                self._cancel_event = None
                self._current_thread = None

        t = threading.Thread(target=runner, daemon=False, name=f"gui-task-{target.__name__}")
        self._current_thread = t
        t.start()

    def _set_running(self, running: bool, status: str) -> None:
        self.state.status.set(status)
        if running:
            if self.progressbar:
                self.progressbar.start(12)
            if self.btn_stop:
                self.btn_stop["state"] = tk.NORMAL
            if self.btn_single:
                self.btn_single["state"] = tk.DISABLED
            if self.btn_batch:
                self.btn_batch["state"] = tk.DISABLED
        else:
            if self.progressbar:
                self.progressbar.stop()
                self.progressbar["value"] = 0.0
            if self.btn_stop:
                self.btn_stop["state"] = tk.DISABLED
            if self.btn_single:
                self.btn_single["state"] = tk.NORMAL
            if self.btn_batch:
                self.btn_batch["state"] = tk.NORMAL

    def on_stop(self) -> None:
        if self._cancel_event and not self._cancel_event.is_set():
            self._cancel_event.set()
            if self.btn_stop:
                self.btn_stop["state"] = tk.DISABLED
            self.log_warn("Stop request received; attempting to cancel current task...")
            self.state.status.set("Stopping current task...")

    def on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.on_stop()
        if self._current_thread and self._current_thread.is_alive():
            self.log_warn("Waiting for background task to finish before closing...")
            self.app.after(200, self._check_close_ready)
        else:
            self.app.destroy()

    def _check_close_ready(self) -> None:
        if self._current_thread and self._current_thread.is_alive():
            self.app.after(200, self._check_close_ready)
        else:
            self.app.destroy()

    # ----------------------------------------------------------------- helpers
    def _build_cdf_options(self) -> Dict[str, Sequence[float]]:
        tail_probs = (0.1, 0.01, 0.001, 0.0001, 0.00001, 0.000001)
        return {"enabled": True, "tail_probs": tail_probs}

    def _get_residual_limit(self) -> float:
        text = (self.state.residual_limit.get() or "").strip()
        try:
            value = float(text)
        except (TypeError, ValueError):
            raise ValueError("Residual axis limit must be a number.")
        if value <= 0:
            raise ValueError("Residual axis limit must be positive.")
        return value

    def _parse_extra_pairs(self, raw: str) -> Dict[str, Path]:
        result: Dict[str, Path] = {}
        raw = (raw or "").strip()
        if not raw:
            return result
        for segment in (part.strip() for part in raw.split(";")):
            if not segment or "=" not in segment:
                continue
            label, path_str = segment.split("=", 1)
            label = label.strip()
            path_str = path_str.strip()
            if label and path_str:
                result[label] = Path(path_str)
        return result

    def _derive_labels(self, comps: List[Path]) -> List[str]:
        labels: List[str] = []
        used = set()
        for idx, path in enumerate(comps, start=1):
            candidate = path.parent.name.strip() or path.stem
            candidate = "".join(ch if ch.isalnum() else "_" for ch in candidate)
            if not candidate:
                candidate = f"COMP{idx}"
            candidate_upper = candidate.upper()
            while candidate_upper in used:
                candidate_upper = f"{candidate_upper}_{idx}"
            used.add(candidate_upper)
            labels.append(f"{path.stem.replace('.rnx', '')}_{candidate_upper}")
        return labels


__all__ = ["AppController"]
