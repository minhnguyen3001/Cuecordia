"""A place merely mentioned gets a question; a plain command still drives."""
import pytest

from cuecordia_ai import speech
from cuecordia_ai.fusion import fuse
from cuecordia_ai.types import CLARIFY, EXECUTE, GestureObservation, HeadPoseObservation, Pose2D
from cuecordia_ai.world import load_config, load_locations

LOCS, CFG = load_locations(), load_config()

PLAIN = [
    ('en', 'can you go to the kitchen?'), ('en', 'could you move to the east table?'),
    ('en', 'go to the kitchen'), ('en', 'Please head to the meeting room.'), ('en', 'the east table'),
    ('en', 'robot, could you move over to the west table now'), ('en', 'go home'), ('en', 'go to the kitchn'), ('en', 'go to the cofee table'),
    ('en', 'go to the table on the left'), ('en', 'yes, the kitchen'), ('vi', 'Bạn ơi, đi tới bếp giúp mình với'),
    ('vi', 'Đi đến nhà bếp'), ('vi', 'Dẫn tôi đến nhà bếp'), ('vi', 'Giúp tôi đi tới bếp'), ('zh', '带我去厨房'), ('zh', '帮我去厨房'), ('vi', 'Đi đến cái bàn gần nhất'), ('zh', '去厨房'), ('zh', '请去最近的桌子'),
    ('es', 'Ve a la cocina'), ('es', 'Ve a la mesa más cercana'), ('fr', 'Va à la cuisine'),
    ('fr', 'Va à la table la plus proche'), ('hi', 'रसोई में जाओ'), ('hi', 'सबसे पास वाली मेज़ पर जाओ'),
    ('ja', '台所に行って'), ('ja', '台所に行ってください'), ('ja', 'ロボット、キッチンへ行って'), ('ja', '一番近いテーブルに行って'),
    ('ko', '부엌으로 가'), ('ko', '부엌으로 가 주세요'), ('ko', '로봇아, 주방으로 가줘'), ('ko', '가장 가까운 테이블로 가'),
    ('ru', 'иди на кухню'), ('ru', 'пожалуйста, иди на кухню'), ('ru', 'робот, езжай в гостиную'),
    ('ru', 'иди к ближайшему столу'),
]
MENTIONS = [
    # asking about a place, with no word saying to go
    ('en', 'the kitchen?'), ('en', 'kitchen?'), ('fr', 'la cuisine ?'), ('zh', '厨房？'), ('vi', 'Nhà bếp?'),
    # saying where something is: a short answer to someone else, not a request
    ('en', 'on the kitchen table'), ('en', 'the robot in the kitchen'), ('en', 'next to the east table'),
    ('en', 'near my kitchen'), ('en', 'at the meeting room'), ('es', 'en la cocina'), ('fr', 'dans la cuisine'),
    ('hi', 'रसोई में'), ('zh', '厨房里'), ('vi', 'ở bếp'),
    # real words that merely look like a misspelt place word
    ('en', 'go eat in the kitchen'), ('en', 'go stable kitchen'),
    ('en', 'we ate in the kitchen yesterday'), ('en', 'kitchen smells great'), ('en', 'I might go home early'),
    ('en', 'Sam, can you go to the kitchen'), ('en', 'my laptop is on the east table'),
    # "I am going to the kitchen" is news about the speaker, not a request
    ('vi', 'Tôi đi vào bếp'), ('vi', 'Mình đi ra hành lang'), ('zh', '我去厨房'), ('zh', '我到会议室'),
    ('vi', 'Hôm qua tôi ăn ở nhà bếp'), ('zh', '我昨天在厨房吃饭'), ('es', 'Ayer comimos en la cocina'),
    ('fr', 'Hier nous avons mangé dans la cuisine'), ('hi', 'कल हमने रसोई में खाना खाया'),
    ('ja', '台所？'), ('ja', '台所で'), ('ja', '昨日台所でご飯を食べた'), ('ja', '私は台所に行く'), ('ja', '台所に行った'),
    ('ja', '台所に行きたい'),
    ('ko', '부엌?'), ('ko', '부엌에서'), ('ko', '어제 부엌에서 밥을 먹었어'), ('ko', '나는 부엌에 가'), ('ko', '부엌에 갔어'),
    ('ru', 'кухня?'), ('ru', 'на кухне'), ('ru', 'вчера мы ели на кухне'), ('ru', 'я иду на кухню'),
    ('ru', 'ты на кухне'),
    # found by review: a Korean or Japanese question reads like the command but for the question mark;
    # "I have to go", "should I go?"
    ('ko', '부엌에 가?'), ('ko', '부엌 가요?'), ('ko', '부엌에 가세요?'), ('ko', '집에 가?'), ('ko', '돌아가?'),
    ('ja', '台所に行ってくれる？'), ('ko', '부엌에 가야 해'), ('ko', '돌아와야 해'), ('ru', 'мне пойти на кухню?'),
]


