"""The same instructions in Vietnamese, Mandarin, Spanish, French and Hindi.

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
}
EXPECTED = [('stop', ''), ('come_here', ''), ('come_back', 'home'), ('move_forward', ''), ('move_backward', ''),
            ('go_to', 'kitchen'), ('go_to', 'table_left'), ('go_to', 'table'), ('go_to', '')]
NEGATED = {
    'vi': ['đừng đi đến nhà bếp', 'không phải nhà bếp', 'tránh nhà bếp ra', 'đừng lại đây'],
    'zh': ['不要去厨房', '别去厨房', '不是厨房', '除了厨房', '别过来'],
    'es': ['no vayas a la cocina', 'no a la cocina', 'evita la cocina', 'nunca vengas aquí', 'excepto la cocina'],
    'fr': ['ne va pas à la cuisine', 'va pas à la cuisine', 'évite la cuisine', "n'allez jamais à la cuisine", 'sauf la cuisine'],
    'hi': ['रसोई में मत जाओ', 'रसोई नहीं', 'यहाँ मत आओ', 'रसोई के अलावा'],
}
STOP_IN_A_SENTENCE = {'vi': 'đừng di chuyển', 'zh': '不要动', 'es': 'no te muevas', 'fr': 'ne bouge pas', 'hi': 'मत हिलो'}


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
                  'fr': "il fait beau aujourd'hui", 'hi': 'आज मौसम अच्छा है'}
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
