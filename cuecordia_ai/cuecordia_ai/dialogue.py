"""Read the answer to a clarification question.

The result is an ordinary speech observation, so the answer goes through the same fusion as any command.
"""
from typing import Dict, Optional

from cuecordia_ai.fusion import ACTION_TEXT
from cuecordia_ai.speech import normalize, parse
from cuecordia_ai.types import IntentEstimate, SpeechObservation
from cuecordia_ai.world import Location

YES = {'yes', 'yeah', 'yep', 'ok', 'okay', 'sure', 'correct', 'right'}
NO = {'no', 'nope', 'cancel', 'nothing', 'never', 'neither'}
DECLINE_OPTIONS = ('no', 'something else')


def _command(text: str, action: str, target: str = '') -> SpeechObservation:
    return SpeechObservation(True, text, action, target, '', 1.0)


def resolve_answer(text: str, asked: IntentEstimate, locs: Dict[str, Location],
                   cfg: dict) -> Optional[SpeechObservation]:
    """The command the answer means; None if it declines; action 'unknown' if it settles nothing."""
    said = normalize(text)
    by_label = {loc.label: key for key, loc in locs.items()}
    action_by_text = {v: k for k, v in ACTION_TEXT.items()}

    def meaning(option: str) -> Optional[SpeechObservation]:
        if option in by_label:
            return _command(text, 'go_to', by_label[option])
        return _command(text, action_by_text[option]) if option in action_by_text else None

    heard = parse(text, locs, cfg)
    if heard.action == 'stop':
        return _command(text, 'stop')
    if said in action_by_text:
        return meaning(said)
    if heard.action != 'unknown' and (heard.target in locs or heard.action != 'go_to'):
        return _command(text, heard.action, heard.target)
    words = set(said.split())
    if words & NO or said in DECLINE_OPTIONS:
        return None
    # "yes" only means something when exactly one thing was proposed
    proposals = [o for o in asked.options if o not in DECLINE_OPTIONS]
    if words & YES and len(proposals) == 1 and meaning(proposals[0]):
        return meaning(proposals[0])
    return SpeechObservation(bool(said), text)
