#!/usr/bin/env bash
# Start a virtual desktop (:1) and serve it to the browser at http://localhost:6080/vnc.html.
# Local development only: no VNC password, and the port is published on 127.0.0.1 by scripts/cuecordia.sh.
set -e
Xvnc :1 -geometry 1600x900 -depth 24 -SecurityTypes None -localhost yes >/tmp/xvnc.log 2>&1 &
export DISPLAY=:1
for _ in $(seq 50); do xdpyinfo >/dev/null 2>&1 && break; sleep 0.1; done
# Window layout for a 1600x900 desktop: RViz left half, Gazebo top right, teleop bottom right.
mkdir -p ~/.fluxbox
echo "background: none" > ~/.fluxbox/overlay   # no wallpaper -> no fbsetbg warning window
cat > ~/.fluxbox/init <<'INIT'
session.styleOverlay: ~/.fluxbox/overlay
session.screen0.toolbar.visible: true
INIT
cat > ~/.fluxbox/apps <<'APPS'
[app] (name=rviz2)
  [Position] (UPPERLEFT) {0 0}
  [Dimensions] {800 870}
[end]
[app] (name=gz-sim-gui)
  [Position] (UPPERLEFT) {800 0}
  [Dimensions] {800 600}
[end]
[app] (name=xterm)
  [Position] (UPPERLEFT) {800 600}
  [Dimensions] {800 270}
[end]
APPS
fluxbox >/tmp/fluxbox.log 2>&1 &
(sleep 5; pkill -x xmessage) &   # fluxbox may still pop a wallpaper-setter notice; close it
websockify --web /usr/share/novnc 6080 localhost:5901 >/tmp/novnc.log 2>&1 &
echo "Viewer ready: open http://localhost:6080/vnc.html and click Connect"
