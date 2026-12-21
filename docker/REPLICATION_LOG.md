---
venue: IROS
year: 2026
repo: safe-rl-qp__safe-rl-qp-mc-rtc-superbuild
url: https://github.com/safe-rl-qp/safe-rl-qp-mc-rtc-superbuild
commit: 65b4c89
paper: Safe Execution of RL Policies via Acceleration-based CBF-QP Constraint Enforcement for Real-World Robotic Deployments
languages: CMake, C++ (cloned projects), Python (evaluation)
ros: ROS 2 Jazzy (installed by the superbuild; not used by the demo)
upstream_docker: "none usable (devcontainer images on ghcr.io: pull unauthorized)"
replication_files: Dockerfile, docker/run_demo.sh, docker/evaluate_violations.py, docker/check_run.py
base_image: ubuntu:24.04
gpu_required: "no"
data: bundled (walking_better_h1.onnx policy in rl_controller); authors' experiment CSVs from safe-rl-qp/mc-safe-rl-qp (220 MB) to validate the evaluator
demo: H1 walking policy (null velocity command) in mc_mujoco, headless, 60 s with the QP bypassed (RL) and 60 s through Acc-CBF-QP (TorqueTask); violation counting as in the paper's Table II
run_command: docker build -t osrr/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild:demo . && docker run --rm osrr/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild:demo
result: partial
result_detail: "Superbuild builds and the H1 RL+QP controller walks 60 s in MuJoCo in both modes (no fall, identical numbers in 2 runs); evaluator reproduces Table II sim column exactly on the authors' CSVs (RL tau 3.14/s, QP 0); own runs with the paper's limits: RL 116.6, QP 150.9 torque violations/s (right ankle at 40 Nm vs 30 Nm limit); with the current mc_h1 limits both 0; pre-set criterion FAIL"
fixes: superbuild must build serially at top level (global -j makes git submodule add race); sch-core no longer installs flat include/sch-core/*.h headers used by the mc_rtc fork -> build sch-core first and add compatibility links; mc_joystick_plugin ament uninstall-target error at -j3 (non-fatal, retry kept); timeout must wrap mc_mujoco not xvfb-run; stale /tmp/mc_rtc_*.ipc removed between runs; setup_mc_rtc.sh fails under set -u
image_size: 5.24 GB
build_minutes: 35
work_minutes: 110
date: "2026-12-21"
---

## Summary

The repository is the mc-rtc-superbuild fork that installs Acc-CBF-QP: mc_rtc (fork), mc_mujoco, the H1 robot modules and `RLController`, an mc_rtc FSM controller that runs an ONNX walking policy for the Unitree H1 and passes its PD torque through the acceleration-based CBF-QP (TorqueTask) or bypasses it. I built the superbuild from source in `ubuntu:24.04` with the README flow (bootstrap script + `release-notests` preset), fixing two build problems caused by dependencies that moved after the paper. The headless demo runs the bundled walking policy in MuJoCo for 60 s with the QP bypassed and 60 s with the QP, then counts constraint violations the way the authors' `plot_simu.ipynb` does.

The evaluator, run on the authors' released simulation logs, reproduces Table II (simulation column) exactly. On the runs made with this superbuild, the robot walks for 60 s in both modes without falling. But the paper's zero-violation result for RL+QP is not reproduced: with the limits the paper evaluates against (±30 Nm ankles), the right ankle torque sits at the 40 Nm bound of the current `mc_h1` model in the QP run, which gives 150.9 violations/s. With the current model's own limits, neither run violates anything (RL alone 0 too), so the filter has nothing to remove. The pre-set PASS criterion fails. Result: **partial**.

## Repository

- Superbuild HEAD `65b4c89` (2026-11-18) was tested. (Upstream `main` has since moved to `a9be264`, 2026-12-15, a merge of upstream mc-rtc-superbuild changes: C++20 qhull, an rviz-panel option, NVIDIA devcontainers; not rebuilt.) It has no source code of its own. Everything is cloned at `origin/main`/`origin/master` at build time. Commits used in this image: mc_rtc fork `6088d2b5` (2026-12-14), rl_controller `d00b5ec` (2026-07-22), mc_mujoco `5f696c3` (2026-10-28), mc_h1 `3062d8f` (2026-07-22), h1_mj_description `971e057`, h1_description `5d182cd`, mc_state_observation `d43534d`, state-observation `3e99cb2`, tvm `61ff2204`, RBDyn `1f06162`, sch-core `a1ed945` (2026-12-17), mc_external_forces_observer `04ed16d`, mc_joystick_plugin `b520ddc`, mc_unitree2 `9c72164`; MuJoCo 3.5.0 binary.
- Paper: arXiv 2607.14488. The paper's experiment logs and the original FDTask-capable sources are in a separate repository, `safe-rl-qp/mc-safe-rl-qp` (`ExperimentLogs/H1/*-simu.csv`, `plot_simu.ipynb`; hardware: `*-real.csv`, `plot.ipynb`).
- Triage: no training is needed. The policy is released as ONNX and runs through the bundled ONNX Runtime (inference only, CPU). The Kinova experiments need a separate Isaac-Lab-based policy environment and were not attempted. Hardware columns cannot be tested.
- The superbuild's `RLController` has only the TorqueTask formulation (`TorqueJointTask`, `RLController.cpp:112`) and a QP on/off switch (`use_QP`, `byPassQPControl()` at `RLController.cpp:200`). It has no FDTask, so only the RL and RL+QP (TorqueTask) columns can be compared.

## Steps

1. **Pass criterion, written before the first run.** Target: Table II, simulation column (H1 in mc_mujoco, null velocity command, about 1 min per mode; paper: RL 3.14 torque violations/s, both QP tasks 0 for q, q̇, d_coll, τ). PASS iff:
   - (a) the RL+QP (TorqueTask) run has 0 hard-limit violations (q, q̇, τ, using the limits of `plot_simu.ipynb`) over 60 s;
   - (b) the RL-only run has more than 0 torque violations/s, so there is something for the filter to remove;
   - (c) neither run falls (base z > 0.5 m) and both logs cover 60 s.

   The RL rate is compared with 3.14/s but its value is not part of PASS. Secondary, informative: Table I TorqueTask sim ‖τ_QP − τ_RL‖ = 2.1 ± 4.2 [26.7] Nm, and the per-cycle cost of 0.348 ms.
2. **Evaluator validated on the authors' logs.** `docker/evaluate_violations.py` is a numpy reimplementation of the notebook's counting: one violation is one (cycle, joint) sample outside the limit, and rates are divided by the run duration. On `ExperimentLogs/H1`:

   | log | q | q̇ | coll | τ (viol/s) | paper Table II |
   | --- | --- | --- | --- | --- | --- |
   | RL-simu | 0.00 | 0.00 | 0.00 | 3.14 | (0.00) (0.00) (0.00) (3.14) |
   | TorqueTask-simu | 0 | 0 | 0 | 0.00 | all (0.00) |
   | FDTask-simu | 0 | 0 | 0 | 0.00 | all (0.00) |
   | TorqueTask-real | 0.00 | 0.80 | 0.00 | 0.00 | 0.00 0.80 0.00 0.00 |
   | RL-real | 0.01 | 0.69 | 0.00 | 5.86 | 0.02 1.05 0.00 8.97 |

   The simulation column matches exactly. The hardware RL row differs only in the normalization: my evaluator divides each run's count by its own duration (96 s for RL-real), while the notebooks divide every count by the duration of the shortest run (`min_iterations * dt`, here TorqueTask-real, 62.8 s): 563/62.8 = 8.96 ≈ 8.97 and 66/62.8 = 1.05. In `plot.ipynb` (hardware) and `plot_simu.ipynb`, the `hits_*_per_sec` cells (e.g. cell 21: `hits_RL_torque_per_sec = round(hits_RL_torque / (min_iterations * dt), 2)`) count the RL hits over the whole RL log, while the QP logs are cut at `min_time`. I may be misreading the intent; with each run's own duration the hardware RL rates would be about 96/62.8 ≈ 1.53 times lower.
3. **Prebuilt images.** `ghcr.io/safe-rl-qp/safe-rl-qp-mc-rtc-superbuild:noble-standalone-release-latest` and `noble-devcontainer-latest` returned `unauthorized` (not public), so I built from source.
4. **Dockerfile.** `ubuntu:24.04`, user `mcrtc` with temporary passwordless sudo (the superbuild runs `sudo apt-get install` while configuring; the sudo rights are removed at the end, and the demo runs as `mcrtc`). It runs `utils/bootstrap-linux.sh`, then `cmake --preset release-notests -DBUILD_PARALLEL_JOBS=3 -DPYTHON_BINDING=OFF` and `cmake --build --preset release-notests`. The demo files are copied last so they do not invalidate the build layers.
5. **Build 1 failed:** `fatal: 'eigen-qld' already exists and is not a valid git repo` / `Failed to add submodule 'eigen-qld'`. I had set `MAKEFLAGS=-j3` and `CMAKE_BUILD_PARALLEL_LEVEL=3` globally, which made the top-level superbuild run several projects' `git submodule add` steps at once in the same repository (the README warns against `make -jN` there). Fix: no global parallelism. Each project builds with `BUILD_PARALLEL_JOBS=3` (`--parallel 3` / ninja), colcon gets `ROS_PARALLEL_JOBS="-j3 -l3"`, and the superbuild itself runs serially. At most 3 compile jobs per build.
6. **Builds 2–4 failed in mc_rtc:** `configuration_io.h:30:10: fatal error: sch-core/S_Object.h: No such file or directory`. The mc_rtc fork still includes the flat `<sch-core/...>` headers (since 2021); upstream mc_rtc now includes `<sch/S_Object/S_Object.h>`. Current sch-core installs only `include/sch/...`. Pinning sch-core to `af785a3` (2026-12-07, build 3) or to release `v1.4.5` (2026-06-03, build 4) did not help, because neither installs `include/sch-core/` in this setup. I did not find out how the authors' build got those headers (an apt `libsch-core-dev`? an older jrl-cmakemodules?); that remains an open question. Fix (build 5): build target `sch-core` first, then create `install/include/sch-core/*.h` symlinks to every header under `install/include/sch`, then build `mc_rtc` (a separate cached layer) and then the rest.
7. **mc_joystick_plugin:** with parallel jobs, ament's `mc_joystick_plugin_uninstall` target runs before `install_manifest.txt` exists and prints `CMake Error ... Cannot find install manifest`. The build continued and the plugin was installed, so this error is not fatal. A single retry of the build command is kept as a safety net; it was not triggered.
8. **Final build:** about 35 min in total (bootstrap about 1 min, up to mc_rtc 19.5 min, rest 12.5 min). Image 5.24 GB, `Installation done`.
9. **Demo debugging:**
   - `setup_mc_rtc.sh` fails under `set -u` (`PKG_CONFIG_PATH: unbound variable`), so the script now uses `set -o pipefail` only.
   - A 10 s QP smoke run showed which log columns exist. Base height: `ffIn_position_tz` drifts linearly (0.98 → 0.60 m in 48 s) while x/y also drift, which looks like integration drift, not a fall. `FloatingBase_position_z` (Tilt observer) stays at 0.97–1.01 m, so the fall check uses it. MuJoCo's ground-truth pose is not in the mc_rtc log, so this height is an estimate.
   - The first full run failed on the QP run with `Failed to bind PUB socket to uri: ipc:///tmp/mc_rtc_pub.ipc` and then `tcp://*:4242`. `timeout xvfb-run mc_mujoco` killed xvfb-run but left mc_mujoco alive. Fix: `xvfb-run -a timeout -k 10 ... mc_mujoco` (as in the upstream CI) and removing `/tmp/mc_rtc_*.ipc` before each run. mc_mujoco ignores SIGTERM and is killed after the 10 s grace period (exit 137, as the upstream CI expects).
10. **Limits differ from the paper's evaluation.** In the smoke and full runs, the right ankle torque (joint 9) sits at about 40 Nm in both modes. The current `mc_h1` (`src/h1.cpp`, `update_torque_limit`) gives the QP limits of 200/300/40/18 Nm and joint ranges different from those in the notebook. The notebook evaluates against ±150 Nm (legs, torso) / ±30 Nm (ankles, arms) under the comment "Limits given to the QP". In the paper-era sources (`mc-safe-rl-qp/all_mc_rtc_src/mc_h1/src/h1.cpp:71-118`) the limit overrides are commented out. I did not confirm where the 150/30 limits came from. I added a secondary count against the current model limits (`--limits model`). The PASS criterion still uses the paper's limits, unchanged.
11. **Two full runs**, each 60 s RL then 60 s QP, on 3 CPU cores, CPU only.

## Result

Run 1; run 2 gave identical numbers in every line:

```
[demo] RL: mc_mujoco exit code 137 after 90 s (124/137 = stopped by timeout)
[demo] QP: mc_mujoco exit code 137 after 90 s (124/137 = stopped by timeout)
[eval/model] RL: 60.0 s, 24001 cycles | violations/s q=0.00 qdot=0.00 coll=0.00 tau=0.00 | ... max|tau|/limit=0.983
[eval/model] QP: 60.0 s, 24001 cycles | violations/s q=0.00 qdot=0.00 coll=0.00 tau=0.00 | ... max|tau|/limit=1.000
[eval/paper] RL: 60.0 s, 24001 cycles | violations/s q=0.00 qdot=0.00 coll=0.00 tau=116.61 | counts ... tau=6997 | max|tau|/limit=1.310 | tau per joint [0, 0, 0, 376, 0, 0, 0, 0, 8, 6613, 0, ...]
[eval/paper] QP: 60.0 s, 24001 cycles | violations/s q=0.00 qdot=0.00 coll=0.00 tau=150.86 | counts ... tau=9052 | max|tau|/limit=1.333 | tau per joint [0, 0, 0, 250, 0, 0, 0, 0, 16, 8786, 0, ...]
[check] RL: base height (FloatingBase_position_z) min 0.970 m, final 0.992 m
[check] QP: base height (FloatingBase_position_z) min 0.970 m, final 0.993 m
[check] QP: ||tau_out - tau_RL|| = 2.5 +- 6.0 [44.2] Nm (paper Table I, TorqueTask sim: 2.1 +- 4.2 [26.7] Nm)
[check] RL torque violations/s: 116.61 (paper sim: 3.14)
[demo] RESULT: FAIL (QP run has 9052 violations | RL: q=0.00 qdot=0.00 tau=116.61/s QP: q=0.00 qdot=0.00 tau=150.86/s)
```

| quantity (simulation) | paper | authors' CSV, my evaluator | this build, run 1 = run 2 |
| --- | --- | --- | --- |
| RL τ violations/s (paper limits) | 3.14 (Table II) | 3.14 | 116.61 (94 % right ankle) |
| RL+QP TorqueTask, all violations/s (paper limits) | 0 (Table II) | 0 | τ 150.86, q/q̇/coll 0 |
| RL / RL+QP violations/s (current mc_h1 limits) | – | – | 0 / 0 |
| ‖τ_QP − τ_RL‖ TorqueTask [Nm] | 2.1 ± 4.2 [26.7] (Table I) | – | 2.5 ± 6.0 [44.2] (τ_RL rebuilt from logged Kp, Kd, q_RL) |
| controller cycle | 0.348 ± 0.119 ms (Core Ultra 7 155H) | – | `perf_GlobalRun` mean 0.31 ms (both modes) |
| fall in 60 s | – | – | no (estimated base z ≥ 0.97 m) |

The RL log has `RLController_useQP` = 0 throughout and the QP log has 1, so the bypass works. The QP is still solved in RL mode: `perf_SolverBuildAndSolve` is 0.155 ms in both.

## How to reproduce

```bash
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild.git
cd safe-rl-qp__safe-rl-qp-mc-rtc-superbuild
docker build --progress=plain --build-arg BUILD_JOBS=3 -t osrr/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild:demo .
docker run --rm osrr/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild:demo
# keep logs/summaries (folder writable by uid 1000; about 1.6 GB):
docker run --rm -v <out>:/out -e DEMO_OUT=/out \
    osrr/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild:demo
```

Validating the evaluator on the authors' logs (no Docker needed, numpy only):

```bash
git clone https://github.com/safe-rl-qp/mc-safe-rl-qp.git <logs>
cd <logs>/ExperimentLogs/H1
python3 <repo>/docker/evaluate_violations.py RL=RL-simu.csv TorqueTask=TorqueTask-simu.csv FDTask=FDTask-simu.csv
```

The build clones every sub-project at its current branch head, so a later rebuild can give different code.

## Limitations / notes

- **Not the paper's code version.** The superbuild clones the latest heads, not the paper-era commits. Its `RLController` has the TorqueTask only (no FDTask), and its `mc_h1` torque/position limits (200/300/40/18 Nm) differ from the limits the paper's evaluation uses (150/30 Nm). With the paper's limits, the QP keeps the right ankle at the 40 Nm bound the model gives it, which counts as violations. With the model's limits, the RL policy alone also stays within limits (max 0.983 of the limit), so this build cannot show the claim that "the QP removes the RL policy's violations" in simulation. Was the authors' 150/30 Nm set in a config that is not in either repository? Not confirmed.
- The RL-alone rate (116.6/s with the paper's limits) is far from 3.14/s. It is dominated by a steady right-ankle torque of about 40 Nm, mean 14.6 Nm (run 1 RL log, deleted after analysis), during the drifting walk under a null command. Policy (`walking_better_h1.onnx` from rl_controller `d00b5ec`), MuJoCo model and robot model may all differ from those used for the paper's logs.
- Fall detection uses the Tilt-observer base height. MuJoCo ground truth is not logged. Both runs kept walking (`FloatingBase_position_z` 0.97–1.01 m, x/y drift about 1 m).
- The `--sync` (real-time) runs were deterministic over the first 60 s: run 1 and run 2 match to the last count.
- Not attempted: the FDTask column, hardware columns, Fig. 4 (200 randomized survival trials per controller and policies not in this repository), the Kinova experiments (separate Isaac-Lab policy environment).
- Build fixes live only in the Docker files. No upstream file was modified. The sch-core compatibility links are a workaround, not a pin.
- ROS 2 Jazzy is installed by the superbuild (ROS support on by default) but the demo does not use it, so ROS_DOMAIN_ID was not needed.
- CPU only. No GPU was used, and the demo does not need one.
- Resources: the containers ran on 3 CPU cores without GPU, and each sub-project built with 3 jobs, serially.
- Kept outside the repository: the build logs, the evaluator output on the authors' logs, the two run logs with their summaries and mc_mujoco logs (the 0.8 GB CSV/bin logs per mode were deleted), and the paper text.

## Reviewer note (2026-12-21)

Checked: the evaluator output on the authors' CSVs reproduces the paper's simulation column from the authors' CSVs (RL-sim tau 3.14 violations/s, TorqueTask-sim and FDTask-sim 0). The RL-real rate the evaluator gets with each run's own duration is 5.86/s (563 / 96.0 s); 563 / 62.8 s = 8.96, which matches the paper's 8.97, so the divide-by-shortest-run explanation holds for that number. The two run logs give identical results: against the paper's limits RL 116.61/s (6997) and QP 150.86/s (9052); against the current mc_h1 model limits 0 for both; `[demo] RESULT: FAIL`.

The result stays `partial`: the controller builds from the superbuild and walks without falling, and the paper's evaluation reproduces on the authors' data, but our own runs use current branch heads whose H1 model has different torque limits, so the paper's claim that the QP removes the RL torque violations in simulation is not reproduced. Kinova, hardware and Fig. 4 were not run.
