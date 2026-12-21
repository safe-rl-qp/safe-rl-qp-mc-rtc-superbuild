#!/usr/bin/env bash
# Headless Acc-CBF-QP demo: the bundled H1 walking policy (walking_better_h1.onnx,
# null velocity command) in MuJoCo, once with the QP bypassed ("RL") and once
# filtered by the acceleration-based CBF-QP with the TorqueTask ("QP").
# Each run lasts DEMO_SECONDS of (real-time synchronised) simulation; the mc_rtc
# logs are converted to CSV and the hard-limit violations are counted as in the
# paper's Table II (docker/evaluate_violations.py). The violations are also
# counted against the limits of the current mc_h1 module (what the QP enforces
# in this build), which differ from the paper's; that count is informative only.
#
# PASS criterion (fixed before the first run):
#   * the QP run has 0 violations (joint position, velocity, torque; the paper's
#     limits from ExperimentLogs/H1/plot_simu.ipynb) over DEMO_SECONDS,
#   * the RL run has more than 0 torque-limit violations/s (paper, simulation: 3.14/s),
#     i.e. there is something for the filter to remove,
#   * neither run falls (estimated floating-base height stays above DEMO_FALL_Z, 0.5 m) and
#     both logs cover DEMO_SECONDS.
#
# Environment: DEMO_SECONDS (60), DEMO_MODES ("RL QP"), DEMO_OUT (output folder,
# default: a new temporary folder), DEMO_FALL_Z (0.5).
set -o pipefail

SECS="${DEMO_SECONDS:-60}"
MODES="${DEMO_MODES:-RL QP}"
FALL_Z="${DEMO_FALL_Z:-0.5}"
OUT="${DEMO_OUT:-$(mktemp -d -t accbfqp_demo.XXXXXX)}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WS="${HOME}/workspace"
POLICY_DIR="${WS}/devel/rl_controller/policy"
CFG_DIR="${HOME}/.config/mc_rtc"
mkdir -p "${OUT}" "${CFG_DIR}/controllers"

# shellcheck disable=SC1091
source "${WS}/install/setup_mc_rtc.sh"

CTL_YAML="$(find "${WS}/install" -name RLController.yaml -path '*etc*' -print -quit)"
echo "[demo] controller config: ${CTL_YAML}"
echo "[demo] output folder: ${OUT}"
echo "[demo] ${SECS} s per run, modes: ${MODES}"

WALL=$((SECS + 20))
EVAL_ARGS=()
for mode in ${MODES}; do
  run_dir="${OUT}/${mode}"
  mkdir -p "${run_dir}"
  case "${mode}" in
    RL) use_qp=false ;;
    QP) use_qp=true ;;
    *) echo "[demo] unknown mode ${mode}"; exit 2 ;;
  esac
  printf 'MainRobot: H1\nEnabled: RLController\nTimestep: 0.0025\nLogPolicy: threaded\nLogDirectory: %s\nLogTemplate: H1_%s\n' \
    "${run_dir}" "${mode}" > "${CFG_DIR}/mc_rtc.yaml"
  # User controller config: the installed one with use_QP set for every policy
  sed -E "s/use_QP: (true|false)/use_QP: ${use_qp}/" "${CTL_YAML}" \
    > "${CFG_DIR}/controllers/RLController.yaml"
  echo "[demo] ${mode}: policies with use_QP=${use_qp}: $(grep -c "use_QP: ${use_qp}" "${CFG_DIR}/controllers/RLController.yaml")"

  echo "[demo] ${mode}: mc_mujoco --sync --without-visualization for ${SECS} s (+ start-up)"
  # A killed mc_mujoco leaves its GUI-server sockets behind; the next start
  # would fail with "Failed to bind PUB socket to uri: ipc:///tmp/mc_rtc_pub.ipc".
  rm -f /tmp/mc_rtc_pub.ipc /tmp/mc_rtc_rep.ipc
  start=$(date +%s)
  # timeout must wrap mc_mujoco itself (as in the upstream CI): wrapping xvfb-run
  # leaves mc_mujoco running, holding tcp port 4242 for the next run.
  ( cd "${POLICY_DIR}" && xvfb-run -a timeout -k 10 "${WALL}" \
      mc_mujoco --sync --without-visualization --without-mc-rtc-gui ) \
      > "${run_dir}/mc_mujoco.log" 2>&1
  code=$?
  echo "[demo] ${mode}: mc_mujoco exit code ${code} after $(( $(date +%s) - start )) s (124/137 = stopped by timeout)"
  grep -m3 -iE "error|exception|failed" "${run_dir}/mc_mujoco.log" | sed "s/^/[demo] ${mode} log: /"

  bin="$(find "${run_dir}" -name '*.bin' -printf '%T@ %p\n' | sort -n | tail -n1 | cut -d' ' -f2-)"
  if [ -z "${bin}" ]; then
    echo "[demo] ${mode}: no mc_rtc log written"; tail -n 20 "${run_dir}/mc_mujoco.log"
    echo "[demo] RESULT: FAIL (no log for ${mode})"; exit 1
  fi
  mc_bin_to_log "${bin}" "${run_dir}/${mode}.csv" > "${run_dir}/convert.log" 2>&1
  EVAL_ARGS+=("${mode}=${run_dir}/${mode}.csv")
done

# Secondary: the limits the QP actually enforces in this build (current mc_h1 module)
python3 -I "${HERE}/evaluate_violations.py" --limits model --tmax "${SECS}" --summary "${OUT}/summary_model_limits.tsv" "${EVAL_ARGS[@]}"
# Primary (PASS criterion): the paper's limits, as in Table II / plot_simu.ipynb
python3 -I "${HERE}/evaluate_violations.py" --limits paper --tmax "${SECS}" --summary "${OUT}/summary.tsv" "${EVAL_ARGS[@]}"
python3 -I "${HERE}/check_run.py" --secs "${SECS}" --fall-z "${FALL_Z}" "${OUT}/summary.tsv" "${EVAL_ARGS[@]}"
