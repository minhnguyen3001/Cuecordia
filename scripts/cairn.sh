#!/usr/bin/env bash
# CAIRN dev helper: everything ROS/Gazebo runs inside the cairn:jazzy container (Ubuntu 24.04 + Jazzy + Harmonic).
#   scripts/cairn.sh image          build the Docker image
#   scripts/cairn.sh build          colcon build the workspace
#   scripts/cairn.sh test           colcon test (unit + headless simulation tests)
#   scripts/cairn.sh sim [args]     launch the headless simulation (ros2 launch cairn_simulation sim.launch.py args)
#   scripts/cairn.sh shell          interactive shell with the workspace sourced
#   scripts/cairn.sh view [args]    sim + Nav2 + RViz + Gazebo GUI in your browser: http://localhost:6080/vnc.html
#   scripts/cairn.sh tour [goals]   (second terminal, while `view` runs) drive to destinations, print metrics
#   scripts/cairn.sh attach         (second terminal, while `view` runs) shell inside the viewer container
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
  view)  shift
         TTY="-it --name cairn_view -p 127.0.0.1:6080:6080" run "start_viewer.sh && export DISPLAY=:1 && \
           (rviz2 -d ros2_ws/install/cairn_navigation/share/cairn_navigation/rviz/cairn.rviz --ros-args -p use_sim_time:=true >/tmp/rviz.log 2>&1 &) && \
           (xterm -geometry 90x20 -T 'Teleop: focus here, use i/j/k/l' -e ros2 run teleop_twist_keyboard teleop_twist_keyboard &) && \
           ros2 launch cairn_navigation nav.launch.py gui:=true $*" ;;
  tour)  shift; docker exec -it cairn_view bash -c "source /opt/ros/jazzy/setup.bash && source ros2_ws/install/setup.bash && \
           ros2 run cairn_navigation nav_tour ${*:+--goals $*}" ;;
  attach) docker exec -it cairn_view bash -c "source /opt/ros/jazzy/setup.bash; source ros2_ws/install/setup.bash; exec bash" ;;
  *) sed -n '2,11p' "$0"; exit 1 ;;
esac
