#!/usr/bin/env python3
"""Constraint-violation rates of an H1 run, as in Table II of the Acc-CBF-QP paper.

Reimplements the counting of ExperimentLogs/H1/plot_simu.ipynb from
https://github.com/safe-rl-qp/mc-safe-rl-qp without pandas: one violation is one
(control cycle, joint) sample outside the hard limit, and the rate is
violations / run duration [1/s].

  * torque  : tauOut_i outside +-150 Nm (legs, torso) / +-30 Nm (ankles, arms)
  * position: qIn_i outside the H1 hard joint limits
  (--limits model: the limits of the current mc_h1 module instead, see MODEL_LIMITS)
  * velocity: alphaIn_i outside the H1 hard velocity limits
  * collision (only when CollisionMonitor_*_distance/_ds columns exist):
    distance < ds

Input: mc_rtc logs converted to CSV (mc_bin_utils convert ... csv, ';' separated)
or the authors' bundled CSV files. The default control period is 2.5 ms (400 Hz).

Usage: evaluate_violations.py [--dt 0.0025] [--tmax T] LABEL=file.csv [...]
Prints one summary line per file and, with --summary FILE, writes a TSV.
"""

import argparse
import csv
import math
import sys

import numpy as np

TORQUE_UP = np.array([150.0, 150.0, 150.0, 150.0, 30.0, 150.0, 150.0, 150.0, 150.0, 30.0,
                      150.0, 30.0, 30.0, 30.0, 30.0, 30.0, 30.0, 30.0, 30.0])
Q_UP = np.array([0.48, 0.35, 2.58, 2.1, 0.57, 0.48, 0.35, 2.58, 2.1, 0.57, 0.35,
                 1.05, 0.39, 1.35, 1.3, 1.05, 0.39, 1.35, 1.3])
Q_LOW = np.array([-0.48, -0.35, -2.58, 0.05, -0.92, -0.48, -0.35, -2.58, 0.05,
                  -0.92, -0.35, -1.05, -0.39, -1.35, -1.3, -1.05, -0.39, -1.35, -1.3])
# Hard velocity limits as logged (RLController_qdot_limHard_*) in the authors' runs
QDOT_UP = np.array([23.0, 23.0, 23.0, 14.0, 9.0, 23.0, 23.0, 23.0, 14.0, 9.0, 23.0,
                    9.0, 9.0, 20.0, 20.0, 9.0, 9.0, 20.0, 20.0])
PAPER_LIMITS = (Q_LOW, Q_UP, QDOT_UP, TORQUE_UP)

# Limits that the current mc_h1 robot module (bastien-muraccioli/mc_h1, src/h1.cpp)
# gives to the QP; the superbuild builds this version, which differs from the paper's.
MODEL_Q_LOW = np.array([-0.35, -0.3, -2.0, -0.05, -0.75, -0.35, -0.3, -2.0, -0.05, -0.75, -1.65,
                        -2.7, -0.2, -0.8, -0.85, -2.7, -2.8, -3.8, -0.85])
MODEL_Q_UP = np.array([0.35, 0.3, 0.9, 1.7, 0.4, 0.35, 0.3, 0.9, 1.7, 0.4, 1.65,
                       2.7, 2.8, 3.8, 2.4, 2.7, 0.2, 0.8, 2.4])
MODEL_TORQUE_UP = np.array([200.0, 200.0, 200.0, 300.0, 40.0, 200.0, 200.0, 200.0, 300.0, 40.0,
                            200.0, 40.0, 40.0, 18.0, 18.0, 40.0, 40.0, 18.0, 18.0])
MODEL_LIMITS = (MODEL_Q_LOW, MODEL_Q_UP, QDOT_UP, MODEL_TORQUE_UP)
NJ = 19


def load(path):
    """Return (header list, float matrix) of a ';' or ',' separated log."""
    with open(path, newline="", encoding="utf-8") as fh:
        first = fh.readline()
        sep = ";" if first.count(";") >= first.count(",") else ","
        header = [c.strip() for c in first.split(sep)]
        wanted = ["t"] + [f"{p}_{i}" for p in ("tauOut", "qIn", "alphaIn") for i in range(NJ)]
        wanted += [c for c in header if c.startswith("CollisionMonitor_")
                   and (c.endswith("_distance") or c.endswith("_ds"))]
        wanted += [c for c in header if c in ("RLController_useQP",)]
        idx = [header.index(c) for c in wanted if c in header]
        names = [header[i] for i in idx]
        rows = []
        for rec in csv.reader(fh, delimiter=sep):
            if not rec:
                continue
            vals = []
            for i in idx:
                try:
                    vals.append(float(rec[i]))
                except (ValueError, IndexError):
                    vals.append(math.nan)
            rows.append(vals)
    return names, np.array(rows, dtype=float)


def evaluate(path, dt, tmax=None, limits=PAPER_LIMITS):
    q_low, q_up, qdot_up, tau_up = limits
    names, data = load(path)
    col = {n: k for k, n in enumerate(names)}
    missing = [n for n in ("tauOut_0", "qIn_0", "alphaIn_0") if n not in col]
    if missing:
        raise SystemExit(f"{path}: missing columns {missing}")
    if tmax is not None and "t" in col:
        data = data[data[:, col["t"]] - data[0, col["t"]] <= tmax]
    n = data.shape[0]

    def block(prefix):
        return data[:, [col[f"{prefix}_{i}"] for i in range(NJ)]]

    tau, q, qd = block("tauOut"), block("qIn"), block("alphaIn")
    res = {
        "samples": n,
        "duration_s": n * dt,
        "tau": int(((tau < -tau_up) | (tau > tau_up)).sum()),
        "q": int(((q < q_low) | (q > q_up)).sum()),
        "qdot": int(((qd < -qdot_up) | (qd > qdot_up)).sum()),
        "max_abs_tau_ratio": float(np.nanmax(np.abs(tau) / tau_up)) if n else math.nan,
        "tau_per_joint": ((tau < -tau_up) | (tau > tau_up)).sum(axis=0).astype(int).tolist(),
    }
    dist = sorted(c for c in names if c.endswith("_distance"))
    coll = 0
    for c in dist:
        ds = c[: -len("_distance")] + "_ds"
        if ds in col:
            coll += int((data[:, col[c]] < data[:, col[ds]]).sum())
    res["coll"] = coll if dist else None
    if "RLController_useQP" in col:
        res["useQP_mean"] = float(np.nanmean(data[:, col["RLController_useQP"]]))
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", help="LABEL=path/to/log.csv")
    ap.add_argument("--dt", type=float, default=0.0025)
    ap.add_argument("--tmax", type=float, default=None, help="only the first TMAX seconds")
    ap.add_argument("--summary", default=None, help="write a TSV summary here")
    ap.add_argument("--limits", choices=("paper", "model"), default="paper",
                    help="paper: limits of the paper's notebook (Table II); "
                         "model: limits of the current mc_h1 module")
    args = ap.parse_args()

    out = []
    for spec in args.runs:
        label, _, path = spec.partition("=")
        r = evaluate(path, args.dt, args.tmax,
                     PAPER_LIMITS if args.limits == "paper" else MODEL_LIMITS)
        dur = r["duration_s"] or math.nan
        rates = {k: (r[k] / dur if r[k] is not None else None) for k in ("q", "qdot", "coll", "tau")}
        r.update({f"{k}_per_s": v for k, v in rates.items()})
        r["label"] = label
        out.append(r)

        def fmt(v):
            return "n/a" if v is None else f"{v:.2f}"

        print(f"[eval/{args.limits}] {label}: {r['duration_s']:.1f} s, {r['samples']} cycles | violations/s "
              f"q={fmt(rates['q'])} qdot={fmt(rates['qdot'])} coll={fmt(rates['coll'])} "
              f"tau={fmt(rates['tau'])} | counts q={r['q']} qdot={r['qdot']} coll={r['coll']} "
              f"tau={r['tau']} | max|tau|/limit={r['max_abs_tau_ratio']:.3f} | tau per joint {r['tau_per_joint']}")
    if args.summary:
        keys = ["label", "duration_s", "samples", "q", "qdot", "coll", "tau",
                "q_per_s", "qdot_per_s", "coll_per_s", "tau_per_s", "max_abs_tau_ratio"]
        with open(args.summary, "w", encoding="utf-8") as fh:
            fh.write("\t".join(keys) + "\n")
            for r in out:
                fh.write("\t".join(str(r.get(k)) for k in keys) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
