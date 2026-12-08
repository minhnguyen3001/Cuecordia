"""Turn a transcript into a structured command (offline, grammar-based).

Works on typed text or any ASR transcript, in the languages listed in languages.json. The ASR's own confidence (if any) is multiplied by a
parse-quality factor: a fully resolved command keeps it, a vague or unparsed one is discounted.
"""
import difflib
import json
import pathlib
import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from cuecordia_ai.types import SpeechObservation
from cuecordia_ai.world import Location

# Command words per language (languages.json). English place names stay in locations.yaml.
LANGUAGES = json.loads(pathlib.Path(__file__).with_name('languages.json').read_text(encoding='utf-8'))
CATEGORIES = LANGUAGES['en']['categories']                # also used to build study scenes (dataset.py)
NEGATION = re.compile(r"\b(%s)\b|n't\b" % '|'.join(LANGUAGES['en']['negation']))     # also "don't", "isn't", ...
# matched as substrings with spaces dropped: Chinese and Japanese write no spaces, Korean glues particles and endings
# to words ("부엌으로") and is spaced loosely, so a short phrase can sit inside a longer word
SPACELESS = ('zh', 'ja', 'ko')


def normalize(text: str, lang: str = 'en') -> str:
    if lang == 'en':
        text = text.lower().replace('’', "'")
        text = re.sub(r"[^a-z' ]+", ' ', text)
    else:
        text = unicodedata.normalize('NFC', text).lower()
        # letters and combining marks only: Vietnamese, Hindi and Chinese need both, apostrophes split ("l'ouest")
        text = ''.join(c if unicodedata.category(c)[0] in 'LM' else ' ' for c in text)
        text = text.replace('\u093c', '').replace('ё', 'е')    # Hindi dot below, Russian ё: written or left out freely
    text = re.sub(r'\s+', ' ', text).strip()
    return text.replace(' ', '') if lang in SPACELESS else text


def _has(text: str, phrases: List[str], lang: str = 'en') -> bool:
    if lang == 'en':
        return any(re.search(rf'\b{re.escape(p)}\b', text) for p in phrases)
    if lang in SPACELESS:
        return any(normalize(p, lang) in text for p in phrases)
    padded = f' {text} '                              # \b is unreliable next to Hindi vowel signs
    return any(f' {normalize(p, lang)} ' in padded for p in phrases)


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


def _places_named(text: str, aliases: Dict[str, str], lang: str) -> List[str]:
    """Every place in the normalised text, longest name first; a longer name hides the ones inside it."""
    rest, found = text, []
    for alias in sorted(aliases, key=len, reverse=True):
        if _has(rest, [alias], lang):
            found.append(aliases[alias])
            rest = re.sub(r'\s+', ' ', rest.replace(normalize(alias, lang), ' ')).strip()
    return list(dict.fromkeys(found))


def _says_more(text: str, places: List[str], known: List[str], lang: str) -> bool:
    """Anything left once the place, the "go" words and the politeness are taken out of the normalised text.

    Place names go first, so that an ending cannot eat into one (Korean "방으로" inside "주방으로")."""
    rest = text if lang in SPACELESS else f' {text} '
    ordered = lambda ps: sorted({normalize(p, lang) for p in ps}, key=lambda p: (-len(p), p))
    for phrase in ordered(places) + ordered(known):
        if lang in SPACELESS:
            rest = rest.replace(phrase, '')
        else:
            while f' {phrase} ' in rest:
                rest = rest.replace(f' {phrase} ', ' ')
    return bool(rest.strip())


_VIETNAMESE = re.compile('[\u0103\u0111\u01a1\u01b0\u1ea0-\u1ef9]')      # letters Spanish, French and English never use


def blocks_action(text: str, lang: str = 'en') -> bool:
    """Says what not to do, asks a question, or means some other time."""
    s = normalize(text, lang)
    if NEGATION.search(s) if lang == 'en' else _has(s, LANGUAGES[lang]['negation'], lang):
        return True
    return ('\u00bf' in text and lang == 'es') or _has(s, LANGUAGES[lang]['not_a_request'], lang)


def detect_language(text: str, locations: Dict[str, Location], preferred: str = 'en') -> str:
    """Which language the words are in, so that nobody has to pick it before typing.

    Scripts settle Hindi, Korean, Japanese (by its kana: kanji alone reads as Chinese), Chinese, Russian and most
    Vietnamese. Otherwise the language whose listed words cover most of the
    sentence wins; a tie, or no known word at all, keeps `preferred`.
    """
    low = unicodedata.normalize('NFC', text).lower()
    if re.search('[\u0900-\u097f]', low):
        return 'hi'
    if re.search('[\u1100-\u11ff\u3130-\u318f\uac00-\ud7af]', low):
        return 'ko'
    if re.search('[\u3040-\u30ff]', low):
        return 'ja'
    if re.search('[\u4e00-\u9fff]', low):
        return 'zh'
    if re.search('[\u0400-\u04ff]', low):
        return 'ru'
    if _VIETNAMESE.search(low):
        return 'vi'

    def covered(lang: str) -> int:
        words = LANGUAGES[lang]
        phrases = [p for k, v in words.items() if isinstance(v, list) for p in v]
        phrases += [p for group in ('qualifiers', 'categories', 'places') for ps in words[group].values() for p in ps]
        if lang == 'en':
            phrases += [a for loc in locations.values() for a in loc.aliases]
        s = normalize(text, lang)
        return sum(len(p) for p in set(phrases) if _has(s, [p], lang))

    scores = {lang: covered(lang) for lang in ('en', 'vi', 'es', 'fr')}
    best = max(scores, key=scores.get)
    return preferred if scores.get(preferred, 0) == scores[best] else best


