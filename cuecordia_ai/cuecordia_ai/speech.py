"""Turn a transcript into a structured command (offline, grammar-based).

Works on typed text or any ASR transcript. The ASR's own confidence (if any) is multiplied by a
parse-quality factor: a fully resolved command keeps it, a vague or unparsed one is discounted.
"""
import difflib
import re
from typing import Dict, List, Optional, Tuple

from cuecordia_ai.types import SpeechObservation
from cuecordia_ai.world import Location

STOP = ['stop', 'halt', 'freeze', 'wait', 'hold on', "don't move", 'dont move', 'stay']
COME_HERE = ['come here', 'come to me', 'over here', 'come closer', 'here please']
COME_BACK = ['come back', 'go back', 'return', 'go home', 'back to base', 'back to the dock']
FORWARD = ['move forward', 'go forward', 'forward', 'go ahead', 'straight ahead']
BACKWARD = ['move backward', 'move backwards', 'go backward', 'go backwards', 'back up', 'reverse', 'backward', 'backwards']
GO_VERBS = ['go', 'move', 'head', 'drive', 'navigate', 'take me', 'bring me', 'show me', 'find', 'visit']
QUALIFIERS = {'nearest': ['nearest', 'closest', 'nearby'], 'left': ['left'], 'right': ['right'],
              'deictic': ['that', 'this', 'there', 'over there', 'yonder', 'those']}
CATEGORIES = {'table': ['table', 'tables', 'desk'], 'room': ['room', 'rooms']}
NEGATION = re.compile(r"\b(not|dont|never|cant|wont|avoid|except|anywhere but)\b|n't\b")   # also "don't", "isn't", ...


def normalize(text: str) -> str:
    text = text.lower().replace('’', "'")
    text = re.sub(r"[^a-z' ]+", ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _has(text: str, phrases: List[str]) -> bool:
    return any(re.search(rf'\b{re.escape(p)}\b', text) for p in phrases)


def _fuzzy_alias(text: str, aliases: Dict[str, str], ratio: float) -> Optional[str]:
    """Best location for a misspelt alias, comparing every word n-gram of the alias's length."""
    words, best, best_r = text.split(), None, ratio
    for alias, key in aliases.items():
        n = len(alias.split())
        for i in range(len(words) - n + 1):
            r = difflib.SequenceMatcher(None, ' '.join(words[i:i + n]), alias).ratio()
            if r >= best_r:
                best, best_r = key, r
    return best


def parse(text: str, locations: Dict[str, Location], cfg: dict, asr_confidence: float = 1.0) -> SpeechObservation:
    s = normalize(text)
    sc = cfg['speech']
    q = sc['quality']
    obs = SpeechObservation(available=bool(s), transcript=text)
    if not s:
        return obs

    def done(action: str, quality: float, target: str = '', qualifier: str = '') -> SpeechObservation:
        obs.action, obs.target, obs.qualifier = action, target, qualifier
        obs.confidence = round(max(0.0, min(1.0, asr_confidence * quality)), 4)
        return obs

    # Safety first: any stop word wins, even inside a longer sentence ("no, stop!").
    if _has(s, STOP):
        return done('stop', q['specific'])
    if NEGATION.search(s):                              # "don't go to the kitchen" is not a command to go there
        return done('unknown', q['unknown'])
    if _has(s, COME_HERE):
        return done('come_here', q['specific'])
    if _has(s, COME_BACK):
        return done('come_back', q['specific'], target='home')

    # Specific places: longest alias first so "kitchen table" beats "kitchen".
    aliases = {a: loc.key for loc in locations.values() for a in loc.aliases}
    for alias in sorted(aliases, key=len, reverse=True):
        if re.search(rf'\b{re.escape(alias)}\b', s):
            return done('go_to', q['specific'], target=aliases[alias])

    qualifier = next((name for name, words in QUALIFIERS.items() if _has(s, words)), '')
    category = next((name for name, words in CATEGORIES.items() if _has(s, words)), '')
    wants_to_go = _has(s, GO_VERBS)

    if category:
        quality = q['qualified'] if qualifier in ('nearest', 'left', 'right') else q['vague']
        return done('go_to', quality, target=category, qualifier=qualifier)
    if _has(s, FORWARD):
        return done('move_forward', q['specific'])
    if _has(s, BACKWARD):
        return done('move_backward', q['specific'])

    fuzzy = _fuzzy_alias(s, aliases, sc['fuzzy_ratio'])
    if fuzzy:
        return done('go_to', q['specific'] * sc['fuzzy_penalty'], target=fuzzy)
    if wants_to_go and qualifier == 'deictic':          # "go over there"
        return done('go_to', q['vague'], qualifier='deictic')
    return done('unknown', q['unknown'])
