# Experiments

All numbers below come from real runs of this repository's code. Raw records:
`experiments/results/navigation/*.json` and `experiments/results/fusion/results.json`.
Nothing here is real-world robot performance, and no real people took part.

- [N1: Nav2 destination tour](#n1-nav2-destination-tour-phase-2)
- [F1: fusion study](#f1-fusion-study-phase-4)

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
| Full policy | – | – | 1.7 ± 0.3 | 40.9 | 52.6 | 4.8 | – |

"Right place" counts the top choice (a k-way tie counts 1/k). Calibration error (ECE) is the average gap between
stated confidence and how often the model was right, over scenes with evidence; lower is better.

Paired differences over the same test scenes (percentage points):
speech + pointing − speech only **+16.0 ± 0.4**; adding gaze (D − C) **+0.65 ± 0.24**;
E − D accuracy +0.01 ± 0.15; full policy − D: wrong moves −0.22 ± 0.05, questions +8.1 ± 0.3.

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
Small gains, and these models were trained on exactly the kind of scenes they were tested on.

### When a signal misleads (about 1 scene in 10)

| | Wrong move (% of those scenes) |
|---|---|
| D, never asking | 64.1 |
| D, clear-winner rule | 17.6 ± 2.8 |
| Full policy | 15.5 ± 2.5 |
| E logistic regression | 37.9 ± 3.1 |
| F small neural net | 40.4 ± 3.0 |

- Asking helps far less here than overall. About half of the full policy's wrong moves (0.85 of 1.7 points of all
  scenes) happen with no usable pointing, so nothing can contradict the words.
- The learned models, having learned that signals are usually right, act on a misleading one more than twice as often.
- The robot's extra rules prevent a few wrong moves (−0.22 points) for many more questions (+8.1 points). Most of
  those extra questions replace "no evidence": a confirmation instead of a shrug.

### Limitations
- Synthetic data with invented error rates; the numbers say how the logic behaves under these assumptions, not how
  well it would understand people.
- One house with 9 places, walls ignored, one instruction at a time, destination instructions only
  (no stop, come here or step commands).
- Answers to the robot's questions are not simulated, so we do not know how often a question ends in the right place.
- Learned models get training scenes from the same generator as the test scenes, the best case for them.
  No hyperparameter search.
