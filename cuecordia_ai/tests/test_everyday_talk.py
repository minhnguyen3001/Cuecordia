"""Sentences found by an independent review that moved the robot, or failed to stop it."""
import pytest

from cuecordia_ai.speech import detect_language, parse


def read(text, lang, locs, cfg):
    return parse(text, locs, cfg, lang=detect_language(text, locs, lang))


BACK_TO_A_PLACE = [('en', 'go back to the kitchen'), ('vi', 'quay lại nhà bếp'), ('vi', 'về nhà bếp đi'),
                   ('es', 'vuelve a la cocina'), ('fr', 'retourne à la cuisine'), ('fr', 'rentre dans la cuisine'),
                   ('hi', 'रसोई में वापस जाओ'), ('zh', '返回厨房')]
NOT_A_REQUEST = [
    ('fr', 'la table est sale'), ('fr', 'la table est là-bas'), ('fr', 'la table est où ?'), ('fr', 'Ça va ?'),
    ('fr', 'on va où là'), ('fr', "la porte d'entrée est fermée"),
    ('vi', 'Tôi sẽ quay lại sau'), ('vi', 'lùi lịch họp lại'), ('vi', 'chúng ta bàn chuyện đó sau'),
    ('vi', 'nhà bếp ở đâu'), ('vi', 'bàn phía tây ở đâu'),
    ('es', 'vuelve a intentarlo'), ('es', '¿dónde está la cocina?'), ('es', '¿ve esa mesa?'),
    ('zh', '他回来了吗'), ('zh', '反过来'), ('zh', '转过来'), ('zh', '醒过来'), ('zh', '往后我们再说'), ('zh', '向前看'),
    ('zh', '厨房在哪里？'), ('zh', '桌面上有什么'), ('zh', '等会儿去厨房'), ('zh', '待会儿再去会议室'),
    ('hi', 'रसोई कहाँ है'), ('hi', 'चलो, उस बारे में बाद में बात करते हैं'),
    ('en', 'no need to visit the kitchen any more'), ('en', 'there is no need to go home'),
    ('en', 'you no longer have to come here'),
    ('en', 'where is the kitchen?'), ('en', 'is anyone in the kitchen?'), ('en', 'go to the kitchen later'),
]
STOPS = [
    ('es', 'no, para'), ('es', 'para, para'), ('es', '¡para ahí!'), ('es', 'para el robot'), ('es', 'basta'),
    ('es', 'alto ahí'), ('es', 'detenga'), ('es', 'quédate ahí'),
    ('fr', 'ça suffit'), ('fr', 'pause'), ('fr', 'une seconde'), ('fr', 'reste là'), ('fr', 'arrete'), ('fr', 'arrêtes'),
    ('vi', 'thôi'), ('vi', 'thôi đi'), ('vi', 'đợi tôi'), ('vi', 'chờ chút'), ('vi', 'ở yên đó'), ('vi', 'đứng đó'),
    ('vi', 'dung lai'),
    ('zh', '打住'), ('zh', '慢着'), ('zh', '够了'), ('zh', '住手'), ('zh', '别走了'),
    ('hi', 'बस'), ('hi', 'बस करो'), ('hi', 'रुकना'), ('hi', 'रुकिये'), ('hi', 'रोको'), ('hi', 'थम जाओ'), ('hi', 'एक मिनट'),
]


@pytest.mark.parametrize('lang,text', BACK_TO_A_PLACE)
def test_going_back_to_a_named_place_goes_there(lang, text, locs, cfg):
    got = read(text, lang, locs, cfg)
    assert (got.action, got.target) == ('go_to', 'kitchen'), text


@pytest.mark.parametrize('lang,text', NOT_A_REQUEST)
def test_talk_questions_and_later_do_not_move_the_robot(lang, text, locs, cfg):
    assert read(text, lang, locs, cfg).action == 'unknown', text


@pytest.mark.parametrize('lang,text', STOPS)
def test_everyday_ways_to_say_stop(lang, text, locs, cfg):
    assert read(text, lang, locs, cfg).action == 'stop', text


@pytest.mark.parametrize('text,target', [('पश्चिमी मेज पर जाओ', 'table_left'), ('खाने की मेज पर जाओ', 'kitchen_table')])
def test_hindi_with_or_without_the_nukta(text, target, locs, cfg):
    assert read(text, 'hi', locs, cfg).target == target


@pytest.mark.parametrize('lang,text,action', [
    ('en', 'go home', 'come_back'), ('es', 'vuelve', 'come_back'), ('es', 'vuelve a casa', 'come_back'),
    ('zh', '过来', 'come_here'), ('zh', '请你过来', 'come_here'), ('vi', 'đi đến cái bàn đó', 'go_to'),
    ('es', 've para la cocina', 'go_to'), ('zh', '往后退', 'move_backward'), ('zh', '向前走', 'move_forward')])
def test_the_ordinary_commands_still_work(lang, text, action, locs, cfg):
    assert read(text, lang, locs, cfg).action == action, text


@pytest.mark.parametrize('lang,text', [
    ('zh', '回家去厨房'), ('zh', '回家，去厨房'), ('vi', 'về nhà, vào bếp'), ('es', 'vuelve a casa, ve a la cocina'),
    ('es', 'regresa a casa, ve a la cocina'), ('hi', 'घर जाओ, रसोई में जाओ')])
def test_home_and_another_place_in_one_sentence_asks_which(lang, text, locs, cfg):
    got = read(text, lang, locs, cfg)
    assert (got.qualifier, got.target) == ('several', ''), text


@pytest.mark.parametrize('lang,text', [('zh', '回家'), ('zh', '回家吧'), ('vi', 'về nhà đi'), ('es', 'vuelve a casa'),
                                       ('es', 'regresa a casa'), ('hi', 'घर जाओ')])
def test_going_home_alone_still_goes_home_without_asking(lang, text, locs, cfg):
    got = read(text, lang, locs, cfg)
    assert (got.action, got.target, got.mention) == ('come_back', 'home', False), text
