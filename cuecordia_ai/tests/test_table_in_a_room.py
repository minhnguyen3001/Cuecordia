""""The table in the kitchen" is that table, not the middle of the kitchen."""
import math

import pytest

from cuecordia_ai.fusion import fuse
from cuecordia_ai.speech import parse
from cuecordia_ai.types import CLARIFY, EXECUTE, GestureObservation, HeadPoseObservation, Pose2D
from cuecordia_ai.world import load_config, load_locations, relative_bearing

LOCS, CFG = load_locations(), load_config()
HUMAN, ROBOT = Pose2D(-3.0, 0.8, math.pi / 2), Pose2D(-3.0, 1.5, 0.0)      # in front of the living room

ONE_TABLE = [
    ('en', 'go to the table in the kitchen', 'kitchen_table'), ('en', 'go to the desk in the office', 'meeting_table'),
    ('en', 'go back to the table in the kitchen', 'kitchen_table'),
    ('es', 've a la mesa de la sala de reuniones', 'meeting_table'), ('ja', '会議室のテーブルに行って', 'meeting_table'),
]
TWO_TABLES = [
    ('en', 'go to the table in the living room'), ('zh', '去客厅的桌子'), ('es', 've a la mesa del salón'),
    ('ja', 'リビングのテーブルに行って'),
]
NO_TABLE = [('en', 'go to the table in the corridor', 'corridor')]


def decide(sp, gesture=None):
    return fuse(sp, gesture or GestureObservation(), HeadPoseObservation(), LOCS, HUMAN, ROBOT, CFG)


@pytest.mark.parametrize('lang,text,table', ONE_TABLE)
def test_a_room_with_one_table_means_that_table(lang, text, table):
    sp = parse(text, LOCS, CFG, lang=lang)
    assert (sp.action, sp.target, sp.mention) == ('go_to', table, False), text


@pytest.mark.parametrize('lang,text', TWO_TABLES)
def test_a_room_with_two_tables_asks_which(lang, text):
    est = decide(parse(text, LOCS, CFG, lang=lang))
    assert est.decision == CLARIFY, text
    assert sorted(est.options) == ['east table', 'west table'], est.question


@pytest.mark.parametrize('lang,text,room', NO_TABLE)
def test_a_room_without_a_table_is_confirmed(lang, text, room):
    sp = parse(text, LOCS, CFG, lang=lang)
    assert (sp.target, sp.mention) == (room, True), text
    assert decide(sp).decision == CLARIFY


@pytest.mark.parametrize('side', ['left', 'right'])
def test_a_side_picks_among_that_rooms_tables(side):
    est = decide(parse(f'go to the {side} table in the living room', LOCS, CFG))
    want = next(k for k in ('table_left', 'table_right')
                if (relative_bearing(HUMAN, LOCS[k].point) > 0) == (side == 'left'))
    assert (est.decision, est.target) == (EXECUTE, want)


def test_pointing_at_another_rooms_table_does_not_drive_there():
    angle = relative_bearing(HUMAN, LOCS['kitchen_table'].point)
    pointing = GestureObservation(True, 'point_left' if angle > 0 else 'point_right', angle, 1.0)
    assert decide(parse('go to the table in the living room', LOCS, CFG), pointing).decision == CLARIFY


@pytest.mark.parametrize('text,target', [
    ('go to the kitchen', 'kitchen'), ('go to the kitchen table', 'kitchen_table'),
    ('go to the living room', 'living_room'), ('go to the living room by the east table', 'table_right')])
def test_other_place_names_are_unchanged(text, target):
    assert parse(text, LOCS, CFG).target == target


SEQUENCES = ['go to the table then the kitchen', 'go to the table and the kitchen', 'go to the kitchen then the table']


@pytest.mark.parametrize('text', SEQUENCES)
def test_a_table_and_a_room_one_after_the_other_is_confirmed(text):
    assert decide(parse(text, LOCS, CFG)).decision == CLARIFY
