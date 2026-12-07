"""How often a sentence moves the robot without a question, with and without the "mention" rule (word lists only).

  .venv/bin/python experiments/mention/study.py
"""
import dataclasses
import json
import pathlib

from cuecordia_ai import speech
from cuecordia_ai.fusion import fuse
from cuecordia_ai.types import CLARIFY, EXECUTE, GestureObservation, HeadPoseObservation, Pose2D
from cuecordia_ai.world import load_config, load_locations

HERE = pathlib.Path(__file__).parent
LOCS, CFG = load_locations(), load_config()


def decide(text: str, rule: bool):
    said = speech.parse(text, LOCS, CFG, 1.0, speech.detect_language(text, LOCS, 'en'))
    if not rule:
        said = dataclasses.replace(said, mention=False)
    return fuse(said, GestureObservation(), HeadPoseObservation(), LOCS, Pose2D(-3.4, -1.5), Pose2D(-4.5, -2.5), CFG)


def tally(cases) -> dict:
    out = {}
    for name, rule in (('before', False), ('after', True)):
        rows = [(move, decide(text, rule)) for text, move in cases]
        drives = [(move, e.decision == EXECUTE and e.action != 'stop', e.decision == CLARIFY) for move, e in rows]
        out[name] = {
            'unwanted_drives': sum(d for move, d, _ in drives if not move),
            'unwanted_questions': sum(q for move, _, q in drives if not move),
            'should_not_move': sum(not move for move, _, _ in drives),
            'commands_driven': sum(d for move, d, _ in drives if move),
            'commands_asked': sum(q for move, _, q in drives if move),
            'commands': sum(move for move, _, _ in drives),
        }
    return out


def main() -> None:
    blind = json.loads((HERE.parent / 'llm' / 'cases.json').read_text())['blind']
    sets = {'new': [(c['text'], c['move']) for c in json.loads((HERE / 'cases.json').read_text())['new']],
            'blind (seen before)': [(c['text'], c['action'] not in ('none', 'stop')) for c in blind]}
    results = {name: tally(cases) for name, cases in sets.items()}
    (HERE / 'results.json').write_text(json.dumps(results, indent=1) + '\n')
    for name, r in results.items():
        print(name, json.dumps(r))
    for text, move in sets['new']:
        e = decide(text, True)
        if (e.decision == EXECUTE) != move:
            print(f'  new, {"should drive" if move else "should not drive"}: {text!r} -> {e.decision} {e.action} {e.target}')


if __name__ == '__main__':
    main()