def decide(text, lang='en'):
    said = speech.parse(text, LOCS, CFG, 1.0, lang)
    return said, fuse(said, GestureObservation(), HeadPoseObservation(), LOCS, Pose2D(-3.4, -1.5), Pose2D(-4.5, -2.5), CFG)


@pytest.mark.parametrize('lang,text', PLAIN)
def test_a_plain_command_is_not_a_mention(lang, text):
    assert not speech.parse(text, LOCS, CFG, 1.0, lang).mention


@pytest.mark.parametrize('lang,text', MENTIONS)
def test_a_mentioned_place_never_drives_by_itself(lang, text):
    said, est = decide(text, lang)
    assert said.mention and est.decision != EXECUTE


def test_the_robot_asks_about_the_place_it_heard():
    _, est = decide('we ate in the kitchen yesterday')
    assert (est.decision, est.target, est.question, est.options) == (
        CLARIFY, 'kitchen', 'Do you want me to go to the kitchen?', ['kitchen', 'no'])
    _, home = decide('I might go home early')
    assert (home.decision, home.options) == (CLARIFY, ['go back home', 'no'])


def test_stop_is_never_held_back():
    _, est = decide('whatever you do in the kitchen, stop')
    assert (est.decision, est.action) == (EXECUTE, 'stop')


ONE_PLACE = [
    ('go to the east table in the living room', 'table_right'),     # the room only says where the table is
    ('go to the coffee table in the living room', 'table_right'),
    ('go to the kitchen table in the kitchen', 'kitchen_table'),
]
TWO_PLACES = [
    ('en', 'go to the kitchen then the meeting room'), ('en', 'go to the corridor and the kitchen'),
    ('en', 'go to the coffee table in the kitchen'), ('es', 've a la cocina al pasillo'),
    ('en', 'go home through the corridor'), ('en', 'go back home from the kitchen'), ('zh', '去厨房和走廊'),
    ('ja', '台所と廊下に行って'), ('ko', '부엌이랑 복도로 가'), ('ru', 'иди на кухню и в коридор'),
]


@pytest.mark.parametrize('text,target', ONE_PLACE)
def test_a_table_and_its_own_room_are_one_destination(text, target):
    said, est = decide(text)
    assert (said.target, said.mention, est.decision) == (target, False, EXECUTE)


@pytest.mark.parametrize('lang,text', TWO_PLACES)
def test_two_destinations_are_asked_about(lang, text):
    said, est = decide(text, lang)
    assert said.mention and est.decision != EXECUTE


def test_the_robot_does_not_pick_one_of_two_places_for_you():
    _, est = decide('go to the kitchen then the meeting room')
    assert (est.decision, est.target, est.options) == (CLARIFY, '', [])
    assert est.question == 'I heard more than one place. Which one? Name just that one.'
