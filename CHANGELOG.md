# Changelog

No versions have been released yet; entries are by date. Details are in the git history,
[docs/architecture.md](docs/architecture.md) (decisions) and [docs/experiments.md](docs/experiments.md) (measurements).

## 2026-12-08

- A simulated pedestrian that does not step aside now pauses at each end of its walk. Without the pause, a robot
  waiting by the kitchen door could trap it there, and two navigation goals failed. The 5 affected tours were rerun.
- Simulated pedestrians hold their line and turn back on touching the robot instead of pushing it; navigation tours
  rerun (the new numbers are not comparable with the old as a measure of the robot).
- A watchdog stops the robot if its speed commands go silent for half a second.
- "The table in the kitchen" goes to the table, not the room; with two tables in a room, the robot asks which.
- Japanese, Korean and Russian commands (not checked by native speakers).
- SLAM mode: the planner no longer gets stuck on a half-built map.
- Nav2 could freeze with the robot still moving (a deadlock in Fast DDS); fixed with a Fast DDS setting.
- Answering a question with "no, the kitchen" asks again instead of driving.
- "Go home" plus another place in one sentence asks which, in Chinese, Vietnamese, Spanish and Hindi.
- Why the learned driver collides more: mostly it does not slow down near things (analysis, nothing retrained).
- CI runs the Python and ROS tests; a failed ROS build now fails the test command.

## 2026-12-07

- Fusion study of speech, pointing and gaze on synthetic scenes.
- Intent fusion and task manager ROS nodes with a one-command end-to-end check.
- Reinforcement-learning navigation in a 2D world; it did not beat the hand-written driver.
- Website: six languages, spoken or typed "yes"/"no", an optional in-browser language model.
- Safety: the robot asks when a place is only mentioned or two places are named, and ignores instructions while its
  own position is out of date.
- Repeated navigation trials; Nav2 waits 1 s instead of 20 ms for a server to answer.

## 2026-12-02

- First version: Docker environment, simulated robot and house, Nav2 and SLAM, perception and fusion library, ROS
  messages and scenario player, interactive website.
- Project renamed to Cuecordia.
