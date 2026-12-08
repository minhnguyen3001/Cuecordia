# Contributing

Setup is in [docs/installation.md](docs/installation.md); the design and its decisions are in
[docs/architecture.md](docs/architecture.md).

## Tests

```bash
.venv/bin/python -m pytest cuecordia_ai/tests reinforcement_learning
node --test web/tests/*.test.mjs
scripts/cuecordia.sh test   # ROS unit and headless simulation tests, in Docker
scripts/cuecordia.sh e2e    # instruct the simulated robot and check where it ends up
```

`reinforcement_learning` also needs `reinforcement_learning/requirements.txt`. `e2e` rewrites
`experiments/results/e2e/dialogue.json`; commit it only when you mean to record a new run.

## Rules that are easy to miss

- **The robot must not move when in doubt.** Negations, questions, "later" and unclear answers ask or do nothing.
  Stop words always stop. Add a test for every sentence that moved it and should not have.
- **The website has its own copy of the logic.** After changing `cuecordia_ai` logic, `config.json` or
  `languages.json`: make the same change in `web/js/cuecordia.js` if it is code, run
  `.venv/bin/python scripts/build_web_data.py`, then the web tests.
- **After a change to fusion behaviour**, rerun `experiments/fusion_study.py` and update the numbers in the README and
  [docs/experiments.md](docs/experiments.md).
- **Report measurements as measured**, including failures and how many runs they come from.
- Run one ROS container at a time: containers on one machine can hear each other.

## Words in other languages

The non-English lists in `cuecordia_ai/cuecordia_ai/languages.json` have not been checked by native speakers.
Corrections are welcome: give the sentence, what you meant, and what the robot did.
