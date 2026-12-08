"""Sentences found by an independent review that moved the robot, or failed to stop it."""
import pytest

from cuecordia_ai.speech import detect_language, parse


def read(text, lang, locs, cfg):
    return parse(text, locs, cfg, lang=detect_language(text, locs, lang))


BACK_TO_A_PLACE = [('en', 'go back to the kitchen'), ('vi', 'quay lại nhà bếp'), ('vi', 'về nhà bếp đi'),
                   ('es', 'vuelve a la cocina'), ('fr', 'retourne à la cuisine'), ('fr', 'rentre dans la cuisine'),
                   ('hi', 'रसोई में वापस जाओ'), ('zh', '返回厨房'), ('ja', '台所に戻って'), ('ko', '부엌으로 돌아가'),
                   ('ru', 'вернись на кухню')]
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
    ('ja', '台所はどこ'), ('ja', '台所はどこですか'), ('ja', 'あとで台所に行って'), ('ja', '台所に誰かいる？'),
    ('ja', '明日会議室に行こう'), ('ja', '後で戻って'),
    ('ko', '부엌 어디야'), ('ko', '부엌이 어디에 있어요?'), ('ko', '나중에 부엌에 가'), ('ko', '이따가 회의실로 가'),
    ('ko', '부엌에 누가 있어?'), ('ko', '내일 부엌에 가자'), ('ko', '왜 부엌에 가'),
    ('ru', 'где кухня?'), ('ru', 'кухня где'), ('ru', 'кто на кухне?'), ('ru', 'потом иди на кухню'),
    ('ru', 'иди на кухню позже'), ('ru', 'завтра пойдём на кухню'), ('ru', 'что на кухне?'),
]
STOPS = [
    ('es', 'no, para'), ('es', 'para, para'), ('es', '¡para ahí!'), ('es', 'para el robot'), ('es', 'basta'),
    ('es', 'alto ahí'), ('es', 'detenga'), ('es', 'quédate ahí'),
    ('fr', 'ça suffit'), ('fr', 'pause'), ('fr', 'une seconde'), ('fr', 'reste là'), ('fr', 'arrete'), ('fr', 'arrêtes'),
    ('vi', 'thôi'), ('vi', 'thôi đi'), ('vi', 'đợi tôi'), ('vi', 'chờ chút'), ('vi', 'ở yên đó'), ('vi', 'đứng đó'),
    ('vi', 'dung lai'),
    ('zh', '打住'), ('zh', '慢着'), ('zh', '够了'), ('zh', '住手'), ('zh', '别走了'),
    ('hi', 'बस'), ('hi', 'बस करो'), ('hi', 'रुकना'), ('hi', 'रुकिये'), ('hi', 'रोको'), ('hi', 'थम जाओ'), ('hi', 'एक मिनट'),
    ('ja', 'ストップ'), ('ja', '待って'), ('ja', 'ちょっと待って'), ('ja', 'やめて'), ('ja', '止まれ'), ('ja', '動くな'),
    ('ja', 'じっとして'), ('ja', 'まって'), ('ja', 'いや、止まって'), ('ja', '台所に行かないで止まって'),
    ('ko', '그만'), ('ko', '그만해'), ('ko', '잠깐만'), ('ko', '기다려'), ('ko', '정지'), ('ko', '스톱'), ('ko', '서'),
    ('ko', '멈춰요'), ('ko', '아니 멈춰'), ('ko', '부엌에 가지 말고 멈춰'),
    ('ru', 'стоп'), ('ru', 'стой'), ('ru', 'хватит'), ('ru', 'подожди'), ('ru', 'остановись'), ('ru', 'замри'),
    ('ru', 'погоди'), ('ru', 'нет, стой'), ('ru', 'не иди на кухню, стой'),
    # found by review: everyday stops the first lists missed
    ('ja', '危ない'), ('ja', 'あぶない！'), ('ja', '止まりなさい'), ('ja', '停まって'), ('ja', 'うごくな'), ('ja', 'まて'),
    ('ja', 'まってください'), ('ja', 'ちょい待ち'),
    ('ko', '스탑'), ('ko', '잠시만'), ('ko', '잠시만요'), ('ko', '그만하세요'), ('ko', '그만둬'), ('ko', '그만 그만'),
    ('ko', '꼼짝 마'), ('ko', '서라'), ('ko', '서세요'), ('ko', '멈춤'),
    ('ru', 'останавливайся'), ('ru', 'не шевелись'), ('ru', 'ни с места'), ('ru', 'тормозни'), ('ru', 'затормози'),
    ('ru', 'секундочку'), ('ru', 'минуточку'), ('ru', 'прекратите'), ('ru', 'отставить'), ('ru', 'отмена'),
]


