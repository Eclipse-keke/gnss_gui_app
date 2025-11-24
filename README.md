# GNSS Residual Analysis Toolkit

Modernised Tkinter GUI and batch utilities for analysing **GRACE / GNSS position solutions** against reference **GNV1B** products.  
The repo bundles a lightweight Python package (`gnss_analysis`) that hosts the comparison logic, a desktop GUI (`gui_app.py`), and CLI/batch utilities (`batch_runner.py`).  Existing workflows that import the historical `main_grace_analyzer.py` can continue to do so—it now re-exports the refactored package.

---

## Features

- **Single-run comparison** – pick one reference `GNV1B_YYYY-MM-DD_C_??.txt` and multiple `.pos` solutions, generate plots, CDF figures, and textual reports.
- **Batch automation** – iterate over a date range, auto-discover daily files, and run comparisons in sequence (with optional parallel workers).
- **CDF statistics** – residual CDF curves and quantile tables are generated for every run (GUI and CLI).
- **Structured outputs** – residual plots, diff plots, JSON summary, raw residual dumps, jump detection lists, and daily metrics CSV.
- **Compatibility layer** – the legacy `main_grace_analyzer.py` name is preserved for older scripts; consumers can also import `gnss_analysis` directly.

---

## Quick Start

1. **Install Python** – Python 3.9 or newer is recommended. Make sure `python` is on your PATH.
2. **Clone / unzip** this project somewhere convenient (e.g. `F:\gnss_analysis_gui\gnss_gui_app`).
3. **Install dependencies** (match those used by your earlier script; the GUI needs `numpy`, `matplotlib`, etc.). Example:
   ```bash
   pip install numpy matplotlib pillow scipy
   ```
4. (**Optional**) If you still rely on the historical script name, leave the provided `main_grace_analyzer.py` in place. It already forwards to the refactored package.
5. Launch the GUI:
   ```bash
   python gui_app.py
   ```
   or double-click `run_gui.bat` on Windows.

---

## Running the GUI

1. Open the **Batch Run** tab.  
2. Fill in the required fields:
   - **GRACEFO root directory** – path containing daily GNV1B text folders (e.g. `F:\grace_2020_batch\gracefo`).
   - **Comparison directories** – labelled POS result roots (LS / IDR provided by default); add more via the optional `label=path;label=path` entry.
   - **Date range** – inclusive start/end in `YYYY-MM-DD`.
   - **Output root** – location where per-day subfolders will be created (`YYYYMMDD/`).
   - **Worker threads** – number of concurrent days to process (batch runner still executes comparisons sequentially; the GUI uses this for future parallelism options).
3. Press **Run Batch**. Progress and log messages stream into the bottom pane. Output directories open via the "Open Output Directory" button.
4. For a single day, use the **Single Run** tab, select the files manually, and click **Run Single Comparison**.

> The CDF checkbox has been removed—CDF plots/statistics are now always generated.

---

## Command-line Batch Runs

Prefer scripts or scheduled jobs? Use `batch_runner.py` directly:

```bash
python -m batch_runner ^
  --gracefo F:\grace_2020_batch\gracefo ^
  --compare LS=F:\grace_2020_batch\runDataSPP_2020_LS\result ^
              IDR=F:\grace_2020_batch\runDataSPP_2020_IDR\result ^
  --start 2020-01-01 --end 2020-12-31 ^
  --out F:\grace_outputs --workers 4
```

Arguments:

- `--gracefo` – reference GNV1B root.
- `--compare` – one or more `label=path` pairs (repeat the flag or separate with spaces).
- `--start`, `--end` – ISO date strings.
- `--out` – output directory.
- `--workers` – optional concurrency hint (currently processed sequentially but logged).
- `--dry-run` – scan and log availability without processing.

Run `python -m batch_runner --help` for the full list.

---

## Output Layout

For each processed day (`YYYYMMDD/`):

```
YYYYMMDD/
├─ diff/            # comparison plots (reference vs each solution)
├─ plot/            # per-solution residual plots
├─ report/
│  ├─ report.txt    # textual summary (stats, jumps, anomalies)
│  ├─ summary_metrics.json
│  ├─ *_jumps.txt   # jump detection per label (if any)
│  ├─ *_residuals.txt
│  └─ parse_anomalies.txt (if lines were skipped)
├─ stdout.log
└─ stderr.log       # should be empty for successful runs
```

At the batch root, optional CSVs (`batch_daily_metrics*.csv`) aggregate daily metrics when enabled.

---

## Package Structure

```
gnss_gui_app/
├─ gnss_analysis/      # reusable comparison package
│   ├─ tool.py         # GnssComparisonTool (core logic)
│   ├─ stats.py        # RMSE, jump detection, CDF helpers
│   ├─ plotting.py     # Matplotlib plotting routines
│   ├─ reports.py      # Text/CSV writers
│   ├─ utils.py        # Time/label helpers
│   └─ ...
├─ gui_app.py          # Tkinter UI entry point
├─ batch_runner.py     # CLI + GUI helper functions
├─ main_grace_analyzer.py  # compatibility shim (exports the new API)
└─ run_gui.bat
```

You can import the package directly:

```python
from gnss_analysis.tool import GnssComparisonTool
```

---

## Requirements

- Python ≥ 3.9
- `numpy`, `matplotlib`, `scipy`, `pillow` (match whatever your data pipeline needs)
- Tkinter (bundled with CPython on Windows/macOS; install `python3-tk` on some Linux distros)

---

## Troubleshooting

| Symptom | Possible cause & fix |
| --- | --- |
| “Unrecognized file format” | Input file not a GNV1B text file. Ensure the GRACEFO path points to folders containing `*_GNV1B_*.txt`. |
| Batch log shows “reference not found” | The daily GNV1B file is missing. Check the filename pattern; underscores and hyphens are supported. |
| No residual plots | Reference parsed to zero records. Open the daily folder – the file might be ACT/ACC instead of GNV1B. |
| GUI won’t open | Confirm `python gui_app.py` works in a terminal; missing dependencies will raise ImportErrors. |
| CSV not produced | Enable “Export Daily Metrics CSV” in the GUI (or pass `--daily-metrics-csv` via CLI). |

If you encounter persistent issues, inspect `stderr.log` inside a failed day’s folder—it contains the traceback that triggered the error.

---

## Contributing

Pull requests and issue reports are welcome. The codebase now follows a modular layout; contributions should target the relevant sub-module (`stats`, `plotting`, `reports`, etc.) and include brief inline comments where logic is not obvious.

---

Happy analysing! 🛰️📈
