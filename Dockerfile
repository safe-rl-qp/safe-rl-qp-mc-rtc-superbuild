# Acc-CBF-QP superbuild (mc_rtc + mc_mujoco + RLController for the Unitree H1)
# built from source with the README's install flow, plus a headless demo that
# runs the bundled walking policy in MuJoCo with and without the CBF-QP filter
# and counts constraint violations (paper Table II, simulation column).
#
# Build (about 35 min on 3 cores; BUILD_JOBS sets the per-project parallelism):
#   docker build --progress=plain --build-arg BUILD_JOBS=3 \
#       -t osrr/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild:demo .
#
# Run the demo (CPU only, headless, ends by itself, prints "[demo] RESULT: PASS|FAIL"):
#   docker run --rm osrr/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild:demo
#   Options (environment variables): DEMO_SECONDS (simulated seconds per run, default 60),
#   DEMO_MODES (default "RL QP"), DEMO_OUT (output folder, default a temporary folder).
#   Mount a folder writable by uid 1000 and set DEMO_OUT to keep the mc_rtc logs
#   (about 0.8 GB per mode once converted to CSV) and the summaries:
#       -v "$PWD/out:/out" -e DEMO_OUT=/out
#
# Interactive MuJoCo window (Linux host with X11):
#   xhost +local:docker
#   docker run --rm -it -e DISPLAY=$DISPLAY -v /tmp/.X11-unix:/tmp/.X11-unix \
#       osrr/safe-rl-qp__safe-rl-qp-mc-rtc-superbuild:demo \
#       bash -c 'source ~/workspace/install/setup_mc_rtc.sh \
#                && cd ~/workspace/devel/rl_controller/policy && mc_mujoco --sync'

FROM ubuntu:24.04

ARG BUILD_JOBS=3
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    TZ=Etc/UTC

# Minimal system setup; the rest is installed by the upstream bootstrap script
# and by the superbuild itself (it calls "sudo apt-get install" while configuring).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        sudo tzdata locales ca-certificates git lsb-release \
        xvfb xauth python3-numpy \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -s /bin/bash mcrtc \
    && echo "mcrtc ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/mcrtc-build \
    && chmod 0440 /etc/sudoers.d/mcrtc-build

USER mcrtc
WORKDIR /home/mcrtc
RUN git config --global user.name "osrr-build" \
    && git config --global user.email "osrr-build@example.invalid"

# Superbuild sources only (docker/ is copied last so that editing the demo
# does not invalidate the long build layers)
ARG SB=/home/mcrtc/safe-rl-qp-mc-rtc-superbuild
COPY --chown=mcrtc:mcrtc CMakeLists.txt CMakePresets.json mc_rtc.cmake uri.cmake ${SB}/
COPY --chown=mcrtc:mcrtc cmake ${SB}/cmake
COPY --chown=mcrtc:mcrtc extensions ${SB}/extensions
COPY --chown=mcrtc:mcrtc robots ${SB}/robots
COPY --chown=mcrtc:mcrtc utils ${SB}/utils

# 1) README "bootstrapping" step (apt toolchain, Kitware CMake, ~/.mc-rtc-venv)
RUN /home/mcrtc/safe-rl-qp-mc-rtc-superbuild/utils/bootstrap-linux.sh \
    && sudo rm -rf /var/lib/apt/lists/*

# 2) README "build" step with the CI preset (release-notests, WITH_H1=ON by default).
#    Python bindings are turned off (not needed by the demo, and Cython builds are slow).
#    Every sub-project builds with BUILD_JOBS parallel jobs (BUILD_PARALLEL_JOBS,
#    ROS_PARALLEL_JOBS for colcon); the superbuild itself must run serially
#    (a global MAKEFLAGS/CMAKE_BUILD_PARALLEL_LEVEL makes the "git submodule add"
#    steps of different projects race on the same repository).
#    Fix for rot: the mc_rtc fork includes <sch-core/S_Object.h>, <sch-core/STP_BV.h>...,
#    a flat header layout that current sch-core (master and v1.4.5) no longer
#    installs (upstream mc_rtc now includes <sch/S_Object/S_Object.h>). sch-core
#    is built first and flat compatibility links are added in include/sch-core/.
#    mc_joystick_plugin: with parallel jobs, ament's "uninstall" target runs
#    before install_manifest.txt exists on the first install and prints a CMake
#    error; it has not stopped the build so far, but the build is retried once
#    as a safety net in case it does.
ENV ROS_PARALLEL_JOBS="-j${BUILD_JOBS} -l${BUILD_JOBS}" \
    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
RUN . /home/mcrtc/.mc-rtc-venv/bin/activate \
    && cd /home/mcrtc/safe-rl-qp-mc-rtc-superbuild \
    && cmake --preset release-notests \
        -DBUILD_PARALLEL_JOBS=${BUILD_JOBS} -DPYTHON_BINDING=OFF \
        -DSUPERBUILD_OVERRIDE_SHELL=bash \
    && cmake --build --preset release-notests --target sch-core \
    && mkdir -p /home/mcrtc/workspace/install/include/sch-core \
    && find /home/mcrtc/workspace/install/include/sch -name '*.h*' \
         -exec ln -sf {} /home/mcrtc/workspace/install/include/sch-core/ \; \
    && cmake --build --preset release-notests --target mc_rtc
RUN . /home/mcrtc/.mc-rtc-venv/bin/activate \
    && cd /home/mcrtc/safe-rl-qp-mc-rtc-superbuild \
    && { cmake --build --preset release-notests \
         || { echo "[build] retrying once (install/uninstall race in mc_joystick_plugin)"; \
              cmake --build --preset release-notests; }; } \
    && sudo rm -rf /var/lib/apt/lists/* \
    && rm -rf /home/mcrtc/.cache/ccache /home/mcrtc/workspace/build/projects/*/CMakeFiles

# mc_rtc configuration from the README ("Running a controller")
RUN mkdir -p /home/mcrtc/.config/mc_rtc \
    && printf 'MainRobot: H1\nEnabled: RLController\nTimestep: 0.0025\nLogPolicy: threaded\n' \
        > /home/mcrtc/.config/mc_rtc/mc_rtc.yaml

# Drop the build-time sudo rights: the demo runs as an unprivileged user.
USER root
RUN rm -f /etc/sudoers.d/mcrtc-build
USER mcrtc
COPY --chown=mcrtc:mcrtc docker ${SB}/docker
WORKDIR /home/mcrtc/workspace/devel/rl_controller/policy

CMD ["bash", "/home/mcrtc/safe-rl-qp-mc-rtc-superbuild/docker/run_demo.sh"]
