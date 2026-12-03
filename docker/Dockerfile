# Cuecordia dev image: Ubuntu 24.04 (Noble) arm64/amd64 + ROS 2 Jazzy + Gazebo Harmonic + Nav2.
# ros:jazzy-ros-base is multi-arch, so this builds natively on Apple Silicon (no emulation).
FROM ros:jazzy-ros-base

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      ros-jazzy-ros-gz \
      ros-jazzy-gz-ros2-control \
      ros-jazzy-xacro \
      ros-jazzy-robot-state-publisher \
      ros-jazzy-navigation2 \
      ros-jazzy-nav2-bringup \
      ros-jazzy-slam-toolbox \
      ros-jazzy-launch-testing-ament-cmake \
      python3-pytest python3-numpy python3-colcon-common-extensions \
      mesa-utils libgl1-mesa-dri \
    && rm -rf /var/lib/apt/lists/*

# Browser viewer (scripts/cuecordia.sh view): VNC desktop served by noVNC on port 6080, RViz, keyboard teleop.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ros-jazzy-rviz2 ros-jazzy-nav2-rviz-plugins ros-jazzy-teleop-twist-keyboard \
      tigervnc-standalone-server novnc python3-websockify fluxbox xterm x11-utils \
    && rm -rf /var/lib/apt/lists/*
COPY start_viewer.sh /usr/local/bin/start_viewer.sh

# No GPU passthrough on macOS Docker: force Mesa software rendering for camera sensors.
ENV LIBGL_ALWAYS_SOFTWARE=1 \
    GZ_SIM_RESOURCE_PATH=/cuecordia/ros2_ws/install/share \
    ROS_DOMAIN_ID=42 \
    PYTHONPATH=/cuecordia/cuecordia_ai

WORKDIR /cuecordia
RUN echo 'source /opt/ros/jazzy/setup.bash' >> /root/.bashrc && \
    echo '[ -f /cuecordia/ros2_ws/install/setup.bash ] && source /cuecordia/ros2_ws/install/setup.bash' >> /root/.bashrc
CMD ["bash"]
