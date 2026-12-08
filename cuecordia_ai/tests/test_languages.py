"""The same instructions in Vietnamese, Mandarin, Spanish, French, Hindi, Japanese, Korean and Russian.

Written without review by native speakers; extend the lists in languages.json when a real phrase fails.
"""
import unicodedata

import pytest

from cuecordia_ai.speech import LANGUAGES, detect_language, parse

COMMANDS = {   # lang: (stop, come here, come back, forward, backward, to the kitchen, to the west table, nearest table, over there)
    'vi': ('dừng lại', 'lại đây', 'quay về', 'tiến lên', 'lùi lại', 'đi đến nhà bếp', 'đến bàn phía tây',
           'đi đến cái bàn gần nhất', 'đi đến đằng kia'),
    'zh': ('停下', '过来', '回来', '前进', '后退', '去厨房', '去西边的桌子', '去最近的桌子', '去那边'),
    'es': ('detente', 'ven aquí', 'vuelve', 'avanza', 'retrocede', 've a la cocina', 've a la mesa del oeste',
           've a la mesa más cercana', 've allí'),
    'fr': ('arrête-toi', 'viens ici', 'reviens', 'avance', 'recule', 'va à la cuisine', "va à la table de l'ouest",
           'va à la table la plus proche', 'va là-bas'),
    'hi': ('रुको', 'यहाँ आओ', 'वापस आओ', 'आगे बढ़ो', 'पीछे जाओ', 'रसोई में जाओ', 'पश्चिमी मेज़ पर जाओ',
           'सबसे पास वाली मेज़ पर जाओ', 'उधर जाओ'),
    'ja': ('止まって', 'こっちに来て', '戻って', '前に進んで', '後ろに下がって', '台所に行って', '西のテーブルに行って',
           '一番近いテーブルに行って', 'あそこに行って'),
    'ko': ('멈춰', '이리 와', '돌아와', '앞으로 가', '뒤로 가', '부엌으로 가', '서쪽 테이블로 가',
           '가장 가까운 테이블로 가', '저기로 가'),
    'ru': ('стой', 'иди сюда', 'вернись', 'вперёд', 'назад', 'иди на кухню', 'иди к западному столу',
           'иди к ближайшему столу', 'иди туда'),
}
EXPECTED = [('stop', ''), ('come_here', ''), ('come_back', 'home'), ('move_forward', ''), ('move_backward', ''),
            ('go_to', 'kitchen'), ('go_to', 'table_left'), ('go_to', 'table'), ('go_to', '')]
NEGATED = {
    'vi': ['đừng đi đến nhà bếp', 'không phải nhà bếp', 'tránh nhà bếp ra', 'đừng lại đây'],
    'zh': ['不要去厨房', '别去厨房', '不是厨房', '除了厨房', '别过来'],
    'es': ['no vayas a la cocina', 'no a la cocina', 'evita la cocina', 'nunca vengas aquí', 'excepto la cocina'],
    'fr': ['ne va pas à la cuisine', 'va pas à la cuisine', 'évite la cuisine', "n'allez jamais à la cuisine", 'sauf la cuisine'],
    'hi': ['रसोई में मत जाओ', 'रसोई नहीं', 'यहाँ मत आओ', 'रसोई के अलावा'],
    'ja': ['台所に行かないで', '台所に行くな', '台所じゃなくて', '台所以外', 'こっちに来ないで', '台所には行かないでください',
           '台所に行っちゃだめ', '台所に行きません', '台所 行かないで'],
    'ko': ['부엌으로 가지 마', '부엌에 가지 마세요', '부엌으로가지마', '부엌 말고', '부엌 아니야', '부엌에 안 가',
           '이리 오지 마', '부엌은 빼고', '부엌 제외', '부엌에 가면 안 돼', '부엌에 가지 않아', '부엌에 못 가'],
    'ru': ['не иди на кухню', 'не на кухню', 'только не на кухню', 'кроме кухни', 'никогда не подходи сюда',
           'нет, не на кухню', 'на кухню не надо', 'на кухню нельзя'],
}
STOP_IN_A_SENTENCE = {'vi': 'đừng di chuyển', 'zh': '不要动', 'es': 'no te muevas', 'fr': 'ne bouge pas', 'hi': 'मत हिलो',
                      'ja': '動かないで', 'ko': '움직이지 마', 'ru': 'не двигайся'}


def test_every_language_is_covered():
    assert set(LANGUAGES) == {'en'} | set(COMMANDS)


@pytest.mark.parametrize('lang,i', [(lang, i) for lang in COMMANDS for i in range(len(EXPECTED))])
def test_commands(lang, i, locs, cfg):
    got = parse(COMMANDS[lang][i], locs, cfg, lang=lang)
    assert (got.action, got.target) == EXPECTED[i], COMMANDS[lang][i]


@pytest.mark.parametrize('lang,text', [(lang, t) for lang, texts in NEGATED.items() for t in texts])
def test_a_negated_instruction_never_moves(lang, text, locs, cfg):
    assert parse(text, locs, cfg, lang=lang).action == 'unknown'


@pytest.mark.parametrize('lang', STOP_IN_A_SENTENCE)
def test_do_not_move_is_a_stop(lang, locs, cfg):
    assert parse(STOP_IN_A_SENTENCE[lang], locs, cfg, lang=lang).action == 'stop'
    assert parse('stop', locs, cfg, lang=lang).action == 'stop'      # understood whatever the language


def test_spanish_para_means_stop_only_on_its_own(locs, cfg):
    assert parse('¡Para!', locs, cfg, lang='es').action == 'stop'
    assert parse('ve para la cocina', locs, cfg, lang='es').target == 'kitchen'