def parse(text: str, locations: Dict[str, Location], cfg: dict, asr_confidence: float = 1.0,
          lang: str = 'en') -> SpeechObservation:
    s = normalize(text, lang)
    words = LANGUAGES[lang]
    sc = cfg['speech']
    q = sc['quality']
    obs = SpeechObservation(available=bool(s), transcript=text)
    if not s:
        return obs

    def has(phrases: List[str]) -> bool:
        return _has(s, phrases, lang)

    def is_all(phrases: List[str]) -> bool:            # words that count only when they are the whole sentence
        return s in [normalize(p, lang) for p in phrases]

    unclear = False                 # a table beside a room that may not mean "the table in that room": ask

    def done(action: str, quality: float, target: str = '', qualifier: str = '') -> SpeechObservation:
        obs.action, obs.target, obs.qualifier = action, target, qualifier
        obs.confidence = round(max(0.0, min(1.0, asr_confidence * quality)), 4)
        if action in ('go_to', 'come_back'):
            # "go to the cofee table": in a command, a near-miss of a place word is that word, not extra talk
            # only when no place was spelt right, so that "go eat in the kitchen" does not lose "eat" to "east"
            names = {*aliases, *(w for a in aliases for w in a.split())}
            going = has(words['go_verbs'])
            misspelt = [w for w in s.split() if lang == 'en' and going and not place
                        and any(difflib.SequenceMatcher(None, w, n).ratio() >= sc['fuzzy_ratio'] for n in names)]
            known = [*words['go_verbs'], *words['come_back'], *words['come_back_alone'], *words['polite']['words'],
                     *(words['polite']['with_go'] if going else []),   # "on the kitchen table" alone only says where
                     *(p for group in ('qualifiers', 'categories') for ps in words[group].values() for p in ps),
                     *aliases, *misspelt]
            # "the kitchen?" asks; "can you go there?" requests. Japanese and Korean ask with the very words of the
            # command ("부엌에 가?", "are you going to the kitchen?"), so there the question mark alone asks.
            asks = ('?' in text or '？' in text) and (not going or lang in ('ja', 'ko'))
            obs.mention = len(places) > 1 or asks or unclear or _says_more(s, list(aliases), known, lang)     # one drive, one place
        return obs

    # Safety first: any stop word wins, even inside a longer sentence ("no, stop!"). "stop" counts in every language.
    if has(words['stop']) or is_all(words['stop_alone']) or re.search(r'(?<![a-z])stop(?![a-z])', text.lower()):
        return done('stop', q['specific'])
    # "don't go to the kitchen", "where is the kitchen?" and "go later" are not commands to go there now
    if blocks_action(text, lang):
        return done('unknown', q['unknown'])
    if has(words['come_here']) or is_all(words['come_here_alone']):
        return done('come_here', q['specific'])

    # Specific places: longest alias first so "kitchen table" beats "kitchen".
    if lang == 'en':
        aliases = {a: loc.key for loc in locations.values() for a in loc.aliases}
    else:
        aliases = {a: key for key, names in words['places'].items() for a in names if key in locations}
    named = _places_named(s, aliases, lang)
    # "the east table in the living room" is one destination: the room only says where the table is
    holding = {locations[k].room for k in named if locations[k].category != 'room'}
    places = [k for k in named if k not in holding]
    place = places[0] if places else ''
    if len(places) > 1:                 # one drive, one place: do not choose for the person
        return done('go_to', q['vague'], qualifier='several')
    # "the table in the kitchen" is the table there, not the room; with two to choose from, fusion asks which
    if place and locations[place].category != 'table' and has(words['categories']['table']):
        room = locations[place].room
        tables = [k for k, loc in locations.items() if loc.category == 'table' and loc.room == room]
        if len(tables) > 1:
            side = next((name for name in ('nearest', 'left', 'right') if has(words['qualifiers'][name])), '')
            return done('go_to', q['qualified' if side else 'vague'], target=f'table@{room}', qualifier=side)
        # no table there, or "the table then the kitchen" (elsewhere, linking words already count as extra talk)
        unclear = not tables or (lang == 'en' and has(['then', 'and']))
        place = tables[0] if tables else place
    # "go back to the kitchen" names where; "go back" and "go back to base" mean the dock
    if has(words['come_back']) or is_all(words['come_back_alone']):
        if place in ('', 'home'):
            return done('come_back', q['specific'], target='home')
    if place:
        return done('go_to', q['specific'], target=place)

    qualifier = next((name for name, w in words['qualifiers'].items() if has(w)), '')
    category = next((name for name, w in words['categories'].items() if has(w)), '')
    wants_to_go = has(words['go_verbs'])

    # outside English a bare "table" is too easily another word (Vietnamese "bàn" also means "discuss")
    if category and (lang == 'en' or wants_to_go or qualifier in ('nearest', 'left', 'right')):
        quality = q['qualified'] if qualifier in ('nearest', 'left', 'right') else q['vague']
        return done('go_to', quality, target=category, qualifier=qualifier)
    # "_alone" words also mean something else inside a sentence (Russian "назад" is also "ago")
    if has(words['forward']) or is_all(words.get('forward_alone', [])):
        return done('move_forward', q['specific'])
    if has(words['backward']) or is_all(words.get('backward_alone', [])):
        return done('move_backward', q['specific'])

    # shortcut: misspellings are forgiven in English only; the other lists need exact words
    fuzzy = _fuzzy_alias(s, aliases, sc['fuzzy_ratio']) if lang == 'en' else None
    if fuzzy:
        return done('go_to', q['specific'] * sc['fuzzy_penalty'], target=fuzzy)
    if wants_to_go and qualifier == 'deictic':          # "go over there"
        return done('go_to', q['vague'], qualifier='deictic')
    return done('unknown', q['unknown'])
