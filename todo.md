# CAIRN TODO

## Done
- [x] Phase 0: machine/repo inspection, environment choice (Docker, D1), architecture, roadmap
- [x] Docker image `cairn:jazzy` (Jazzy, gz-sim 8.15, Nav2, SLAM Toolbox, RViz, noVNC viewer)
- [x] Phase 1: `cairn_description` robot, `cairn_simulation` world/bridge/pedestrians, headless sim launch test
- [x] Rename MIRA → CAIRN (name was taken)
- [x] Phase 2: `cairn_navigation`: Nav2 params, ground-truth map, AMCL + SLAM modes, `nav_tour` evaluator,
      `compare_maps`, nav launch test (lobby → kitchen on ground truth), results in docs/experiments.md
- [x] Ground-truth pose topic for evaluation; pedestrians closed-loop and yielding (D8)
- [x] Browser viewer `scripts/cairn.sh view` (+ `tour`, `attach`), verified with screenshots; docs/try_it_yourself.md

## Current: Phase 3, human perception
- [ ] `cairn_interfaces`: Speech/Gesture/HeadPose observations, IntentEstimate (see architecture §7)
- [ ] `cairn_ai/` ROS-free package (host venv via uv): speech command parser (typed text first; Vosk optional)
- [ ] Gesture: MediaPipe hand landmarks → rule classifier (point L/R, stop, come here, forward, backward); replay from landmark files
- [ ] Head pose: MediaPipe face landmarks + solvePnP → yaw/pitch with confidence; synthetic replay source
- [ ] Scenario player node: YAML scenario → timed observations on the three topics
- [ ] Unit tests on host + ROS wrapper tests in container

## Next phases
- [ ] Phase 4: synthetic multimodal dataset + validation; rule-based fusion; LogReg + MLP; models A–E; calibration
- [ ] Phase 5: Gymnasium nav env (dynamic obstacles, non-yielding case from N1), PPO (SB3) vs reactive baseline
- [ ] Phase 6: task manager + bringup: input → fusion → clarify/execute → Nav2 → feedback
- [ ] Phase 7: repeated randomised nav trials (CIs), figures, technical report, demo video

## Bugs / known issues
- Non-yielding pedestrians pin the robot; Nav2 recoveries don't free it (docs/experiments.md N1, obs. 2).
- SLAM mode: NavFn sometimes fails planning into unexplored space early in a run (1 of 2 runs missed 2 goals).
  Candidate fix: Smac 2D planner with allow_unknown, or explore first.
- gz prints harmless "gz_frame_id not defined in SDF" warnings.
- Once seen: the first `scripts/cairn.sh test` right after renaming failed all 3 builds; it did not reproduce on rerun (stale build dirs suspected).

## Blockers
- None.

## Deferred
- CONTRIBUTING.md, CHANGELOG.md (git history serves for now), GitHub Actions CI.
- GitHub repo is still named `MIRA`; renaming it (and the local folder) is the owner's call.
