#!/usr/bin/env bash
# Cuecordia dev helper: everything ROS/Gazebo runs inside the cuecordia:jazzy container (Ubuntu 24.04 + Jazzy + Harmonic).
#   scripts/cuecordia.sh image          build the Docker image
#   scripts/cuecordia.sh build          colcon build the workspace
#   scripts/cuecordia.sh test           colcon test (unit + headless simulation tests)
#   scripts/cuecordia.sh sim [args]     launch the headless simulation (ros2 launch cuecordia_simulation sim.launch.py args)
#   scripts/cuecordia.sh shell          interactive shell with the workspace sourced
#   scripts/cuecordia.sh view [args]    sim + Nav2 + RViz + Gazebo GUI in your browser: http://localhost:6080/vnc.html
#   scripts/cuecordia.sh tour [goals]   (second terminal, while `view` runs) drive to destinations, print metrics
#   scripts/cuecordia.sh attach         (second terminal, while `view` runs) shell inside the viewer container
#   scripts/cuecordia.sh e2e            full system headless: instruct, answer the question, check where it ends up
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE=cuecordia:jazzy
run() { docker run --rm ${TTY:-} -v "$ROOT":/cuecordia -w /cuecordia "$IMAGE" bash -c \
  "source /opt/ros/jazzy/setup.bash; [ -f ros2_ws/install/setup.bash ] && source ros2_ws/install/setup.bash; $1"; }
case "${1:-}" in
  image) docker build -t "$IMAGE" "$ROOT/docker" ;;
  build) run "cd ros2_ws && colcon build --symlink-install" ;;
  # a failed build must fail here: test-result alone reports success when nothing ran
  test)  run "cd ros2_ws && colcon build --symlink-install && source install/setup.bash || exit 1; colcon test --executor sequential --event-handlers console_direct+ ; colcon test-result --verbose" ;;   # sequential: packages share one ROS network and would hear each other
  sim)   shift; TTY=-it run "ros2 launch cuecordia_simulation sim.launch.py $*" ;;
  shell) TTY=-it run "bash" ;;
  view)  shift
         TTY="-it --name cuecordia_view -p 127.0.0.1:6080:6080" run "start_viewer.sh && export DISPLAY=:1 && \
           (rviz2 -d ros2_ws/install/cuecordia_navigation/share/cuecordia_navigation/rviz/cuecordia.rviz --ros-args -p use_sim_time:=true >/tmp/rviz.log 2>&1 &) && \
           (xterm -geometry 90x20 -T 'Teleop: focus here, use i/j/k/l' -e ros2 run teleop_twist_keyboard teleop_twist_keyboard &) && \
           ros2 launch cuecordia_navigation nav.launch.py gui:=true $*" ;;
  tour)  shift; docker exec -it cuecordia_view bash -c "source /opt/ros/jazzy/setup.bash && source ros2_ws/install/setup.bash && \
           ros2 run cuecordia_navigation nav_tour ${*:+--goals $*}" ;;
  attach) docker exec -it cuecordia_view bash -c "source /opt/ros/jazzy/setup.bash; source ros2_ws/install/setup.bash; exec bash" ;;
  e2e)   run "cd ros2_ws && colcon build --symlink-install && source install/setup.bash && cd .. && \
           (ros2 launch cuecordia_bringup cuecordia.launch.py >ros2_ws/log/e2e_system.log 2>&1 &) && python3 scripts/e2e_dialogue.py" ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
