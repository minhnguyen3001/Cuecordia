"""Reading the answer to a clarification question."""
import math

import pytest

from cuecordia_ai.dialogue import resolve_answer
from cuecordia_ai.fusion import fuse
from cuecordia_ai.scenario import load_scenarios, observe
from cuecordia_ai.types import EXECUTE, GestureObservation, HeadPoseObservation, IntentEstimate


def _asked(scenario_id, locs, cfg) -> IntentEstimate:
    sc = next(s for s in load_scenarios() if s['id'] == scenario_id)
    sp, ge, hp, human, robot = observe(sc, locs, cfg)
    return fuse(sp, ge, hp, locs, human, robot, cfg)


@pytest.mark.parametrize('answer, target', [
    ('east table', 'table_right'),            # one of the offered options
    ('The west table, please', 'table_left'),
    ('no, the kitchen', 'kitchen'),           # a named place beats the "no" in front of it
])
def test_naming_a_place_goes_there(answer, target, locs, cfg):
    heard = resolve_answer(answer, _asked('speech_gesture_conflict', locs, cfg), locs, cfg)
    assert (heard.action, heard.target, heard.confidence) == ('go_to', target, 1.0)


def test_yes_confirms_a_single_proposal(locs, cfg):
    asked = _asked('pointing_only', locs, cfg)        # "Do you want me to go to the west table?" [west table, no]
    assert resolve_answer('Yes', asked, locs, cfg).target == 'table_left'
    assert resolve_answer('yes please', asked, locs, cfg).target == 'table_left'


def test_yes_cannot_choose_between_two_places(locs, cfg):
    heard = resolve_answer('yes', _asked('speech_gesture_conflict', locs, cfg), locs, cfg)
    assert heard.action == 'unknown'


@pytest.mark.parametrize('answer', ['no', 'No thanks', 'never mind', 'something else', 'cancel'])
def test_declining_drops_the_question(answer, locs, cfg):
    assert resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg) is None


def test_action_options_and_stop(locs, cfg):
    asked = IntentEstimate('come_here', options=['come to you', 'move backward'])
    assert resolve_answer('come to you', asked, locs, cfg).action == 'come_here'
    assert resolve_answer('move backward', asked, locs, cfg).action == 'move_backward'
    assert resolve_answer('no, stop!', asked, locs, cfg).action == 'stop'


def test_the_answer_is_enough_for_the_robot_to_act(locs, cfg):
    asked = _asked('nearest_table_no_gesture', locs, cfg)
    heard = resolve_answer(asked.options[0], asked, locs, cfg)
    sc = next(s for s in load_scenarios() if s['id'] == 'nearest_table_no_gesture')
    *_, human, robot = observe(sc, locs, cfg)
    est = fuse(heard, GestureObservation(), HeadPoseObservation(), locs, human, robot, cfg)
    assert (est.decision, est.target) == (EXECUTE, 'table_left')
    assert est.goal and all(math.isfinite(v) for v in est.goal)


def test_gibberish_is_not_an_answer(locs, cfg):
    assert resolve_answer('purple monkey', _asked('pointing_only', locs, cfg), locs, cfg).action == 'unknown'


@pytest.mark.parametrize('answer', [
    "don't go to the west table", 'not the west table', 'no, not the office', 'not home', "don't come here",
    "don't go back", 'no kitchen',                       # a "no" without punctuation is not a correction
])
def test_a_negated_place_or_action_is_asked_again(answer, locs, cfg):
    assert resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg).action == 'unknown'


@pytest.mark.parametrize('answer', ["that's not right", 'not correct', 'not okay', "I'm not sure", "no idea"])
def test_a_negated_yes_declines(answer, locs, cfg):
    assert resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg) is None


@pytest.mark.parametrize('answer', ['the right table', 'the right one', 'right', 'sure, the other one',
                                    'right, the other table', 'yes the left one'])
def test_only_a_short_affirmation_is_a_yes(answer, locs, cfg):
    heard = resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg)
    assert heard is not None and heard.action == 'unknown'


@pytest.mark.parametrize('answer', ['yes', 'Yes please', 'okay, thanks', 'sure', 'yep, go ahead'])
def test_short_affirmations_confirm(answer, locs, cfg):
    assert resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg).target == 'table_left'


@pytest.mark.parametrize('answer', ['i said the east table not the west table', 'the living room or the kitchen',
                                    'east table, west table'])
def test_two_places_are_asked_again(answer, locs, cfg):
    assert resolve_answer(answer, _asked('speech_gesture_conflict', locs, cfg), locs, cfg).action == 'unknown'


def test_one_place_named_twice_is_one_place(locs, cfg):
    heard = resolve_answer('the kitchen table, the kitchen table', _asked('pointing_only', locs, cfg), locs, cfg)
    assert (heard.action, heard.target) == ('go_to', 'kitchen_table')


@pytest.mark.parametrize('answer', ['No. The kitchen', 'nope, the kitchen'])
def test_a_punctuated_no_corrects(answer, locs, cfg):
    assert resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg).target == 'kitchen'


@pytest.mark.parametrize('answer', ['no, thanks', 'no, never mind'])
def test_a_punctuated_no_without_a_place_declines(answer, locs, cfg):
    assert resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg) is None


@pytest.mark.parametrize('answer', ["no, don't go", 'stop, not the kitchen', "don't stop"])
def test_stop_always_stops_and_negation_never_moves(answer, locs, cfg):
    heard = resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg)
    assert heard is None or heard.action in ('stop', 'unknown')
    if 'stop' in answer:
        assert heard.action == 'stop'


def test_a_fuzzy_place_keeps_the_parsers_lower_confidence(locs, cfg):
    heard = resolve_answer('the kitchn', _asked('pointing_only', locs, cfg), locs, cfg)
    assert heard.target == 'kitchen' and heard.confidence == pytest.approx(cfg['speech']['fuzzy_penalty'])


def test_go_ahead_confirms_the_proposal_instead_of_driving_forward(locs, cfg):
    asked = _asked('pointing_only', locs, cfg)
    assert resolve_answer('go ahead', asked, locs, cfg).target == 'table_left'
    assert resolve_answer('go ahead please', asked, locs, cfg).target == 'table_left'


@pytest.mark.parametrize('answer', ['no, go ahead', 'no, yes', 'nope. okay'])
def test_a_no_followed_by_a_yes_settles_nothing(answer, locs, cfg):
    heard = resolve_answer(answer, _asked('pointing_only', locs, cfg), locs, cfg)
    assert heard is None or heard.action == 'unknown'


def test_a_table_and_its_own_room_answer_for_one_place(locs, cfg):
    heard = resolve_answer('the east table in the living room', _asked('speech_gesture_conflict', locs, cfg), locs, cfg)
    assert (heard.action, heard.target) == ('go_to', 'table_right')
