"""Read the answer to a clarification question.

The result is an ordinary speech observation, so the answer goes through the same fusion as any command.
When in doubt the answer settles nothing (action 'unknown') and the question is asked again; it never moves the robot.
"""
import re
from typing import Dict, Optional

from cuecordia_ai.fusion import ACTION_TEXT
from cuecordia_ai.speech import NEGATION, normalize, parse
from cuecordia_ai.types import IntentEstimate, SpeechObservation
from cuecordia_ai.world import Location

YES = {'yes', 'yeah', 'yep', 'yup', 'ok', 'okay', 'sure', 'correct'}
FILLER = {'please', 'thanks', 'thank', 'you', 'go', 'ahead', 'do', 'it', "that's", "it's", 'is', 'that', 'fine'}
NO = {'no', 'nope', 'nah', 'cancel', 'nothing', 'neither', 'never'}
DECLINE_OPTIONS = ('no', 'something else')
CORRECTION = re.compile(r"\s*(no|nope|nah)\s*[,.;:!?\-–—]+", re.IGNORECASE)     # "no, the kitchen"


def _command(text: str, action: str, target: str = '') -> SpeechObservation:
    return SpeechObservation(True, text, action, target, '', 1.0)


def _places(said: str, locs: Dict[str, Location]) -> set:
    """Every place named in the text; a longer alias hides the shorter ones inside it ("kitchen table")."""
    aliases = {a: loc.key for loc in locs.values() for a in loc.aliases}
    found = set()
    for alias in sorted(aliases, key=len, reverse=True):
        pattern = rf'\b{re.escape(alias)}\b'
        if re.search(pattern, said):
            found.add(aliases[alias])
            said = re.sub(pattern, ' ', said)
    # as in speech.parse: a room that holds another named place only says where that place is
    return found - {locs[k].room for k in found if locs[k].category != 'room'}


def resolve_answer(text: str, asked: IntentEstimate, locs: Dict[str, Location],
                   cfg: dict) -> Optional[SpeechObservation]:
    """The command the answer means; None if it declines; action 'unknown' if it settles nothing."""
    action_by_text = {v: k for k, v in ACTION_TEXT.items()}
    if parse(text, locs, cfg).action == 'stop':
        return _command(text, 'stop')

    def mentions(t: str) -> bool:
        """Names a place or an action, negated or not."""
        s = normalize(t)
        return bool(_places(s, locs)) or s in action_by_text or parse(NEGATION.sub(' ', s), locs, cfg).action != 'unknown'

    correction = CORRECTION.match(text)
    if correction:
        if not mentions(text[correction.end():]):
            return None                                  # "no, thanks"
        text = text[correction.end():]
    said = normalize(text)
    words = set(said.split())
    unsure = SpeechObservation(bool(said), text)

    if NEGATION.search(said) or words & NO or said in DECLINE_OPTIONS:
        return unsure if mentions(text) else None       # "not the kitchen" asks again; "no" declines
    if len(_places(said, locs)) > 1:
        return unsure                                    # "the east table, not the west table"

    # "yes" only means something when it is the whole answer and exactly one thing was proposed
    # "go ahead" confirms here; the parser alone would read it as "move forward"
    if (words & YES or {'go', 'ahead'} <= words) and words <= YES | FILLER:
        if correction:
            return unsure                                # "no, go ahead" says both
        proposals = [o for o in asked.options if o not in DECLINE_OPTIONS]
        by_label = {loc.label: key for key, loc in locs.items()}
        if len(proposals) == 1 and proposals[0] in by_label:
            return _command(text, 'go_to', by_label[proposals[0]])
        if len(proposals) == 1 and proposals[0] in action_by_text:
            return _command(text, action_by_text[proposals[0]])
        return unsure
    if said in action_by_text:
        return _command(text, action_by_text[said])
    heard = parse(text, locs, cfg)
    if heard.action != 'unknown' and (heard.target in locs or heard.action != 'go_to'):
        return heard                                     # the parser's confidence: 1.0 for an exact name, less if fuzzy
    return unsure