@pytest.mark.parametrize('lang,text', BACK_TO_A_PLACE)
def test_going_back_to_a_named_place_goes_there(lang, text, locs, cfg):
    got = read(text, lang, locs, cfg)
    assert (got.action, got.target) == ('go_to', 'kitchen'), text


@pytest.mark.parametrize('lang,text', NOT_A_REQUEST)
def test_talk_questions_and_later_do_not_move_the_robot(lang, text, locs, cfg):
    assert read(text, lang, locs, cfg).action == 'unknown', text


@pytest.mark.parametrize('lang,text', [
    ('ru', 'два дня назад'), ('ru', 'это было давно, год назад'), ('ru', 'это прямо супер'), ('ru', 'я прямо устал'),
    ('ja', '気温が下がって寒い'), ('ja', '熱が下がってよかった'), ('ja', '仕事は進んでる')])
def test_ago_really_and_dropped_are_not_a_step(lang, text, locs, cfg):
    assert read(text, lang, locs, cfg).action not in ('move_forward', 'move_backward'), text


@pytest.mark.parametrize('lang,text', STOPS)
def test_everyday_ways_to_say_stop(lang, text, locs, cfg):
    assert read(text, lang, locs, cfg).action == 'stop', text


@pytest.mark.parametrize('lang,text,target', [('ja', 'キッチンのテーブルに行って', 'kitchen_table')])
def test_the_table_named_after_its_room(lang, text, target, locs, cfg):
    assert read(text, lang, locs, cfg).target == target


@pytest.mark.parametrize('text,target', [('पश्चिमी मेज पर जाओ', 'table_left'), ('खाने की मेज पर जाओ', 'kitchen_table')])
def test_hindi_with_or_without_the_nukta(text, target, locs, cfg):
    assert read(text, 'hi', locs, cfg).target == target


@pytest.mark.parametrize('lang,text,action', [
    ('en', 'go home', 'come_back'), ('es', 'vuelve', 'come_back'), ('es', 'vuelve a casa', 'come_back'),
    ('zh', '过来', 'come_here'), ('zh', '请你过来', 'come_here'), ('vi', 'đi đến cái bàn đó', 'go_to'),
    ('es', 've para la cocina', 'go_to'), ('zh', '往后退', 'move_backward'), ('zh', '向前走', 'move_forward'),
    ('ja', '帰って', 'come_back'), ('ja', 'おいで', 'come_here'), ('ja', '台所へ行ってください', 'go_to'),
    ('ko', '집에 가', 'come_back'), ('ko', '이리와', 'come_here'), ('ko', '부엌으로 가 주세요', 'go_to'),
    ('ru', 'домой', 'come_back'), ('ru', 'подойди', 'come_here'), ('ru', 'пожалуйста, иди на кухню', 'go_to'),
    ('ja', '来てください', 'come_here'), ('ja', 'こっちきて', 'come_here'), ('ja', '下がって', 'move_backward'),
    ('ja', '進んで', 'move_forward'), ('ru', 'назад!', 'move_backward'), ('ru', 'иди прямо', 'move_forward')])
def test_the_ordinary_commands_still_work(lang, text, action, locs, cfg):
    assert read(text, lang, locs, cfg).action == action, text


@pytest.mark.parametrize('lang,text', [
    ('zh', '回家去厨房'), ('zh', '回家，去厨房'), ('vi', 'về nhà, vào bếp'), ('es', 'vuelve a casa, ve a la cocina'),
    ('es', 'regresa a casa, ve a la cocina'), ('hi', 'घर जाओ, रसोई में जाओ'), ('ja', '家に帰って、台所に行って'),
    ('ja', '家に帰って台所に行って'), ('ko', '집에 가, 부엌으로 가'), ('ru', 'иди домой, иди на кухню')])
def test_home_and_another_place_in_one_sentence_asks_which(lang, text, locs, cfg):
    got = read(text, lang, locs, cfg)
    assert (got.qualifier, got.target) == ('several', ''), text


@pytest.mark.parametrize('lang,text', [('zh', '回家'), ('zh', '回家吧'), ('vi', 'về nhà đi'), ('es', 'vuelve a casa'),
                                       ('es', 'regresa a casa'), ('hi', 'घर जाओ'), ('ja', '家に帰って'), ('ko', '집에 가'),
                                       ('ko', '집에 가자'), ('ru', 'иди домой'), ('ru', 'домой')])
def test_going_home_alone_still_goes_home_without_asking(lang, text, locs, cfg):
    got = read(text, lang, locs, cfg)
    assert (got.action, got.target, got.mention) == ('come_back', 'home', False), text
