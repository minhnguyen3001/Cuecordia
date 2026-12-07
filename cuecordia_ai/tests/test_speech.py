import pytest

from cuecordia_ai.speech import parse

CASES = [
    # text, action, target, qualifier
    ('Go to the kitchen', 'go_to', 'kitchen', ''),
    ('please head to the KITCHEN TABLE!', 'go_to', 'kitchen_table', ''),      # longest alias wins
    ('take me to the conference room', 'go_to', 'meeting_room', ''),
    ('go to the nearest table', 'go_to', 'table', 'nearest'),
    ('move to the closest table', 'go_to', 'table', 'nearest'),
    ('go to the table on the left', 'go_to', 'table', 'left'),
    ('go to that table', 'go_to', 'table', 'deictic'),
    ('go over there', 'go_to', '', 'deictic'),
    ('Stop!', 'stop', '', ''),
    ('no no, stop going to the kitchen', 'stop', '', ''),                     # stop wins inside a sentence
    ('come here', 'come_here', '', ''),
    ('come back', 'come_back', 'home', ''),
    ('go home', 'come_back', 'home', ''),
    ('move forward', 'move_forward', '', ''),
    ('back up a bit', 'move_backward', '', ''),
    ('go to the kitchn', 'go_to', 'kitchen', ''),                              # typo -> fuzzy match
    ('make me a sandwich', 'unknown', '', ''),
    ("don't go to the kitchen", 'unknown', '', ''),                           # a negated command is not a command
    ('do not go to the west table', 'unknown', '', ''),
    ('never come here', 'unknown', '', ''),
    ("dont go back", 'unknown', '', ''),
    ("you can't move forward", 'unknown', '', ''),
    ("don't move", 'stop', '', ''),                                            # stop words still win
    ("don't go, stop", 'stop', '', ''),
]


@pytest.mark.parametrize('text,action,target,qualifier', CASES)
def test_parse(text, action, target, qualifier, locs, cfg):
    obs = parse(text, locs, cfg)
    assert (obs.action, obs.target, obs.qualifier) == (action, target, qualifier)
    assert obs.available and obs.transcript == text


def test_confidence_reflects_asr_and_parse_quality(locs, cfg):
    q = cfg['speech']['quality']
    assert parse('go to the kitchen', locs, cfg, 0.9).confidence == pytest.approx(0.9 * q['specific'])
    assert parse('go to the table', locs, cfg, 0.9).confidence == pytest.approx(0.9 * q['vague'])
    assert parse('go to the kitchn', locs, cfg, 1.0).confidence < parse('go to the kitchen', locs, cfg, 1.0).confidence
    assert parse('make me a sandwich', locs, cfg, 1.0).confidence == pytest.approx(q['unknown'])


def test_empty_input_is_a_missing_modality(locs, cfg):
    for text in ('', '   ', '?!'):
        obs = parse(text, locs, cfg)
        assert not obs.available and obs.confidence == 0


@pytest.mark.parametrize('text', ['avoid the kitchen', 'except the kitchen', 'anywhere but the kitchen',
                                  'cant go home', 'we wont go to the kitchen'])
def test_a_place_to_keep_away_from_is_not_a_destination(text, locs, cfg):
    assert parse(text, locs, cfg).action == 'unknown'
