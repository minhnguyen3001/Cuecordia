# Experiments

All numbers below come from real runs of this repository's code. Raw records:
`experiments/results/navigation/*.json`, `experiments/results/fusion/results.json` and `experiments/results/rl/`.
Nothing here is real-world robot performance, and no real people took part.

- [N1: Nav2 destination tours](#n1-nav2-destination-tours)
- [F1: fusion study](#f1-fusion-study-phase-4)
- [R1: reinforcement learning for local navigation](#r1-reinforcement-learning-for-local-navigation-phase-5)
- [M1: free-form sentences with a small language model](#m1-free-form-sentences-with-a-small-language-model)
- [M2: asking when a place is only mentioned](#m2-asking-when-a-place-is-only-mentioned)

## N1: Nav2 destination tours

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

### Repeated tours (Phase 7)

5 tours per condition, each in a fresh simulator with a different seeded goal order, always starting at the dock and
ending there. `scripts/nav_trials.py --tours 5`; records in `experiments/results/navigation/trials/`.
Here *reached* also requires the true position to be within 0.5 m of the goal.

| Known map + AMCL | Reached | Per-tour mean (95% t interval) | Near-collisions | Recoveries | Mean time (s) | Median path ratio |
|---|---|---|---|---|---|---|
| Pedestrians give way | 45/45 | 100% | 0/45 | 11 | 28.2 | 1.63 |
| Pedestrians don't give way | 23/45 | 51% (7–95%) | 13/45 | 255 | 26.8 | 1.53 |

Time and path are for reached goals only.

- **The two conditions differ a lot, but the non-yielding figure is very uncertain.** Per tour it ranged from 1 to 9
  of 9 places. Tours are the independent unit (a robot that gets pinned fails the following goals too), so five is few.
- **No failure in 45 goals does not mean the failure rate is zero.** With five tours there is no useful interval for it.
- **Nav2 said "succeeded" twice when it was wrong** (25 reported, 23 true): one goal ended 0.53 m away, and one 3.35 m
  away after localisation had drifted. The largest localisation error in these tours was 7.0 m.
- Other work (tests, headless browser checks, model measurements) ran on the same laptop during some tours. The
  simulator uses its own clock, but a loaded machine may still have affected the results.

### Rerun with a 1 s server timeout

Nav2 had aborted a goal in one end-to-end run because its planner did not acknowledge a request within the default
20 ms. `default_server_timeout` is now 1000 ms, and the 10 tours were run again with the same goal orders
(`scripts/nav_trials.py --tours 5 --dir trials_1s`). The table above is the first run, at 20 ms.

| | People give way: 20 ms → 1 s | People do not give way: 20 ms → 1 s |
|---|---|---|
| Reached | 45/45 → 45/45 | 23/45 → 25/45 |
| Per-tour mean (95% t interval) | 100% → 100% | 51% (7–95%) → 56% (10–100%) |
| Near-collisions | 0 → 0 | 13 → 11 |
| Recoveries | 11 → 19 | 255 → 301 |
| Mean time, reached goals (s) | 28.2 → 29.6 | 26.8 → 28.0 |
| Nav2 said "succeeded" wrongly | 0 → 0 | 2 → 3 |

![Places reached in each tour, first run and rerun](../experiments/results/navigation/trials.png)

- **No difference that five tours can show.** The change is not shown to help or harm these tours.
- **The same goal order gives very different results** when people do not give way (seed 1: 1 place, then 8). The spread
  comes from the run itself, not from the order, so single tours of this condition say very little.
- The rerun's logs hold no acknowledgement timeout. The first run's logs were overwritten, so how often it happened
  there is unknown.
- Tests, another study and a code review ran on the same laptop during parts of the rerun.

### What "pinned" is (non-yielding pedestrians)

The pedestrians were changed after this analysis (D34); the tours with the new ones are in the next subsection.

3 known-map tours with `yield_to_robot:=false`, in the goal orders of seeds 0, 4 and 3, with the Fast DDS profile,
recording at 5 Hz the true robot pose, AMCL, both pedestrians' poses, `/cmd_vel`, odometry, the nearest LiDAR return
and the global costmap cost under the robot. Places reached: 9/9, 9/9, 7/9 (25/27). Records were kept outside
`experiments/results/` and are not in the repository.

**One push, in seed 3's kitchen-table goal, caused both misses.**
- The robot was crossing the corridor along pedestrian 1's line (true y 0.31, pedestrian y 0.32) and met it head on.
  The collision monitor's approach check set `/cmd_vel` to zero for 5.2 s (its "approach" and "continue" log
  lines); the nearest LiDAR return was 0.17–0.19 m, inside the 0.20 m footprint, so any motion counts as a collision.
- The box kept its commanded 0.5 m/s and pushed the stopped robot 2.26 m backwards in 5.2 s (true x 1.67 → −0.59)
  while odometry read 0 m/s. The robot's wheels did not turn, so odometry did not see the motion, and AMCL (which
  updates only after 0.25 m of odometry motion) stayed put: localisation error rose from 0.03 m to 2.19 m.
- The error stayed at 2.0–3.1 m for about 42 s until AMCL re-converged by the west wall. In that time the planner
  planned from the wrong pose ("Failed to create plan" from a believed (0.30, −0.69) and (−1.27, 0.18)) and both goals
  failed. The following five goals succeeded.
- The earlier failures fit this pattern: in the 1 s rerun's failed goals the localisation error was 1.9–8.9 m, and
  in seed 0 the planner failed from believed poses next to the kitchen counter, where the robot was not.

**So "pinned" is mostly not a robot held in place, but a robot pushed while it is (correctly) stopped, then lost.**
The costmap did not trap it: the global cost under the true pose was 0–58 (of 100) during the push.

**The pedestrian simulation does things a person would not.**
- A VelocityControl box imposes its velocity regardless of contact, so it can shove a 5 kg robot at full walking
  speed for 2 m.
- The driver only controls position along its axis. After contact (seed 3) the box turned to 0.44 rad, walked off
  diagonally, then stood still at (−1.04, −0.05) for the rest of the tour while still being sent −0.5 m/s. In seed 4,
  after a light touch at walking speed (yaw then 0.005 rad), its yaw grew about 9 s later to 0.175 rad near its west end and it drifted to y 0.84, after
  which it walked along the north wall through both doorways. There the robot's footprint and the box overlapped by up
  to 0.27 m in x-y without either being pushed; height was not recorded, so why is unknown.
- The corridor goal (0, 0) puts the 0.20 m robot 0.05 m inside pedestrian 1's sweep (box y 0.15–0.45).

No fix was made: the push comes from the simulated pedestrian, and the robot-side change that would stop it (letting
the robot move while a person is inside its footprint) relaxes the collision check. Three tours cannot rate how often
this happens; one push in 27 goals here, more in the earlier tours.

### Tours after the pedestrian change

The pedestrians now hold their line and heading, and one that does not give way turns back on touching the robot
instead of pushing on (D34). Pedestrian 1's line moved from y 0.30 to 0.55, off the corridor goal. Known map:
`scripts/nav_trials.py --tours 5 --dir trials_ped`, same goal orders as above. SLAM: 5 tours in the default order,
`trials_ped/slam_tour1.json` to `5.json`.

| | Reached | Per-tour mean (95% t interval) | Near-collisions | Recoveries | Mean time (s) | Median path ratio |
|---|---|---|---|---|---|---|
| Known map, people give way | 45/45 | 100% | 0/45 | 20 | 27.1 | 1.56 |
| Known map, people don't give way | 43/45 | 96% (88–100%) | 8/45 | 56 | 28.1 | 1.56 |
| SLAM, people give way | 45/45 | 100% | 1/45 | 52 | 32.1 | 1.43 |

- **These are not comparable with the tables above as a measure of the robot.** The test world changed. Since those
  runs the robot's side also gained the Fast DDS profile and the command watchdog (and, against the oldest SLAM tours,
  the planner fix). Nav2's own settings are otherwise the same.
- **Non-yielding people still come very close** (8 goals, minimum range 0.180–0.209 m) but no longer move the robot:
  the largest localisation error in these tours was 0.29 m, and Nav2 never reported success falsely.
- **The 2 misses are alike** (seeds 1 and 4, kitchen table): the robot stayed in the corridor just southwest of the
  kitchen door, where NavFn repeatedly failed to create a plan and the controller made no progress, with localisation
  good (0.04 and 0.11 m). The cause is below.
- The command watchdog did not fire in any of the 15 tours, and no tour hung (the earlier hang is too rare for this to
  show it is gone).

### Why the 2 kitchen-table goals failed

**The robot and a non-yielding pedestrian locked each other at the kitchen door** (x 2.5–3.5).

- A robot waiting just southwest of the door, near pedestrian 1's line, caught the pedestrian between itself and the
  line end at x = 4. It touched the robot, turned back, reached the end and returned, sweeping the doorway every few
  seconds for as long as the robot stayed. Replaying the walking rule offline with the robot parked at (2.4, 0.35)
  keeps the pedestrian in x 2.83–4.02 for 120 s. The same happens on the old line (y 0.30, offline only), so moving
  the line was not the cause; the turn-back rule was.
- Three simulator replays of the failing goal orders with nothing changed: the trap formed in two (one goal failed at
  120 s, one took 107 s) and not in the third (45 s).
- In one trapped costmap snapshot, cells NavFn treats as walls closed the way to the goal: the pedestrian's current
  box, plus marks where it had been 1–2 s earlier. How much the old marks matter was not isolated.
- Localisation was not the cause (median error 0.10 m in the failed replay).

The replay scripts and recordings were temporary and are not in the repository.

**Change (D35):** a pedestrian that does not give way now stands 5 s at each end of its line. In the offline replay
the doorway is then clear for about 5 s of each cycle. Give-way pedestrians behave as before. The table above was
run **without** this pause.

The 5 non-yielding tours rerun with the pause (`scripts/nav_trials.py --tours 5 --conditions non_yielding --dir
trials_pause`, same goal orders):

| Non-yielding | Reached | Near-collisions | Recoveries | Mean time (s) | Median path ratio | Kitchen-table goal, seeds 0–4 (s) |
|---|---|---|---|---|---|---|
| Without the pause (`trials_ped`) | 43/45 | 8/45 | 56 | 28.1 | 1.56 | 45, 73 (miss), 34, 117, 120 (miss) |
| With the pause (`trials_pause`) | 45/45 | 2/45 | 25 | 28.1 | 1.57 | 36, 37, 26, 36, 41 |

- **The pedestrian is easier now, so this is not an improvement of the robot.** The robot's software did not change.
- Five tours cannot show that the trap is gone: it formed only some of the time.
- **One goal nearly timed out** (seed 0, kitchen table to meeting table: 118.5 s of 120, 13 recoveries), with the robot
  slow to leave the kitchen. It was also slow without the pause (65 s, 7 recoveries). The cause was not investigated.
- The command watchdog did not fire in these 5 tours.

### Single tours (Phase 2, fixed order)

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
   Cause found and fixed later (see below).

### SLAM: the planner trapped by a half-built map (fixed)

**Cause.** Far from the robot, the SLAM map is free cells speckled with single unknown cells (rays are
sparse at range). NavFn treats unknown as cost 253 and free as 50, so the potential field gets a spike at
each speck. NavFn finds a potential, then follows its gradient back to the robot; near a speck the trace
can step back and forth between two points that differ by rounding, which its exact-equality
oscillation check misses. It runs out of steps ("path too long" in NavFn's debug log) and the planner
reports "Failed to create a plan from potential when a legal potential was found". While the robot does
not move, the map does not change and every replan fails the same way.

**Evidence.** A Python port of Jazzy NavFn, replayed on recorded `/global_costmap/costmap_raw` frames,
reproduced Nav2's own search step counts on 50 of 82 logged plans (the rest were probably planned on a
slightly different frame). Planning from the robot to all 9 goals on 61 frames: 3 of 549 plans failed
this way. With the unknown specks set to free, all 3 succeeded; with every unknown cell free, 549/549.

**Fix.** With `slam:=true`, `nav.launch.py` sets the global costmap's `track_unknown_space` to false, so
unknown counts as free for planning. The known-map (AMCL) mode is unchanged. Swapping in Smac 2D
instead was tried and was worse: 31/45, two tours lost all goals after the robot stopped in an inflated
cell ("Start occupied", which NavFn tolerates).

| SLAM, default goal order, yielding pedestrians | Reached | Tours with the NavFn failure | Its count | Near-collisions | Recoveries | Mean time (s) | Median path ratio |
|---|---|---|---|---|---|---|---|
| Before (5 tours) | 42/45 | 5/5 | 34 | 0/45 | 70 | 31.9 | 1.48 |
| After (4 complete tours) | 36/36 | 0/4 | 0 | 1/36 | 22 | 34.0 | 1.46 |

- Before: 2 of the 3 misses were this failure (kitchen, living room); the third was the controller
  making no progress (meeting table). A further 3-goal run, made to record costmap frames, had no failure.
- A 5th tour after the fix reached 8/8 places and then stopped answering on the way home: Nav2 logged
  nothing more and the tour's cancel was never answered, so it has no record. It counts as a miss,
  44/45 in all, and the NavFn failure did not occur in it either. Cause found later (next subsection):
  a Fast DDS deadlock, not the planner.
- The near-collision was 0.200 m (threshold 0.21 m). Five tours cannot tell whether planning through
  unknown as free makes these more likely.
- 4 of the 5 tours before had NavFn debug logging on; the tours after did not. Records are not kept in
  `experiments/results/`.

### SLAM: the Nav2 process froze (Fast DDS deadlock, fixed)

**Symptom.** In the hung tour every Nav2 server (one process) went silent at once, while Gazebo, SLAM Toolbox and
the tour's clock kept running; SLAM kept optimising for 20 more minutes, so the robot was still moving.

**Reproduced.** 12 more SLAM tours with a watchdog (no Nav2 log line for 150 s, then a dump): 9 complete tours
(79/81 goals; the 2 misses were 120 s timeouts at the meeting table, with the cancel answered), and the 10th hung
on its 5th goal. In the hang: `/clock` was publishing, `ros2 node list` showed no Nav2 node, and `/odom` still
read 0.20 rad/s about 4 minutes after the last Nav2 output (Gazebo's diff drive keeps the last command).

**Cause.** gdb on the Nav2 process: 10 threads waited in Fast DDS `SendBuffersManager::get_buffer` (pool
empty), one of them a timer thread sending an ACKNACK while holding a reader's lock; 6 executor threads and
the shared-memory receive thread waited for that same reader lock while holding send buffers (e.g. bond
heartbeats delivering to a reader in the same process). Lock-order deadlock in Fast DDS 2.14.7. By default
the pool is a fixed 6 buffers (`SendBuffersManager(6, false)`, read with gdb).

**Fix.** `config/fastdds.xml` sets `send_buffers/dynamic` true, so an empty pool grows instead of
waiting (gdb: `SendBuffersManager(6, true)`). `nav.launch.py` points `FASTRTPS_DEFAULT_PROFILES_FILE` at it
unless already set. 2 SLAM tours with the fix: 18/18, no hang. The hang is rare (2 of the 26 SLAM runs
logged while debugging N1; one of those 26 was a 3-goal run), so 2 clean tours cannot show the fix works. The
evidence is the backtrace and the changed constructor argument. The known-map mode uses the same launch
and Fast DDS, so it was probably exposed too; no hang has been logged there.

**Watchdog (D33).** Whatever freezes next, the robot should stop. Nav2's process was frozen with `SIGSTOP` while
driving: with the watchdog, odometry read 0 m/s 1 s later and stayed there; with the watchdog killed, 0.248 m/s and
0.313 rad/s for the whole 10 s watched (one run each). It did not fire in one end-to-end run or one 9-place tour.

### Limitations

- SLAM has few tours: the two single runs above, then 5 before and 5 after the fix, all in one goal order. Known-map conditions have 5 tours each: goal order is shuffled, but the spawn point and the
  pedestrians' paths are not varied.
- Pedestrians are boxes on fixed lines that either stop for the robot or turn back on touching it (then pausing at line ends); both are easier
  than real crowds.
- Collision is a LiDAR-distance proxy.
- Software rendering on an M2 (Docker, no GPU); the simulation runs at about real-time speed (96–100%).

## F1: Fusion study (Phase 4)

Two questions: **does combining signals beat a single one** (RQ1), and **does asking prevent wrong moves** (RQ2)?

**Answers, on synthetic scenes.**
- **RQ1: yes.** Speech plus pointing picks the intended place in 68% of scenes, speech alone in 52% and pointing
  alone in 33%. Part of that gain is simply having evidence more often, but not all: where speech *and* pointing
  both say something about the place, the pair scores 88% against 78% for speech alone. Gaze adds little.
- **RQ2: yes, at a price.** Moving on every best guess would send the robot to the wrong place in 20.5% of scenes. Moving
  only on a clear winner cuts that to 1.9%, but correct immediate moves fall from 68% to 42% and the robot asks
  in 44% of scenes.

**Setup.** `cuecordia_ai/dataset.py` samples "go somewhere" scenes: an intended place (one of 9), where the person
and robot stand, and what the sensors report, produced by the real speech parser and the gesture and head-pose
estimators from synthetic landmarks. 10 seeds, each with 4,000 training and 2,000 test scenes. Values are means
over seeds with 95% confidence intervals (Student t). No threshold, weight or noise setting was changed after
seeing results. The equal-risk comparison, the speech-and-pointing subset and the paired differences beyond accuracy
between models were added after a first look, to test whether the first reading held.

**The assumptions are invented, not measured from people**, and every number depends on them. The main ones:
there are words in 93% of scenes, a point in 62% and a visible face in 70% (every scene has speech or
pointing); 8% of utterances and 8% of points are aimed at another place; aim error
has a standard deviation of 3 to 20 degrees; 55% of visible faces look toward the target. The full list is
`ASSUMPTIONS` in `dataset.py`, copied into `results.json`.

**Models.**
- A, B, C, D: the robot's own likelihoods and weighting, using speech only, pointing only, speech + pointing,
  and all three.
- E, F: logistic regression and a small neural net (two layers of 32) over the same per-place likelihoods and
  confidences. Each place is scored with the same weights, so they cannot memorise which place is popular.
- **Full policy:** D plus the robot's extra rules (ask when words and pointing disagree; confirm a point without words).

So that models are comparable, A to F share one decision rule: move if the best place has probability ≥ 0.70 and
leads by ≥ 0.30, otherwise ask. "No evidence" means neither speech nor pointing said anything about the place.

**Reproduce.**
```bash
.venv/bin/python experiments/fusion_study.py      # about a minute; rewrites experiments/results/fusion/
```

### All scenes (% of scenes)

| Model | Right place | Wrong move if it never asks | Wrong move | Correct move | Asks | No evidence | Calibration error |
|---|---|---|---|---|---|---|---|
| A speech only | 51.7 ± 0.9 | 14.7 | 2.1 ± 0.2 | 31.4 | 32.9 | 33.6 | 14.7 |
| B pointing only | 33.3 ± 0.6 | 28.5 | 0.3 ± 0.1 | 3.0 | 58.5 | 38.2 | 17.0 |
| C speech + pointing | 67.7 ± 0.7 | 21.2 | 1.9 ± 0.3 | 41.9 | 45.1 | 11.2 | 12.6 |
| D all three, rules | 68.3 ± 0.7 | 20.5 | 1.9 ± 0.3 | 42.5 | 44.5 | 11.2 | 13.0 |
| E logistic regression | 68.3 ± 0.8 | 20.5 | 4.9 ± 0.3 | 56.4 | 27.6 | 11.2 | 4.3 |
| F small neural net | 68.4 ± 0.7 | 20.4 | 5.9 ± 0.5 | 58.4 | 24.6 | 11.2 | 5.1 |
| Full policy | – | – | 1.6 ± 0.3 | 40.9 | 52.6 | 4.8 | – |

"Right place" counts the top choice (a k-way tie counts 1/k). Calibration error (ECE) is the average gap between
stated confidence and how often the model was right, over scenes with evidence; lower is better.

Paired differences over the same test scenes (percentage points):
speech + pointing − speech only **+16.0 ± 0.4**; adding gaze (D − C) **+0.65 ± 0.24**;
E − D accuracy +0.01 ± 0.15; full policy − D: wrong moves −0.24 ± 0.06, questions +8.1 ± 0.3.

### Rules versus learned models

![Reliability diagram: the rule-based curve lies well above the diagonal; the two learned models stay near it](../experiments/results/fusion/reliability.png)

The rules are **under-confident**: when they say about 55%, they are right 81% of the time. The learned models are
better calibrated, so with the same 0.70 threshold they move more (56 to 58% correct against 42%) and are wrong
more often (4.9 to 5.9% against 1.9%). That is a different operating point, not clearly a better model.
Comparing at the same share of wrong moves (act on the most confident scenes until the budget is spent):

| Correct moves, % of scenes | A | B | C | D rules | E logistic | F neural net |
|---|---|---|---|---|---|---|
| with 2% wrong moves | 31.0 | 10.1 | 42.9 | 43.5 | 45.3 | 46.3 |
| with 5% wrong moves | 48.2 | 15.6 | 55.8 | 56.1 | 56.5 | 57.0 |

Against the rules, E gains +1.9 ± 1.2 and F +2.8 ± 1.2 points at 2% risk; at 5% risk, +0.4 ± 0.5 and +1.0 ± 0.7.
Small gains, and these models were trained on exactly the kind of scenes they were tested on. Scenes with the same
confidence count at their average (a threshold cannot pick the right one out of a tie); this was corrected after
review and changes no number above.

### When a signal misleads (about 1 scene in 10)

| | Wrong move (% of those scenes), shared 0.70 rule | Same, at D's overall share of wrong moves |
|---|---|---|
| D, never asking | 64.1 | – |
| D, clear-winner rule | 17.6 ± 2.8 | 17.6 ± 2.8 |
| Full policy | 15.3 ± 2.5 | – |
| E logistic regression | 37.9 ± 3.1 | 18.0 ± 3.1 |
| F small neural net | 40.4 ± 3.0 | 18.0 ± 3.1 |

- Asking helps far less here than overall. About half of the full policy's wrong moves (0.85 of 1.6 points of all
  scenes) happen with no usable pointing, so nothing can contradict the words.
- With the shared 0.70 rule the learned models make more than twice as many wrong moves on misleading scenes, but
  that is their different operating point (they move more everywhere), not a sign that they trust signals more.
  *Added after an independent review:* with each model's threshold set so that its overall share of wrong moves
  equals D's on the same seed (right column), E and F are within half a point of D (+0.44 ± 0.35 points each).
  This column barely separates models: nearly all wrong moves happen on misleading scenes, so equal overall risk
  means almost the same number there. On this evidence neither the rules nor the learned models are safer when a
  signal misleads.
- The robot's extra rules prevent a few wrong moves (−0.24 points) for many more questions (+8.1 points). Most of
  those extra questions replace "no evidence": a confirmation instead of a shrug.

### Limitations
- Synthetic data with invented error rates; the numbers say how the logic behaves under these assumptions, not how
  well it would understand people.
- One house with 9 places, walls ignored, one instruction at a time, destination instructions only
  (no stop, come here or step commands).
- Answers to the robot's questions are not simulated, so we do not know how often a question ends in the right place.
- Learned models get training scenes from the same generator as the test scenes, the best case for them.
  No hyperparameter search.

## R1: Reinforcement learning for local navigation (Phase 5)

**Question (RQ3):** does a learned policy move among walking people better than simple hand-written ones?

**Answer, in this small 2D world: no.** A tuned "gap follower" collided less than the learned policy (PPO) in all four
test conditions and reached the goal more often in three of them (in the fourth the two cannot be told apart).
PPO reached the goal more often than the second baseline, a dynamic window, but did not collide less.

**World** (`reinforcement_learning/nav_env.py`). An 8 × 6 m room with 2 to 5 boxes. The robot has Cuecordia's size
(0.2 m radius, up to 0.5 m/s forward) and must reach a goal at least 3 m away within 40 s. People walk back and forth
at 0.3 to 0.6 m/s; one who "gives way" stops while the robot is close in front. It is kinematic: no Gazebo, no wheel
slip, no sensor noise. A collision is true contact.

**Drivers.** All see the same things: 36 range readings around the robot (10° apart, up to 5 m), the goal's distance
and bearing, and the robot's own speed.
- *Stand still:* never moves; shows how often people walk into the robot.
- *Gap follower:* heads for the free direction closest to the goal and slows as the way ahead closes.
- *Dynamic window:* tries 120 speed and turn-rate pairs against the scanned points and takes the best safe arc.
- *PPO* (Stable-Baselines3, two layers of 128, 8 parallel worlds, CPU): also sees the previous scan. Reward: progress
  toward the goal, a small cost per step and for coming within 0.2 m of anything, +10 for arriving, −10 for a collision.

The two baselines treat the latest scan as standing still: they do not predict where people are going.

**How settings were chosen.** Test episodes were never used to choose anything.
- Baselines: 64 settings each on 300 validation episodes (`tune_baselines.py`, `baseline_tuning.json`). A first,
  narrower search had left the gap follower under-tuned (about 80% success instead of 88%).
- PPO, first try: 5 training seeds of 8 million steps. Success in training stopped improving after about 1 million.
  It was behind the gap follower (`first_round.json`).
- PPO, one bounded round of changes: a larger collision penalty (30), four scans of history, or both; 3 seeds of
  4 million steps each. The larger penalty scored best on 1,000 validation episodes (`selection.json`: 85.1% success
  against 83.0% for the first try) and got 2 more seeds. We stopped there.
- Because the first try had already been seen on its test episodes, the table below uses 1,000 **new** ones.

**Reproduce** (the evaluation takes minutes; training one 8-million-step seed took about half an hour on an M2).
```bash
uv pip install -r reinforcement_learning/requirements.txt
.venv/bin/python -m pytest reinforcement_learning
.venv/bin/python reinforcement_learning/train.py --seed 0                                    # first try, seeds 0-4
.venv/bin/python reinforcement_learning/train.py --variant penalty --seed 0 --steps 4000000  # chosen, seeds 0-4
.venv/bin/python reinforcement_learning/evaluate.py
```
Trained models are not in the repository; the recorded learning curves and results are. The variant choice
(`evaluate.py --select`) also needs seeds 0 to 2 of `history` and `both`.

### Results (1,000 test episodes per condition; % reached / collided / ran out of time)

| Driver | No people | Everyone gives way | Half give way | Nobody gives way |
|---|---|---|---|---|
| Stand still | 0 / 0 / 100 | 0 / 0 / 100 | 0 / 6 / 94 | 0 / 12 / 88 |
| **Gap follower** | 99.0 / 0.1 / 0.9 | 93.6 / 1.0 / 5.4 | 85.5 / 12.2 / 2.3 | 78.2 / 21.2 / 0.6 |
| Dynamic window | 86.2 / 0.0 / 13.8 | 80.6 / 0.1 / 19.3 | 72.3 / 12.5 / 15.2 | 65.7 / 22.6 / 11.7 |
| PPO, first try | 97.9 / 1.9 / 0.2 | 92.3 / 7.6 / 0.2 | 82.4 / 17.4 / 0.1 | 73.1 / 26.7 / 0.1 |
| PPO, chosen | 98.1 / 1.6 / 0.3 | 93.0 / 6.8 / 0.1 | 83.0 / 16.9 / 0.1 | 74.8 / 25.1 / 0.1 |

Conditions with people have 2 to 4 of them. PPO values are means over 5 training seeds; the spread between seeds
(95% interval) is up to ±1.7 points. Successful runs took 9 to 11 s for every driver.

Chosen PPO minus each baseline, same episodes, percentage points with 95% intervals over episodes:

| | No people | Everyone gives way | Half give way | Nobody gives way |
|---|---|---|---|---|
| Reached, vs gap follower | −0.9 ± 0.7 | −0.6 ± 1.5 | −2.5 ± 2.1 | −3.4 ± 2.4 |
| Collided, vs gap follower | +1.5 ± 0.5 | +5.8 ± 1.1 | +4.7 ± 2.0 | +3.9 ± 2.4 |
| Reached, vs dynamic window | +11.9 ± 2.1 | +12.4 ± 2.3 | +10.7 ± 2.6 | +9.1 ± 2.9 |
| Collided, vs dynamic window | +1.6 ± 0.4 | +6.7 ± 1.0 | +4.4 ± 2.0 | +2.5 ± 2.7 |

### Observations
1. **PPO almost never gives up; the baselines sometimes do.** That is why it beats the dynamic window on success
   while colliding more.
2. **The validation gain mostly did not carry over.** The chosen variant led the first try by 2.1 points of success
   on validation and by 0.6 on the matching test condition.
3. **The hand-written driver stays.** Nav2 drives the robot; no learned policy is on its path.

### Why PPO collides more (half give way, test episodes)

PPO is the chosen variant, 5 models × 1,000 episodes; the gap follower 1,000 episodes. Counts, not shares
(`reinforcement_learning/collisions.py`, `--brake` for the second run).

| | PPO, 5,000 episodes | Gap follower, 1,000 |
|---|---|---|
| Collisions | 844 | 122 |
| … with a box or wall | 102 | 4 |
| … with a person standing still because they gave way | 98 | 4 |
| … with a walking person | 644 | 114 |
| Person collisions where the robot drove in (> 0.15 m/s toward them) | 314 of 742 | 3 of 118 |
| Person collisions where the robot was not closing in (≤ 0.05 m/s) | 281 of 742 | 99 of 118 |
| Mean speed when something is < 0.3 m away in the front half | 0.46 m/s (above 0.4 in 90% of steps) | 0.18 m/s (36%) |

**PPO does not slow down near things.** Almost every gap-follower collision is a person walking into it. PPO
also drives into people and boxes at nearly full speed, mostly 30° to 90° off its heading. It is not a
sensing problem: before a person collision, the person had been in the scan for a median of 18 steps (3.6 s)
without a break, on a median of 5 rays. In 200 of the 844 collisions (boxes, walls, people who had stopped to give way)
nothing was moving, so predicting motion would not have helped. We did not test whether a different observation
would help; four scans of history did not help in the variant round.

**Check: add the gap follower's own slowdown to PPO at evaluation time, no retraining.** PPO's forward speed is
capped where the ±40° ahead is closer than 0.6 m, and it stops below 0.25 m (the validated gap-follower settings, nothing
tuned on these episodes). Over the same 5,000 episodes, success went from 4,151 to 4,290 and collisions from 844 to 685;
timeouts went from 5 to 25. Collisions fell for each of the 5 models. Against the gap follower, success went from
−2.5 ± 2.1 to +0.3 ± 2.0 points and collisions from +4.7 ± 2.0 to +1.5 ± 1.9. Robot-driven person collisions fell from
314 to 56, box collisions from 100 to 47. People walking into the slower robot rose from 281 to 482. On the
validation episodes (5 models × 1,000) the result is similar: collisions went from 738 to 622 and from +4.4 ± 1.8 to +2.0 ± 1.8 points
against the gap follower. So most of the gap comes from speed near obstacles. The rest (1.5 of 4.7 points on test,
2.0 of 4.4 on validation) is unexplained.

Slowing down everywhere is not the fix: with forward speed capped at 0.3 m/s, PPO collided in 1,006 of 5,000
episodes and the gap follower in 182 of 1,000, because people walk into a slow robot more often. A hard stop
whenever anything in the front half is within 0.3 m cut PPO's collisions to 652 of 5,000, but timeouts rose to 388
and success fell to 3,960.

### Limitations
- One small world, kinematic, with people on straight lines. Nothing here was tried in Gazebo.
- One algorithm and network size, no systematic hyperparameter search. A better learned policy may well exist; this
  says what this effort produced. Why PPO collides more was only analysed with half the people giving way (above).
- A person is only 0.4 m wide and rays are 10° apart, so beyond about 2.3 m a person can fall between two rays.
- The goal distance is capped at 8 m in what the drivers see (the room's diagonal is 10 m).
- The paired intervals cover which episodes were drawn, not retraining; the spread between seeds is given above.
- Baselines were tuned on the "half give way" mix only.

## M1: Free-form sentences with a small language model

The word-list figures here were measured before the rule in [M2](#m2-asking-when-a-place-is-only-mentioned).

**Question.** The word lists only know set phrases. Can a free model running in the browser read ordinary speech,
without sending the robot somewhere it was not asked to go?

**Setup.** Three Qwen 3.5 models (Apache-2.0) through WebLLM 0.2.89 in headless Chrome with WebGPU on an Apple laptop,
temperature 0, answer forced into `{action, place}`. Typed text only: no speech recognition is involved.
`node --experimental-websocket experiments/llm/run_eval.mjs <model> <set>`, then
`node experiments/llm/pipeline.mjs <model> <set>`; sentences in `experiments/llm/cases.json`, replies in
`experiments/llm/results/`.

**Sentence sets.**
- *dev* (20): used to tune the instructions given to the model.
- *test* (63): meant to be held out, but a review found that some examples in the instructions reword its sentences.
  Treat its scores as optimistic.
- *blind* (100; 42 should not move the robot): written afterwards by a separate AI agent that read no project file,
  added unchanged before any model saw it. The instructions did not change after.

### The models alone, blind set

| Model | Download | Median time per sentence | Right | Proposed a movement when none was wanted |
|---|---|---|---|---|
| Qwen 3.5 0.8B | 0.45 GB | 1.7 s | 46/100 | 1/42 |
| Qwen 3.5 2B | 1.1 GB | 2.8 s | 84/100 | 3/42 |
| Qwen 3.5 4B | 2.4 GB | 6.2 s | 90/100 | 4/42 |

On the test set the same models got 38, 61 and 60 of 63.

### Together with the word lists, blind set

| How sentences are read | Right (2B / 4B) | Moved or asked to move when it should not |
|---|---|---|
| Word lists alone (the site without the model) | 52 / 52 | 13/42 |
| Word lists first, model only if they find nothing | 70 / 70 | 13 / 14 of 42 |
| **What the page does:** lists for stops and short commands, model for the rest | 80 / 80 | 6 / 7 of 42 |

### What it showed

- **The word lists take any place name as a request.** "We had the most amazing pasta in that kitchen last night"
  drives to the kitchen. They did this for 13 of the 42 sentences that should not move the robot. This is true of the
  ROS robot too, which uses the same parser.
- So the first design (lists first) gave the model no chance to object. The page now lets the lists decide only stops
  and commands no longer than its example sentences; longer ones are the model's to read. **This rule was chosen after
  seeing the blind results, so the last row above is not a blind measurement.** The length limit comes from the
  examples; it was not tuned on the sentences.
- Even so, 6 of 42 still move the robot without a question (2B). They are short remarks the lists misread, or longer
  ones where lists and model make the same mistake, such as a request addressed to another person by name.
- The robot uses **2B**: as the page combines them, 2B and 4B score the same, and 4B is more than twice as slow.

### Limitations

- All sentences and labels were written by AI models and not checked by native speakers or real users.
- Small sets; single run per model (temperature 0); timings from one laptop that was also doing other work.
- Not measured: spoken input, other computers or graphics cards, the download on a slow connection.

## M2: Asking when a place is only mentioned

**Question.** M1 found that the word lists drive to any place that is named. How often does that still happen if the
robot asks whenever a sentence holds more than the place, "go" words and politeness words?

**Setup.** `.venv/bin/python experiments/mention/study.py`: parser and fusion only, typed text, no gesture or gaze, no
AI model. Results in `experiments/mention/results.json`.

- *new* (35; 20 should not move the robot): written for this rule, before it existed, by the same AI that then wrote it.
  Not blind to the idea.
- *blind* (100; 42 should not move the robot): the M1 set, already seen.

| | new: before → after | blind: before → after |
|---|---|---|
| Drove when it should not | 17 → 0 of 20 | 13 → 1 of 42 |
| Asked about a sentence that was no request | 2 → 19 of 20 | 0 → 12 of 42 |
| Request driven without a question | 13 → 11 of 15 | 29 → 6 of 58 |
| Request answered with a question | 1 → 3 of 15 | 4 → 27 of 58 |

**What it showed.** Unwanted drives almost disappear, and chatty requests now cost one confirmation: "I think I left the
stove light on, can you pop into the kitchen and have a look?" is asked, not driven. Short commands like the examples on
the website still drive at once. A remark heard while the robot is driving stops it to ask (D21). A later review found remarks
that still drove ("on the kitchen table", "go eat in the kitchen"); words saying where something is now count only
with a "go" word, and the figures above are unchanged by that.

**Limitations.** All sentences were written by AI models. The politeness lists outside English were not checked by native
speakers. "Come here", "move forward" and "move back" are not covered: they name no place.

