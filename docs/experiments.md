# Experiments

All numbers below come from real runs in this repository's simulation. Raw per-goal records:
`experiments/results/navigation/*.json`. Nothing here is real-world robot performance.

## N1: Nav2 destination tour (Phase 2)

**Setup.** `cuecordia_home` world, robot spawned in the lobby (−4.5, −2.5). `nav_tour` visits the
8 other destinations in `locations.yaml` and then returns home (9 goals, run sequentially, so each
start is the previous goal). Nav2 Jazzy defaults (MPPI controller, NavFn planner) with Cuecordia's
footprint/inflation (docs/architecture.md D9). Timeout 120 s (sim time) per goal.

**Measurement.** All metrics use Gazebo's ground-truth pose, not Nav2's own result (D7):
- *success*: Nav2 reports SUCCEEDED; final ground-truth error is reported alongside.
- *path ratio*: driven path length ÷ straight-line distance.
- *collision*: minimum LiDAR return < 0.21 m during the goal (LiDAR at the centre of a 0.20 m radius base).
  This is a proxy, not a contact sensor.

**Reproduce.**
```bash
scripts/cuecordia.sh shell
ros2 launch cuecordia_navigation nav.launch.py [slam:=true] [yield_to_robot:=false] &
ros2 run cuecordia_navigation nav_tour --out experiments/results/navigation/<name>.json [--slam --save-map <path>]
```

### Results

| Condition | Run | Success | Collisions | Mean time (s) | Mean path (m) | Path ratio | Recoveries | Min clearance (m) |
|---|---|---|---|---|---|---|---|---|
| Known map + AMCL, yielding pedestrians | `amcl_tour.json` | 9/9 | 0/9 | 34.7 | 8.0 | 1.63 | 8 | 0.32 |
| Known map + AMCL, yielding pedestrians | earlier run (log only) | 9/9 | 0/9 | 32.0 | 8.0 | 1.64 | 5 | 0.28 |
| SLAM Toolbox (mapping online), yielding pedestrians | `slam_tour.json` | 9/9 | 0/9 | 35.9 | 8.7 | 1.77 | 15 | 0.30 |
| SLAM Toolbox, yielding pedestrians | earlier run (log only) | 7/9 | 0/9 | – | – | – | 16 | 0.25 |
| Known map + AMCL, **non-yielding** pedestrians | `stress_tour.json` | 1/9 | 8/9 | 14.7 (successes only) | – | – | 103 | 0.12 |

Final ground-truth position error on successful goals: ≤ 0.29 m in every run (Nav2's xy goal tolerance is 0.25 m).
Without pedestrians (4-goal check during development): 4/4, 0 recoveries.

### SLAM map quality

`compare_maps experiments/results/navigation/slam_map.yaml --offset -4.5 -2.5` against the ground-truth map:

| Metric | Value | Meaning |
|---|---|---|
| precision | 0.989 | SLAM obstacle cells within 0.1 m of a real obstacle |
| boundary recall | 0.785 | real obstacle surfaces SLAM detected (furniture backs are never seen by the LiDAR) |
| free coverage | 0.878 | real free space SLAM marked free after one tour |

### Observations

1. **Nav2's success flag is not trustworthy on its own.** In an early run (before D8) Nav2 reported
   SUCCEEDED while the robot was 8.1 m from the goal: a pedestrian shoved the robot, wheel odometry
   missed it, and AMCL diverged (7.7 m localization error). Hence ground-truth evaluation.
2. **Non-yielding pedestrians trap the robot.** With `yield_to_robot:=false` the robot was pinned
   after the first goal (clearance stuck at the LiDAR minimum, 0.12 m) and 103 recovery behaviours
   never freed it, so all 8 remaining goals failed. Collisions here cascade, so 8/9 overstates
   the number of distinct incidents (about one). This is the baseline for RQ3 (RL local behaviour
   among dynamic obstacles).
3. **SLAM is less repeatable than the known map.** One SLAM run missed 2 goals (planning into
   unexplored space early, NavFn "Failed to create a plan from potential"); the next reached 9/9.

### Limitations

- n = 1–2 tours per condition, one fixed route and spawn; no confidence intervals yet.
  Phase 7 will add repeated trials with randomised starts and seeds.
- Pedestrians are boxes on fixed lines; yielding makes the benchmark easier than real crowds.
- Collision is a LiDAR-distance proxy.
- Software rendering on an M2 (Docker, no GPU); the simulation runs at about real-time speed (96–100%).