@pytest.mark.parametrize('lang', COMMANDS)
def test_decomposed_unicode_reads_the_same(lang, locs, cfg):
    text = unicodedata.normalize('NFD', COMMANDS[lang][5])
    assert parse(text, locs, cfg, lang=lang).target == 'kitchen'


@pytest.mark.parametrize('lang', COMMANDS)
def test_every_place_has_a_name_that_resolves_to_it(lang, locs, cfg):
    for key, names in LANGUAGES[lang]['places'].items():
        for name in names:
            got = parse(name, locs, cfg, lang=lang)
            homeward = name in LANGUAGES[lang]['come_back']          # "go home" also names home
            assert (got.action, got.target) == ('come_back' if homeward else 'go_to', key), (name, got.action, got.target)
    assert set(LANGUAGES[lang]['places']) == set(locs)


@pytest.mark.parametrize('lang', COMMANDS)
def test_unrelated_talk_is_not_a_command(lang, locs, cfg):
    small_talk = {'vi': 'hôm nay trời đẹp quá', 'zh': '今天天气很好', 'es': 'hoy hace buen tiempo',
                  'fr': "il fait beau aujourd'hui", 'hi': 'आज मौसम अच्छा है', 'ja': '今日はいい天気ですね',
                  'ko': '오늘 날씨가 좋네요', 'ru': 'сегодня хорошая погода'}
    assert parse(small_talk[lang], locs, cfg, lang=lang).action == 'unknown'


@pytest.mark.parametrize('picked', ['en', 'fr', 'hi'])
@pytest.mark.parametrize('lang,i', [(lang, i) for lang in COMMANDS for i in range(len(EXPECTED))])
def test_a_command_is_understood_whatever_is_picked(picked, lang, i, locs, cfg):
    text = COMMANDS[lang][i]                      # some words are shared ("avance"): the meaning is what must match
    got = parse(text, locs, cfg, lang=detect_language(text, locs, picked))
    assert (got.action, got.target) == EXPECTED[i], text


@pytest.mark.parametrize('text', ['go to the kitchen', 'stop', 'no, go to the kitchen', 'go to the kitchn',
                                  'come here', "don't go to the west table", 'take me to the lounge please'])
@pytest.mark.parametrize('picked', ['en', 'vi', 'es', 'fr'])
def test_english_is_recognised_whatever_is_picked(picked, text, locs, cfg):
    assert detect_language(text, locs, picked) == 'en'


@pytest.mark.parametrize('lang,text', [(lang, t) for lang, texts in NEGATED.items() for t in texts])
def test_a_negated_instruction_never_moves_when_the_language_is_guessed(lang, text, locs, cfg):
    assert parse(text, locs, cfg, lang=detect_language(text, locs, 'en')).action == 'unknown', text


@pytest.mark.parametrize('text', ['Đi tới bếp', 'đi tới nhà bếp đi', 'Bạn ơi, đi tới bếp giúp mình với'])
def test_the_reported_sentence_reaches_the_kitchen(text, locs, cfg):
    assert parse(text, locs, cfg, lang=detect_language(text, locs, 'en')).target == 'kitchen'


def test_words_no_list_knows_stay_with_the_picked_language(locs, cfg):
    assert detect_language('purple monkey', locs, 'fr') == 'fr'


@pytest.mark.parametrize('text,lang', [
    ('台所に行って', 'ja'), ('ストップ', 'ja'), ('キッチンにいって', 'ja'), ('부엌으로 가', 'ko'), ('멈춰', 'ko'),
    ('иди на кухню', 'ru'), ('Стой!', 'ru'), ('去厨房', 'zh'), ('停下', 'zh'), ('रुको', 'hi'), ('Đi tới bếp', 'vi'),
    ('ve a la cocina', 'es'), ('va à la cuisine', 'fr'), ('go to the kitchen', 'en')])
@pytest.mark.parametrize('picked', ['en', 'ja', 'ko', 'ru', 'zh'])
def test_the_script_or_the_words_settle_the_language(picked, text, lang, locs):
    assert detect_language(text, locs, picked) == lang


def test_kanji_alone_reads_as_chinese(locs, cfg):      # shortcut: no kana, no way to tell Japanese from Chinese
    assert detect_language('停止', locs, 'ja') == 'zh'
    assert parse('停止', locs, cfg, lang='zh').action == 'stop'


@pytest.mark.parametrize('text', ['부엌으로 가', '부엌으로가', '부엌 으로 가'])
def test_korean_with_or_without_spaces(text, locs, cfg):
    assert (parse(text, locs, cfg, lang='ko').target, parse(text, locs, cfg, lang='ko').mention) == ('kitchen', False)


@pytest.mark.parametrize('text', ['иди на кухню', 'Иди на кухню.', 'ИДИ НА КУХНЮ', 'иди в гостиную', 'иди в коридор'])
def test_russian_case_forms_and_e_with_dots(text, locs, cfg):
    got = parse(text, locs, cfg, lang='ru')
    assert got.action == 'go_to' and got.target and not got.mention, text


def test_russian_yo_and_e_read_the_same(locs, cfg):
    assert parse('вперед', locs, cfg, lang='ru').action == parse('вперёд', locs, cfg, lang='ru').action == 'move_forward'


@pytest.mark.parametrize('lang,text', [
    ('ko', '안녕하세요'), ('ko', '부엌 안으로 가'), ('ko', '안내해 줘'), ('ko', '일을 그만뒀어'), ('ko', '거기서 만나자'),
    ('ja', '決まってる'), ('ja', '集まって'), ('ru', 'стоит дорого'), ('ru', 'постоянно')])
def test_short_words_inside_other_words_do_not_stop(lang, text, locs, cfg):
    assert parse(text, locs, cfg, lang=lang).action != 'stop', text
