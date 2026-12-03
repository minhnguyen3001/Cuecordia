#!/usr/bin/env bash
# CAIRN dev helper: everything ROS/Gazebo runs inside the cairn:jazzy container (Ubuntu 24.04 + Jazzy + Harmonic).
#   scripts/cairn.sh image          build the Docker image
#   scripts/cairn.sh build          colcon build the workspace
#   scripts/cairn.sh test           colcon test (unit + headless simulation tests)
#   scripts/cairn.sh sim [args]     launch the headless simulation (ros2 launch cairn_simulation sim.launch.py args)
#   scripts/cairn.sh shell          interactive shell with the workspace sourced
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE=cairn:jazzy
run() { docker run --rm ${TTY:-} -v "$ROOT":/cairn -w /cairn "$IMAGE" bash -c \
  "source /opt/ros/jazzy/setup.bash; [ -f ros2_ws/install/setup.bash ] && source ros2_ws/install/setup.bash; $1"; }
case "${1:-}" in
  image) docker build -t "$IMAGE" "$ROOT/docker" ;;
  build) run "cd ros2_ws && colcon build --symlink-install" ;;
  test)  run "cd ros2_ws && colcon build --symlink-install && source install/setup.bash && colcon test --event-handlers console_direct+ ; colcon test-result --verbose" ;;
  sim)   shift; TTY=-it run "ros2 launch cairn_simulation sim.launch.py $*" ;;
  shell) TTY=-it run "bash" ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac
