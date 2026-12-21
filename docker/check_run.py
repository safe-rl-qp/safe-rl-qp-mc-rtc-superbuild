#!/usr/bin/env python3
"""Apply the demo's PASS criterion to the summary of evaluate_violations.py.

PASS iff
  * QP run: 0 hard-limit violations (q, qdot, tau, and collision when logged),
  * RL run: torque-limit violations/s > 0 (paper, simulation: 3.14/s),
  * both logs cover --secs seconds and the floating base never drops below --fall-z.

Also prints the torque deviation ||tau_out - tau_RL|| of the QP run (paper Table I,
TorqueTask in simulation: 2.1 +- 4.2 [26.7] Nm), with tau_RL = Kp (q_RL - q) - Kd qdot
rebuilt from the logged RLController_RL_q / kp_current / kd_current entries.

Usage: check_run.py --secs 60 --fall-z 0.5 summary.tsv RL=rl.csv QP=qp.csv
"""

import argparse
import csv
import math
import sys

import numpy as np

NJ = 19
# Floating-base height estimated by the controller's observer pipeline (Tilt observer).
# ffIn_position_tz is not used: it drifts linearly (~-8 mm/s) while the robot walks.
BASE_Z_COLUMNS = ("FloatingBase_position_z",)
PAPER_RL_TAU = 3.14


def read_columns(path, wanted_prefixes, tmax):
    with open(path, newline="", encoding="utf-8") as fh:
        first = fh.readline()
        sep = ";" if first.count(";") >= first.count(",") else ","
        header = [c.strip() for c in first.split(sep)]
        idx = [i for i, c in enumerate(header) if c == "t" or c.startswith(wanted_prefixes)]
        rows = []
        for rec in csv.reader(fh, delimiter=sep):
            vals = []
            for i in idx:
                try:
                    vals.append(float(rec[i]))
                except (ValueError, IndexError):
                    vals.append(math.nan)
            rows.append(vals)
    data = np.array(rows, dtype=float)
    cols = {header[i]: k for k, i in enumerate(idx)}
    if "t" in cols and len(data):
        data = data[data[:, cols["t"]] - data[0, cols["t"]] <= tmax]
    return cols, data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("summary")
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--secs", type=float, default=60.0)
    ap.add_argument("--fall-z", type=float, default=0.5)
    args = ap.parse_args()

    with open(args.summary, encoding="utf-8") as fh:
        summ = {r["label"]: r for r in csv.DictReader(fh, delimiter="\t")}

    ok = True
    reasons = []
    for spec in args.runs:
        label, _, path = spec.partition("=")
        cols, data = read_columns(path, ("FloatingBase_position", "RLController_RL_q_", "RLController_kp_current_",
                                         "RLController_kd_current_", "tauOut_", "qIn_", "alphaIn_"), args.secs)
        dur = float(summ[label]["duration_s"])
        if dur < args.secs - 0.5:
            ok = False
            reasons.append(f"{label} log covers only {dur:.1f} s")
        zcol = next((c for c in BASE_Z_COLUMNS if c in cols), None)
        if zcol is None:
            print(f"[check] {label}: no base-height column found (looked for {BASE_Z_COLUMNS})")
            ok = False
            reasons.append(f"{label} base height not logged")
        else:
            z = data[:, cols[zcol]]
            print(f"[check] {label}: base height ({zcol}) min {np.nanmin(z):.3f} m, final {z[-1]:.3f} m")
            if np.nanmin(z) < args.fall_z:
                ok = False
                reasons.append(f"{label} fell (base z {np.nanmin(z):.2f} m < {args.fall_z} m)")
        names = [f"RLController_RL_q_{i}" for i in range(NJ)]
        if label == "QP" and all(n in cols for n in names) and f"RLController_kp_current_{NJ - 1}" in cols:
            def blk(p):
                return data[:, [cols[f"{p}_{i}"] for i in range(NJ)]]
            tau_rl = blk("RLController_kp_current") * (blk("RLController_RL_q") - blk("qIn")) \
                - blk("RLController_kd_current") * blk("alphaIn")
            err = np.linalg.norm(blk("tauOut") - tau_rl, axis=1)
            print(f"[check] QP: ||tau_out - tau_RL|| = {np.nanmean(err):.1f} +- {np.nanstd(err):.1f} "
                  f"[{np.nanmax(err):.1f}] Nm (paper Table I, TorqueTask sim: 2.1 +- 4.2 [26.7] Nm)")

    def total(label):
        r = summ[label]
        return sum(int(r[k]) for k in ("q", "qdot", "tau") ) + (int(r["coll"]) if r["coll"] not in ("None", "") else 0)

    if "QP" in summ:
        if total("QP") != 0:
            ok = False
            reasons.append(f"QP run has {total('QP')} violations")
    else:
        ok = False
        reasons.append("no QP run")
    if "RL" in summ:
        rl_tau = float(summ["RL"]["tau_per_s"])
        print(f"[check] RL torque violations/s: {rl_tau:.2f} (paper sim: {PAPER_RL_TAU})")
        if rl_tau <= 0:
            ok = False
            reasons.append("RL run has no torque violations (nothing to filter)")
    else:
        ok = False
        reasons.append("no RL run")

    line = " ".join(f"{lab}: q={float(r['q_per_s']):.2f} qdot={float(r['qdot_per_s']):.2f} "
                    f"tau={float(r['tau_per_s']):.2f}/s" for lab, r in summ.items())
    if ok:
        print(f"[demo] RESULT: PASS ({line})")
        return 0
    print(f"[demo] RESULT: FAIL ({'; '.join(reasons)} | {line})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
