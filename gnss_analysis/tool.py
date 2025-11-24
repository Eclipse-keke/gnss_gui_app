from __future__ import annotations

import datetime
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from .constants import DEFAULT_RESIDUAL_LIMIT, GRACE_EPOCH, SUMMARY_TAIL_PROBS
from .logging import Log
from .models import PositionData, ResidualData, ResidualMatchStats, StatsResult
from .plotting import generate_cdf_outputs as _generate_cdf_outputs, plot_residuals as _plot_residuals
from .reports import write_residuals_to_file as _write_residuals_to_file, write_summary_report as _write_summary_report
from .stats import (
    calculate_stats as _calculate_stats,
    compare_satellite_counts as _compare_satellite_counts,
    detect_jump_points,
    summary_metrics_from_residuals as _summary_metrics_from_residuals,
)
from .utils import ensure_unique_labels, mjd_to_datetime, xyz_to_rtn

class GnssComparisonTool:
    def __init__(self):
        self.tempFiles = []
        self.latest_summary: Optional[Dict[str, Any]] = None
        self.parse_anomalies: Dict[str, List[str]] = {}  # Tracks skipped lines per solution type.

    def _record_parse_anomaly(self, sol_type: str, message: str) -> None:
        notes = self.parse_anomalies.setdefault(sol_type, [])
        notes.append(message)


    def parseGnv1b(self, filepath: Path) -> List[Dict]:
        """TODO: add description."""
        data = []
        try:
            self.latest_summary = None
            with open(filepath, 'r') as f:
                # Skip header
                while True:
                    line = f.readline()
                    if not line:
                        break
                    if line.startswith('# End of YAML header'):
                        break

                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 16:
                        graceTime = float(parts[0])  # Original GRACE seconds
                        if graceTime % 10 == 0:
                            dt = GRACE_EPOCH + datetime.timedelta(seconds=graceTime)
                            data.append({
                                'grace_time': graceTime,
                                'datetime': dt,
                                'x': float(parts[3]),
                                'y': float(parts[4]),
                                'z': float(parts[5]),
                                'vx': float(parts[9]),  # TODO: comment translated to English.
                                'vy': float(parts[10]),
                                'vz': float(parts[11]),
                                'sdx': float(parts[6]),
                                'sdy': float(parts[7]),
                                'sdz': float(parts[8])
                            })
            Log.info(f"Successfully parsed {len(data)} entries from {filepath.name}")
            return data
        except Exception as e:
            Log.error(f"Failed to parse GNV1B file {filepath}: {str(e)}")
            raise

    def parseGroopsResult(self, filepath: Path) -> List[Dict]:
        """TODO: add description."""
        def try_parse_dt(p):
            try:
                if len(p) < 6:
                    return None
                year, month, day = int(p[0]), int(p[1]), int(p[2])
                hour, minute = int(p[3]), int(p[4])
                secf = float(p[5])
                sec_int = int(secf)
                micro = int(round((secf - sec_int) * 1e6))
                return datetime.datetime(year, month, day, hour, minute, sec_int, micro)
            except Exception:
                return None

        def scan_xyz_v(parts, start_idx=6):
            """TODO: add description."""
            x = y = z = vx = vy = vz = None
            ok_xyz = ok_v = False

            # TODO: comment translated to English.
            for i in range(start_idx, max(start_idx, len(parts) - 2)):
                try:
                    a = float(parts[i])
                    b = float(parts[i + 1])
                    c = float(parts[i + 2])
                except Exception:
                    continue
                big = sum(1 for q in (a, b, c) if abs(q) > 1e5)  # TODO: comment translated to English.
                if big >= 2:
                    x, y, z = a, b, c
                    ok_xyz = True
                    # TODO: comment translated to English.
                    for j in range(i + 3, max(i + 3, len(parts) - 2)):
                        try:
                            aa = float(parts[j])
                            bb = float(parts[j + 1])
                            cc = float(parts[j + 2])
                        except Exception:
                            continue
                        if all(abs(q) <= 12000 for q in (aa, bb, cc)):
                            vx, vy, vz = aa, bb, cc
                            ok_v = True
                            break
                    break

            # TODO: comment translated to English.
            if not ok_v:
                vx = vx or 0.0
                vy = vy or 0.0
                vz = vz or 0.0
            return x, y, z, vx, vy, vz, ok_xyz, ok_v

        data = []
        try:
            with open(filepath, 'r') as f:
                for ln, line in enumerate(f, 1):
                    ls = line.strip()
                    if not ls or ls.startswith('#') or ls.startswith('%'):
                        continue
                    parts = ls.split()
                    dt = try_parse_dt(parts)
                    if dt is None:
                        continue

                    x, y, z, vx, vy, vz, ok_xyz, _ = scan_xyz_v(parts, start_idx=6)
                    if not ok_xyz:
                        # TODO: comment translated to English.
                        for cand in ((6, 7, 8), (8, 9, 10)):
                            try:
                                x = float(parts[cand[0]])
                                y = float(parts[cand[1]])
                                z = float(parts[cand[2]])
                                ok_xyz = True
                                break
                            except Exception:
                                ok_xyz = False
                        # TODO: comment translated to English.
                        vx = vy = vz = 0.0

                    if not ok_xyz:
                        Log.warning(f"Unable to parse GROOPS XYZ on line {ln}: {ls[:120]}...")
                        continue

                    data.append({
                        'datetime': dt,
                        'x': float(x),
                        'y': float(y),
                        'z': float(z),
                        'vx': float(vx),
                        'vy': float(vy),
                        'vz': float(vz),
                        'sdx': 0.0,
                        'sdy': 0.0,
                        'sdz': 0.0
                    })

            Log.info(f"Parsed GROOPS format successfully: {len(data)} records from {filepath.name}")
            return data
        except Exception as e:
            Log.error(f"Failed to parse GROOPS file {filepath}: {e}")
            raise

    def parseWhuPosVel(self, filepath: Path) -> List[Dict]:
        """TODO: add description."""
        data = []
        velocity_scale = 1.0  # TODO: comment translated to English.
        try:
            with open(filepath, 'r') as f:
                lines = f.readlines()

            i = 0
            n = len(lines)
            while i < n:
                line = lines[i].strip()
                # TODO: comment translated to English.
                if line.startswith('*'):
                    parts = line.lstrip('*').strip().split()
                    # TODO: comment translated to English.
                    if len(parts) >= 6:
                        try:
                            year = int(parts[0])
                            month = int(parts[1])
                            day = int(parts[2])
                            hour = int(parts[3])
                            minute = int(parts[4])
                            sec_float = float(parts[5])
                            sec_int = int(sec_float)
                            micro = int(round((sec_float - sec_int) * 1e6))
                            dt = datetime.datetime(year, month, day, hour, minute, sec_int, micro)
                        except Exception as e:
                            Log.warning(f"Failed to parse epoch timestamp on line {i+1}: {line} - {e}")
                            i += 1
                            continue

                        # TODO: comment translated to English.
                        pl = None
                        vl = None
                        j = i + 1
                        search_limit = 10  # TODO: comment translated to English.
                        while j < n and j <= i + search_limit:
                            l = lines[j].strip()
                            if not l:
                                j += 1
                                continue
                            # TODO: comment translated to English.
                            if l.upper().startswith('PL'):
                                toks = l.split()
                                if len(toks) >= 4:
                                    try:
                                        x_km = float(toks[1])
                                        y_km = float(toks[2])
                                        z_km = float(toks[3])
                                        pl = (x_km * 1000.0, y_km * 1000.0, z_km * 1000.0)
                                    except Exception as e:
                                        Log.warning(f"Failed to parse PL block on line {j+1}: {l} - {e}")
                                        pl = None
                            # TODO: comment translated to English.
                            elif l.upper().startswith('VL'):
                                toks = l.split()
                                if len(toks) >= 4:
                                    try:
                                        vx = float(toks[1]) * velocity_scale
                                        vy = float(toks[2]) * velocity_scale
                                        vz = float(toks[3]) * velocity_scale
                                        vl = (vx, vy, vz)
                                    except Exception as e:
                                        Log.warning(f"Failed to parse VL block on line {j+1}: {l} - {e}")
                                        vl = None
                            # TODO: comment translated to English.
                            elif l.startswith('*'):
                                break
                            j += 1

                        # TODO: comment translated to English.
                        if pl is not None:
                            if vl is None:
                                vx = vy = vz = 0.0
                            else:
                                vx, vy, vz = vl

                            data.append({
                                'datetime': dt,
                                'x': pl[0],
                                'y': pl[1],
                                'z': pl[2],
                                'vx': vx,
                                'vy': vy,
                                'vz': vz,
                                'sdx': 0.0,
                                'sdy': 0.0,
                                'sdz': 0.0
                            })
                        # TODO: comment translated to English.
                        i = j
                        continue
                i += 1

            Log.info(f"Parsed WHU format successfully: {len(data)} records from {filepath.name}")
            return data
        except Exception as e:
            Log.error(f"Failed to parse WHU file {filepath}: {e}")
            raise

    def parseMjdXyzV(self, filepath: Path) -> List[Dict]:
        """TODO: add description."""
        data = []
        total = 0
        kept = 0
        with open(filepath, 'r') as f:
            for ln, line in enumerate(f, 1):
                ls = line.strip()
                if not ls:
                    continue
                parts = ls.split()
                # TODO: comment translated to English.
                if len(parts) < 7:
                    continue
                total += 1
                try:
                    mjd = float(parts[0])
                    # TODO: comment translated to English.
                    if not (40000.0 <= mjd <= 100000.0):
                        continue

                    x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
                    vx, vy, vz = float(parts[4]), float(parts[5]), float(parts[6])

                    # TODO: comment translated to English.
                    big_pos = sum(1 for q in (x, y, z) if abs(q) > 1e5)
                    if big_pos < 2:
                        continue
                    if not all(abs(q) <= 12000.0 for q in (vx, vy, vz)):
                        continue

                    dt = mjd_to_datetime(mjd)

                    data.append({
                        'datetime': dt,
                        'x': x, 'y': y, 'z': z,
                        'vx': vx, 'vy': vy, 'vz': vz,
                        'sdx': 0.0, 'sdy': 0.0, 'sdz': 0.0
                    })
                    kept += 1
                except Exception:
                    # TODO: comment translated to English.
                    continue

        Log.info(f"Parsed MJD+XYZ+VXYZ successfully: {kept}/{total} valid records from {filepath.name}")
        return data

    def convertGnvToPos(self, gnv1bData: List[Dict], outputFile: Path) -> None:
        """TODO: add description."""
        try:
            with open(outputFile, 'w') as f:
                # TODO: comment translated to English.
                f.write("% Software Used: FUSION@GAMP V3.0.0 (Modified with Velocity)\n")
                f.write("% Position Mode: PPP\n")
                f.write("% Velocity Mode: Included\n")
                f.write("% Solver   Mode: LSQ\n")
                f.write("% Filter   Type: Forward\n")
                f.write("% Robust   Mode: RAIM_FDE\n")
                f.write("% Trop     Used: Off\n")
                f.write("% Iono     Used: IF\n")
                f.write("% CodeBias Used: TGD\n")
                f.write("% Weight   Mode: Elevation-based\n")
                f.write("% Elev     Mask: 7 (deg)\n")
                f.write("% GNSS Sys Used: GPS \n")
                f.write("% GNSS Obs Used: G(L1+L2) \n")
                f.write(
                    "%  GPST                      x-ecef(m)      y-ecef(m)      z-ecef(m)   vx(m/s)    vy(m/s)    vz(m/s)   Q  ns   sdx(m)   sdy(m)   sdz(m)  sdxy(m)  sdyz(m)  sdzx(m) age(s)  ratio\n")

                # Write data
                for entry in gnv1bData:
                    dt = entry['datetime']
                    gpsTimeStr = dt.strftime("%Y/%m/%d %H:%M:%S.%f")[:-3]

                    # TODO: comment translated to English.
                    line = (f"{gpsTimeStr}   {entry['x']:12.4f}   {entry['y']:12.4f}   {entry['z']:12.4f}   "
                            f"{entry['vx']:9.4f}   {entry['vy']:9.4f}   {entry['vz']:9.4f}   "
                            f"5   9   {entry['sdx']:6.4f}   {entry['sdy']:6.4f}   {entry['sdz']:6.4f}   "
                            f"0.0000   0.0000   0.0000   0.00    0.0\n")
                    f.write(line)
            Log.info(f"Successfully wrote POS file with velocity data: {outputFile}")
        except Exception as e:
            Log.error(f"Failed to write POS file {outputFile}: {str(e)}")
            raise


    def detectFileFormat(self, filepath: Path) -> str:
        """TODO: add description."""
        name_upper = filepath.name.upper()
        if 'GNV1B' in name_upper:
            return 'gnv1b'

        with open(filepath, 'r') as f:
            for line in f:
                if not line.strip() or line.startswith(('%', '#')):
                    continue

                parts = line.strip().split()
                if len(parts) < 8:
                    # TODO: comment translated to English.
                    pass

                # TODO: comment translated to English.
                # TODO: comment translated to English.
                try:
                    with open(filepath, 'r') as fh:
                        head_lines = [fh.readline() for _ in range(50)]
                    head_text = " ".join([h.strip() for h in head_lines if h])
                    if 'groops' in head_text.lower():
                        return 'groops'
                except Exception:
                    pass

                # TODO: comment translated to English.
                try:
                    # TODO: comment translated to English.
                    year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
                    hour, minute, second = int(parts[3]), int(parts[4]), float(parts[5])
                    datetime.datetime(year, month, day, hour, minute, int(second))
                    # TODO: comment translated to English.
                    nums = []
                    for tok in parts[6:]:
                        try:
                            nums.append(float(tok))
                        except Exception:
                            nums.append(None)

                    # TODO: comment translated to English.
                    pos_idx = -1
                    for i in range(len(nums) - 2):
                        a, b, c = nums[i], nums[i + 1], nums[i + 2]
                        if None in (a, b, c):
                            continue
                        big = sum(1 for q in (a, b, c) if abs(q) > 1e5)
                        if big >= 2:
                            pos_idx = i
                            break

                    if pos_idx >= 0:
                        # TODO: comment translated to English.
                        vel_found = False
                        for j in range(pos_idx + 3, len(nums) - 2):
                            a, b, c = nums[j], nums[j + 1], nums[j + 2]
                            if None in (a, b, c):
                                continue
                            if all(abs(q) <= 12000 for q in (a, b, c)):
                                vel_found = True
                                break
                        if vel_found:
                            return 'groops'
                except Exception:
                    pass

                # TODO: comment translated to English.
                try:
                    mjd_val = float(parts[0])
                    if 40000.0 <= mjd_val <= 100000.0:
                        nums = []
                        for tok in parts[1:]:
                            try:
                                nums.append(float(tok))
                            except Exception:
                                nums.append(None)
                        if len(nums) >= 6:
                            x, y, z = nums[0], nums[1], nums[2]
                            vx, vy, vz = nums[3], nums[4], nums[5]
                            if None not in (x, y, z, vx, vy, vz):
                                big_pos = sum(1 for q in (x, y, z) if abs(q) > 1e5)
                                if big_pos >= 2 and all(abs(q) <= 12000.0 for q in (vx, vy, vz)):
                                    return 'mjd_xyzv'
                except Exception:
                    pass

                # TODO: comment translated to English.
                if len(parts) >= 6:
                    try:
                        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
                        hour, minute, second = int(parts[3]), int(parts[4]), float(parts[5])
                        datetime.datetime(year, month, day, hour, minute, int(second))
                        return 'new'
                    except:
                        pass

                # TODO: comment translated to English.
                if '/' in parts[0]:
                    return 'old'

        raise ValueError(f"Unrecognized file format: {filepath}")

    def convertGamp2ToPos(self, inputPath: Path, outputPosPath: Path) -> Path:
        """TODO: add description."""
        try:
            tempData = []
            with open(inputPath, 'r') as fin:
                for line in fin:
                    if not line.strip() or line.startswith(('%', '#')):
                        continue
                    parts = line.strip().split()
                    if len(parts) < 6:
                        continue
                    try:
                        # TODO: comment translated to English.
                        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
                        hour, minute, second_f = int(parts[3]), int(parts[4]), float(parts[5])
                        sec_int = int(second_f)
                        micro = int(round((second_f - sec_int) * 1e6))
                        dt = datetime.datetime(year, month, day, hour, minute, sec_int, micro)
                    except Exception:
                        # TODO: comment translated to English.
                        continue

                    # TODO: comment translated to English.
                    x = y = z = None
                    if len(parts) > 10:
                        try:
                            x = float(parts[8])
                            y = float(parts[9])
                            z = float(parts[10])
                        except Exception:
                            x = y = z = None
                    if x is None and len(parts) > 8:
                        try:
                            x = float(parts[6])
                            y = float(parts[7])
                            z = float(parts[8])
                        except Exception:
                            x = y = z = None

                    if x is None:
                        # TODO: comment translated to English.
                        continue

                    # TODO: comment translated to English.
                    tempData.append({
                        'datetime': dt,
                        'grace_time': None,
                        'x': x,
                        'y': y,
                        'z': z,
                        'vx': 0.0,
                        'vy': 0.0,
                        'vz': 0.0,
                        'sdx': 0.0,
                        'sdy': 0.0,
                        'sdz': 0.0
                    })

            # TODO: comment translated to English.
            self.convertGnvToPos(tempData, outputPosPath)
            Log.info(f"Converted GAMP2 output to POS: {outputPosPath}")
            return outputPosPath
        except Exception as e:
            Log.error(f"convertGamp2ToPos failed: {e}")
            raise

    def convertGroopsToPos(self, inputPath: Path, outputPosPath: Path) -> Path:
        """TODO: add description."""
        try:
            groopsData = self.parseGroopsResult(inputPath)
            if not groopsData:
                raise ValueError("GROOPS source file contained no records")
            self.convertGnvToPos(groopsData, outputPosPath)
            Log.info(f"Converted GROOPS output to POS: {outputPosPath}")
            return outputPosPath
        except Exception as e:
            Log.error(f"convertGroopsToPos failed: {e}")
            raise

    def parsePositionFile(self, filepath: Path, solType: str) -> List[PositionData]:
        data = []
        timeReversed = False
        prevTime = None

        # TODO: comment translated to English.
        has_velocity = False
        with open(filepath, 'r') as f:
            for line in f:
                if "vx(m/s)" in line or "Velocity Mode: Included" in line:
                    has_velocity = True
                    break

        try:
            with open(filepath, 'r') as f:
                for lineNum, line in enumerate(f, 1):
                    stripped_line = line.strip()
                    # TODO: comment translated to English.
                    if line.startswith(('%', '#')) or not stripped_line:
                        continue

                    parts = stripped_line.split()
                    part5_value: Optional[float] = None
                    if len(parts) > 5:
                        try:
                            part5_value = float(parts[5])
                        except ValueError:
                            part5_value = None

                    if part5_value is not None and abs(part5_value) < 1e-12:
                        preview = stripped_line if len(stripped_line) <= 200 else stripped_line[:200] + "..."
                        self._record_parse_anomaly(
                            solType,
                            f"{filepath.name}:{lineNum} skipped (parts[5] == 0). Raw: {preview}"
                        )
                        continue

                    # TODO: comment translated to English.
                    if has_velocity and len(parts) >= 13:  # TODO: comment translated to English.
                        try:
                            # TODO: comment translated to English.
                            dt = datetime.datetime.strptime(
                                f"{parts[0]} {parts[1]}", "%Y/%m/%d %H:%M:%S.%f")

                            # TODO: comment translated to English.
                            if len(data) < 2 and prevTime is not None:
                                if dt < prevTime:
                                    timeReversed = True
                                    Log.info("Detected descending timestamps; reversing data order.")

                            vx_value = part5_value if part5_value is not None else float(parts[5])

                            prevTime = dt

                            data.append( # TODO: comment translated to English.
                                PositionData(
                                    datetime=dt,
                                    x=float(parts[2]),
                                    y=float(parts[3]),
                                    z=float(parts[4]),
                                    vx=vx_value,  # TODO: comment translated to English.
                                    vy=float(parts[6]),  # TODO: comment translated to English.
                                    vz=float(parts[7]),  # TODO: comment translated to English.
                                    sdx=float(parts[10]),
                                    sdy=float(parts[11]),
                                    sdz=float(parts[12]),
                                    ns=int(parts[9]),
                                    lineNumber=lineNum,
                                    type=solType
                                )
                            )
                        except (ValueError, IndexError) as e:
                            Log.warning(f"Failed to parse line {lineNum}: {line.strip()} - {str(e)}")
                            continue
                    elif len(parts) >= 8:  # TODO: comment translated to English.
                        try:
                            # TODO: comment translated to English.
                            dt = datetime.datetime.strptime(
                                f"{parts[0]} {parts[1]}", "%Y/%m/%d %H:%M:%S.%f")

                            # TODO: comment translated to English.
                            if len(data) < 2 and prevTime is not None:
                                if dt < prevTime:
                                    timeReversed = True
                                    Log.info("Detected descending timestamps; reversing data order.")

                            prevTime = dt

                            data.append(  # TODO: comment translated to English.
                                PositionData(
                                    datetime=dt,
                                    x=float(parts[2]),
                                    y=float(parts[3]),
                                    z=float(parts[4]),
                                    sdx=float(parts[7]),
                                    sdy=float(parts[8]),
                                    sdz=float(parts[9]),
                                    ns=int(parts[6]),
                                    lineNumber=lineNum,
                                    type=solType,
                                    vx=0.0,  # TODO: comment translated to English.
                                    vy=0.0,
                                    vz=0.0
                                )
                            )
                        except (ValueError, IndexError) as e:
                            Log.warning(f"Failed to parse line {lineNum}: {line.strip()} - {str(e)}")
                            continue

            # TODO: comment translated to English.
            if timeReversed:
                data = sorted(data, key=lambda x: x.datetime)
                for i, item in enumerate(data, 1):
                    item.lineNumber = i  # TODO: comment translated to English.

            Log.info(f"Parsed {len(data)} records for {solType}")
            if data:
                Log.info(f"Time span: {data[0].datetime} to {data[-1].datetime}")
            return data
        except Exception as e:
            Log.error(f"Failed to preprocess file {filepath}: {str(e)}")
            raise

    def preprocessFile(self, filepath: Path, solType: str) -> Tuple[List[PositionData], Optional[Path]]:
        """TODO: add description."""
        tempFile = None
        try:
            # TODO: comment translated to English.
            is_whu = False
            try:
                with open(filepath, 'r') as f:
                    for _ in range(1000):
                        line = f.readline()
                        if not line:
                            break
                        if line.strip().startswith('*'):
                            # TODO: comment translated to English.
                            lookahead = [f.readline() for __ in range(10)]
                            if any((ln or '').strip().upper().startswith('PL') for ln in lookahead):
                                is_whu = True
                                break
                            # TODO: comment translated to English.
            except Exception:
                is_whu = False

            if is_whu:
                Log.info(f"Detected WHU pos/vel file: {filepath.name}; converting to temporary POS")
                tempDir = Path(tempfile.mkdtemp())
                tempFile = tempDir / f"{filepath.stem}.pos"
                whuData = self.parseWhuPosVel(filepath)
                # TODO: comment translated to English.
                self.convertGnvToPos(whuData, tempFile)
                self.tempFiles.append(tempFile)
                data = self.parsePositionFile(tempFile, solType)
                return data, tempFile

            # TODO: comment translated to English.
            if filepath.suffix.lower() == '.txt' and 'gnv1b' in filepath.name.lower():
                Log.info(f"Detected GNV1B file: {filepath.name}; converting to temporary POS")
                tempDir = Path(tempfile.mkdtemp())
                tempFile = tempDir / f"{filepath.stem}.pos"
                gnv1bData = self.parseGnv1b(filepath)
                self.convertGnvToPos(gnv1bData, tempFile)
                self.tempFiles.append(tempFile)
                data = self.parsePositionFile(tempFile, solType)
                return data, tempFile

            # TODO: comment translated to English.
            fileFormat = self.detectFileFormat(filepath)
            if fileFormat == 'groops':
                Log.info(f"Detected GROOPS format: {filepath.name}; converting to temporary POS")
                tempDir = Path(tempfile.mkdtemp())
                tempFile = tempDir / f"{filepath.stem}.pos"
                self.convertGroopsToPos_robust(filepath, tempFile)
                self.tempFiles.append(tempFile)
                data = self.parsePositionFile(tempFile, solType)
            elif fileFormat == 'new':
                Log.info(f"Detected GAMP2 (new) format: {filepath.name}; converting to temporary POS")
                tempDir = Path(tempfile.mkdtemp())
                tempFile = tempDir / f"{filepath.stem}.pos"
                # TODO: comment translated to English.
                self.convertGamp2ToPos(filepath, tempFile)
                self.tempFiles.append(tempFile)
                data = self.parsePositionFile(tempFile, solType)
            elif fileFormat == 'mjd_xyzv':
                Log.info(f"Detected MJD+XYZ+VXYZ format: {filepath.name}; converting to temporary POS")
                tempDir = Path(tempfile.mkdtemp())
                tempFile = tempDir / f"{filepath.stem}.pos"
                mjdData = self.parseMjdXyzV(filepath)
                if not mjdData:
                    raise ValueError("MJD+XYZ+VXYZ source file contained no records")
                self.convertGnvToPos(mjdData, tempFile)
                self.tempFiles.append(tempFile)
                data = self.parsePositionFile(tempFile, solType)
            else:
                # TODO: comment translated to English.
                data = self.parsePositionFile(filepath, solType)

            return data, tempFile
        except Exception as e:
            # TODO: comment translated to English.
            if tempFile and tempFile.exists():
                try:
                    tempFile.unlink()
                except Exception:
                    pass
            Log.error(f"File preprocessing failed: {str(e)}")
            raise

    def calculateReferenceResiduals(self, data: List[PositionData], refData: List[PositionData], solType: str) -> Tuple[List[ResidualData], ResidualMatchStats]:
        """Match reference and solution epochs (within a time tolerance) and compute RTN residuals.

        For each matched epoch:
        1) Compute XYZ errors (solution - reference).
        2) Rotate XYZ errors into the reference satellite's RTN frame using its position/velocity.
        3) Collect residuals along with metadata for later analysis.

        Returns:
        residuals: List of ResidualData in the RTN frame for matched epochs.
        stats    : ResidualMatchStats summarizing how many epochs were matched/unmatched.
        """
        residuals: List[ResidualData] = []
        i = j = 0
        nRef = len(refData)
        nData = len(data)
        timeTolerance = 1.0  # seconds: max allowed absolute time difference to treat two epochs as the same
        missing_from_compare = 0
        missing_from_reference = 0

        Log.info(f"Computing residuals ({solType}):")
        Log.info(f"Reference epochs: {nRef}")
        Log.info(f"Compare epochs  : {nData}")

        while i < nRef and j < nData:
            ref = refData[i]
            sol = data[j]
            timeDiff = (ref.datetime - sol.datetime).total_seconds()

            if abs(timeDiff) <= timeTolerance:
                if sol.ns > 3 and sol.datetime.hour > 0.1:
                    # XYZ error (solution minus reference)
                    error_xyz = (sol.x - ref.x, sol.y - ref.y, sol.z - ref.z)
                    # Rotate to RTN using the reference state
                    pos_ref = (ref.x, ref.y, ref.z)
                    vel_ref = (ref.vx, ref.vy, ref.vz)
                    dr, dt, dn = xyz_to_rtn(pos_ref, vel_ref, error_xyz)

                    residuals.append(ResidualData(
                        datetime=ref.datetime,
                        r=dr,
                        t=dt,
                        n=dn,
                        sdx=sol.sdx,
                        sdy=sol.sdy,
                        sdz=sol.sdz,
                        ns=sol.ns,
                        type=solType,
                        lineRef=ref.lineNumber,
                        lineData=sol.lineNumber
                    ))
                i += 1
                j += 1
            elif timeDiff < 0:
                # Reference is earlier; advance reference pointer
                i += 1
            else:
                # Solution is earlier; advance solution pointer
                j += 1

        if i < nRef:
            missing_from_compare += nRef - i  # reference epochs that found no match in compare data
        if j < nData:
            missing_from_reference += nData - j  # compare epochs that found no match in reference data

        stats = ResidualMatchStats(
            matched=len(residuals),
            reference_total=nRef,
            compare_total=nData,
            missing_from_compare=missing_from_compare,
            missing_from_reference=missing_from_reference,
        )

        Log.info(f"Matched residuals: {stats.matched}/{nRef}")
        if stats.missing_from_compare:
            Log.warning(f"Unmatched reference epochs (missing in compare): {stats.missing_from_compare}")
        if stats.missing_from_reference:
            Log.warning(f"Unmatched compare epochs (missing in reference): {stats.missing_from_reference}")
        if stats.matched < max(1, min(nRef, nData)) * 0.5:
            Log.warning(f"Low match rate: {stats.matched / max(1, min(nRef, nData)):.1%}")

        return residuals, stats




    def compare_satellite_counts(self, ref_data: List[PositionData], comp_data: List[PositionData], time_tolerance: float = 1.0) -> List[Tuple[datetime.datetime, int, int]]:
        return _compare_satellite_counts(ref_data, comp_data, time_tolerance)

    def calculate_stats(self, residuals: List[ResidualData]) -> Dict[str, StatsResult]:
        return _calculate_stats(residuals)

    def calculateStats(self, residuals: List[ResidualData]) -> Dict[str, StatsResult]:
        return self.calculate_stats(residuals)

    @staticmethod
    def _summary_metrics_from_residuals(residuals: Sequence[ResidualData], tail_probs: Sequence[float]) -> Optional[Dict[str, Any]]:
        return _summary_metrics_from_residuals(residuals, tail_probs)

    def plotResidualsComparison(self,
                                residualsList: List[List[ResidualData]],
                                labels: List[str],
                                outputDir: Path,
                                hoursPerSegment: int = 24,
                                jump_results: Optional[Dict[str, List[Dict[str, Any]]]] = None,
                                residual_limit: float = DEFAULT_RESIDUAL_LIMIT) -> None:
        include_overview = outputDir.name != 'plot'
        include_individual = outputDir.name != 'diff'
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

    def generate_cdf_outputs(self,
                             residuals_list: List[List[ResidualData]],
                             labels: List[str],
                             plot_dir: Path,
                             diff_dir: Path,
                             report_dir: Path,
                             cdf_options: Optional[Dict[str, Any]]) -> None:
        _generate_cdf_outputs(residuals_list, labels, plot_dir, diff_dir, report_dir, cdf_options)

    def writeResidualsToFile(self, residuals: List[ResidualData], outputFile: Path) -> None:
        _write_residuals_to_file(residuals, outputFile)

    def generateReport(self,
                       stats: Dict[str, StatsResult],
                       residualsList: List[List[ResidualData]],
                       labels: List[str],
                       outputDir: Path,
                       jump_results: Optional[Dict[str, List[Dict[str, Any]]]] = None,
                       ns_diffs_summary: Optional[Dict[str, int]] = None) -> None:
        jump_results = jump_results or {}
        ns_diffs_summary = ns_diffs_summary or {}
        report_path = outputDir / 'report.txt'
        _write_summary_report(report_path, labels, stats, jump_results, ns_diffs_summary, self.parse_anomalies)
        for residuals, label in zip(residualsList, labels):
            if residuals:
                output_file = outputDir / f"{label}_residuals.txt"
                _write_residuals_to_file(residuals, output_file)

    def convertGroopsToPos_robust(self, inputPath: Path, outputPosPath: Path) -> Path:
        try:
            groopsData = self.parseGroopsResult(inputPath)
            if not groopsData:
                Log.warning('GROOPS parse yielded no data; attempting MJD+XYZ+VXYZ fallback...')
                mjdData = self.parseMjdXyzV(inputPath)
                if not mjdData:
                    raise ValueError('GROOPS source file contained no records')
                self.convertGnvToPos(mjdData, outputPosPath)
                Log.info(f'Converted MJD+XYZV fallback to POS: {outputPosPath}')
                return outputPosPath
            self.convertGnvToPos(groopsData, outputPosPath)
            Log.info(f'Converted GROOPS output to POS: {outputPosPath}')
            return outputPosPath
        except Exception as e:
            Log.error(f'convertGroopsToPos_robust failed: {e}')
            raise

    def cleanupTempFiles(self) -> None:
        for tempFile in self.tempFiles:
            if tempFile and tempFile.exists():
                try:
                    tempDir = tempFile.parent
                    shutil.rmtree(tempDir)
                    Log.info(f'Removed temporary directory: {tempFile}')
                except Exception as e:
                    Log.warning(f'Failed to remove temporary directory {tempFile}: {e}')

    def runComparison(self,
                      referenceFile: Path,
                      compareFiles: List[Path],
                      labels: Optional[List[str]],
                      outputDir: Path,
                      cdf_options: Optional[Dict[str, Any]] = None,
                      residual_limit: float = DEFAULT_RESIDUAL_LIMIT) -> None:
        try:
            self.parse_anomalies = {}
            diffDir = outputDir / 'diff'
            plotDir = outputDir / 'plot'
            reportDir = outputDir / 'report'

            for directory in (diffDir, plotDir, reportDir):
                if directory.exists():
                    if directory.is_dir():
                        shutil.rmtree(directory)
                    else:
                        directory.unlink()
                directory.mkdir(parents=True, exist_ok=True)

            Log.info('Pre-processing reference file...')
            refData, tempRef = self.preprocessFile(referenceFile, 'REFERENCE')
            if tempRef:
                self.tempFiles.append(tempRef)

            labels = ensure_unique_labels(compareFiles, labels)

            ns_diffs_summary: Dict[str, int] = {}
            residualsList: List[List[ResidualData]] = []
            residuals_map: Dict[str, List[ResidualData]] = {}
            match_stats_map: Dict[str, ResidualMatchStats] = {}

            for file, label in zip(compareFiles, labels):
                Log.info(f'Processing file: {file} (Label: {label})')
                data, temp = self.preprocessFile(file, label)
                if temp:
                    self.tempFiles.append(temp)

                diffs = self.compare_satellite_counts(refData, data)
                ns_diffs_summary[label] = len(diffs)
                if diffs:
                    nsFile = reportDir / f"{label}_ns_diff.txt"
                    with open(nsFile, 'w', encoding='utf-8') as nf:
                        nf.write('# Satellite count differences between reference and compared file')
                        nf.write('# time, ref_ns, comp_ns')
                        for dt, rns, cns in diffs:
                            nf.write(f"{dt.strftime('%Y-%m-%d %H:%M:%S.%f')}, {rns}, {cns}")
                    Log.info(f'Satellite count difference file created: {nsFile} (Differences: {len(diffs)})')
                else:
                    Log.info(f'{label}: Satellite counts are consistent with the reference file.')

                residuals, match_stats = self.calculateReferenceResiduals(data, refData, label)
                residuals_map[label] = residuals
                match_stats_map[label] = match_stats
                if residuals:
                    residualsList.append(residuals)
                else:
                    Log.warning(f'No residuals generated for file: {file}')

            if not residualsList:
                Log.error('No valid residual data available for plotting')
                return

            stats_map = self.calculate_stats([r for residuals in residualsList for r in residuals])

            Log.info('Residual statistics (RTN frame):')
            for label in labels:
                if label in stats_map:
                    stat = stats_map[label]
                    Log.info(f"{label}:")
                    Log.info(f"{'':<10} {'R':>10} {'T':>10} {'N':>10}")
                    Log.info(f"{'RMSE':<10} {stat.rRmse:>10.3f} {stat.tRmse:>10.3f} {stat.nRmse:>10.3f}")
                    Log.info(f"{'Max':<10} {stat.rMax:>10.3f} {stat.tMax:>10.3f} {stat.nMax:>10.3f}")
                    Log.info(f'Record count: {stat.count}')

            Log.info('Running jump detection (R/T/N)...')
            jump_results: Dict[str, List[Dict[str, Any]]] = {}
            for label, residuals in zip(labels, residualsList):
                times: List[datetime.datetime] = [r.datetime for r in residuals]
                comp_errors = {
                    'R': [r.r for r in residuals],
                    'T': [r.t for r in residuals],
                    'N': [r.n for r in residuals],
                }
                jumps = detect_jump_points(times, comp_errors)
                jump_results[label] = jumps

                Log.info(f'Detected {len(jumps)} jump points for {label}')

                if jumps:
                    jumpFile = reportDir / f"{label}_jumps.txt"
                    with open(jumpFile, 'w', encoding='utf-8') as jf:
                        jf.write('# Jump detection results (RTN)')
                        jf.write('# time, component, error_value(m), window_mean(m), window_std(m), diff(m)')
                        for jp in jumps:
                            jf.write(
                                f"{jp['time'].strftime('%Y-%m-%d %H:%M:%S.%f')}, "
                                f"{jp['component']}, {jp['error_value']:.6f}, "
                                f"{jp['window_mean']:.6f}, {jp['window_std']:.6f}, {jp['diff']:.6f}\n"
                            )
                    Log.info(f'Saved jump-point file: {jumpFile}')

            summary_tail_probs = tuple(SUMMARY_TAIL_PROBS)
            per_label_summary: Dict[str, Any] = {}
            aggregate_residuals: List[ResidualData] = []
            for label in labels:
                res_list = residuals_map.get(label, [])
                if res_list:
                    aggregate_residuals.extend(res_list)
                metrics = self._summary_metrics_from_residuals(res_list, summary_tail_probs)
                match_stats = match_stats_map.get(label)
                per_label_summary[label] = {
                    'metrics': metrics,
                    'missing_epochs': int(match_stats.missing_from_compare) if match_stats else None,
                    'jump_points': len(jump_results.get(label, [])),
                    'matched_epochs': int(match_stats.matched) if match_stats else None,
                    'reference_total': int(match_stats.reference_total) if match_stats else None,
                    'compare_total': int(match_stats.compare_total) if match_stats else None,
                }

            aggregate_metrics = self._summary_metrics_from_residuals(aggregate_residuals, summary_tail_probs)
            missing_aggregate = max((stats.missing_from_compare for stats in match_stats_map.values()), default=0)
            jump_total = sum(len(jump_results.get(label, [])) for label in labels)
            aggregate_info: Dict[str, Any] = {
                'metrics': aggregate_metrics,
                'missing_epochs': int(missing_aggregate),
                'jump_points': int(jump_total),
            }

            summary: Dict[str, Any] = {
                'generated_at': datetime.datetime.now().isoformat(),
                'tail_probs': list(summary_tail_probs),
                'reference_total': len(refData),
                'per_label': per_label_summary,
                'aggregate': aggregate_info,
            }
            self.latest_summary = summary
            summary_path = reportDir / 'summary_metrics.json'
            try:
                with open(summary_path, 'w', encoding='utf-8') as fp:
                    json.dump(summary, fp, ensure_ascii=False, indent=2)
                Log.info(f'Summary metrics saved: {summary_path}')
            except Exception as exc:
                Log.warning(f'Failed to write summary metrics: {exc}')

            self.generate_cdf_outputs(residualsList, labels, plotDir, diffDir, reportDir, cdf_options)

            self.plotResidualsComparison(
                residualsList,
                labels,
                diffDir,
                jump_results=jump_results,
                residual_limit=residual_limit,
            )
            self.plotResidualsComparison(
                residualsList,
                labels,
                plotDir,
                jump_results=jump_results,
                residual_limit=residual_limit,
            )

            self.generateReport(stats_map, residualsList, labels, reportDir, jump_results, ns_diffs_summary)

        finally:
            pass

