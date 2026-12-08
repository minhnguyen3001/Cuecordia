import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { blocksAction, indexLocations, negates, parseSpeech } from '../js/cuecordia.js';
import { chooseAlternative, couldBeNo, EXAMPLES, isPlain, yesNo } from '../js/phrases.js';

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url)));
const cfg = read('../data/config.json');
const locs = indexLocations(read('../data/world.json'));
const pick = (transcripts, lang = 'en') => chooseAlternative(
  transcripts.map((transcript, i) => ({ transcript, confidence: i ? 0 : 0.9 })),
  (t) => parseSpeech(t, locs, cfg, 1, lang), (t) => blocksAction(t, cfg, lang));

test('every example sentence on the page is understood in its language', () => {
  assert.deepEqual(Object.keys(EXAMPLES).sort(), Object.keys(cfg.languages).sort());
  for (const [lang, { go, stop }] of Object.entries(EXAMPLES)) {
    for (const text of go) assert.notEqual(parseSpeech(text, locs, cfg, 1, lang).action, 'unknown', `${lang}: ${text}`);
    assert.equal(parseSpeech(stop, locs, cfg, 1, lang).action, 'stop', lang);
  }
});

test('the page can tell "don\'t" apart from a question, in the word order each language uses', () => {
  assert.ok(negates('रसोई में मत जाओ', cfg, 'hi'));
  assert.ok(negates("don't go there", cfg, 'en'));
  assert.ok(!negates('रसोई में जाओ', cfg, 'hi'));
  assert.ok(!negates('where is the kitchen', cfg, 'en'));
  assert.ok(negates('台所に行かないで', cfg, 'ja'));
  assert.ok(negates('부엌으로 가지 마', cfg, 'ko'));
  assert.ok(negates('на кухню не надо', cfg, 'ru'));
  assert.ok(!negates('台所に行って', cfg, 'ja') && !negates('부엌으로 가', cfg, 'ko') && !negates('иди на кухню', cfg, 'ru'));
});

test('a later guess is used only when the best one is not a command, and with less confidence', () => {
  assert.equal(pick(['go to the kitchn', 'go to the kitchen']).transcript, 'go to the kitchn');      // already a command
  const second = pick(['gold to the key chin', 'go to the kitchen']);
  assert.equal(second.transcript, 'go to the kitchen');
  assert.ok(Math.abs(second.confidence - 0.72) < 1e-9);
  assert.equal(pick(['go home', 'go to the kitchen']).transcript, 'go home');
  assert.equal(pick(['purple monkey', 'green elephant']).transcript, 'purple monkey');
});

test('a guess that says "don\'t" is never skipped in favour of one that drops it', () => {
  assert.equal(pick(['is anyone in the kitchen', 'go in the kitchen']).transcript, 'is anyone in the kitchen');
  assert.equal(pick(['purple monkey later', 'go home']).transcript, 'purple monkey later');
  assert.equal(pick(["don't go to the kitchen", 'go to the kitchen']).transcript, "don't go to the kitchen");
  assert.equal(pick(['go to the kitchen not', 'go to the kitchen']).transcript, 'go to the kitchen not');
  assert.equal(pick(['purple monkey', "don't go home", 'go home']).transcript, 'purple monkey');
  assert.equal(pick(['đừng đi đến nhà bếp', 'đi đến nhà bếp'], 'vi').transcript, 'đừng đi đến nhà bếp');
  assert.equal(pick(['台所に行かないで', '台所に行って'], 'ja').transcript, '台所に行かないで');
  assert.equal(pick(['부엌에 가지 마', '부엌에 가'], 'ko').transcript, '부엌에 가지 마');
  assert.equal(pick(['не иди на кухню', 'иди на кухню'], 'ru').transcript, 'не иди на кухню');
});

test('plain commands are short; remarks long enough to be about something else are not', () => {
  for (const { go, stop } of Object.values(EXAMPLES)) for (const text of [...go, stop]) assert.ok(isPlain(text), text);
  for (const text of ['go to the meeting room please', 'kitchen', '请你去厨房']) assert.ok(isPlain(text), text);
  for (const text of ['We had the most amazing pasta in that kitchen last night', 'कल रसोई में बड़ा सा चूहा घुस आया था',
    '我们下周打算把会议室重新刷一遍', '昨日の夜、台所で大きなネズミを見ました']) assert.ok(!isPlain(text), text);
});

test('only a whole "yes" or "no" answers the robot\'s question', () => {
  for (const t of ['yes', 'Yes, please.', 'ok', 'go ahead', "yes that's it"]) assert.equal(yesNo(t), true, t);
  for (const t of ['no', 'No, thanks.', 'nope', 'cancel']) assert.equal(yesNo(t), false, t);
  // anything with more to it is an instruction (or nothing), never a yes
  for (const t of ['', 'go', 'thank you', 'ok stop', 'yes the kitchen', 'no, the kitchen', "don't go ahead", 'ok 不要']) {
    assert.equal(yesNo(t), null, t);
  }
  assert.equal(pick(['yes', 'go to the kitchen']).transcript, 'yes');   // a yes is not traded for a later guess
});

test('a "stop" among the guesses beats a "yes" or "no" heard first', () => {
  assert.equal(pick(['okay', 'stop']).transcript, 'stop');
  assert.equal(pick(['no', 'go home', 'stop']).transcript, 'stop');
});

test('a "no" still being typed is not taken for an instruction that cancels the question', () => {
  for (const t of ['n', 'no', 'nope', 'no th', 'no thanks', 'never', 'can']) assert.ok(couldBeNo(t), t);
  for (const t of ['', "don't", 'not the', 'no kitchen', 'go', 'please']) assert.ok(!couldBeNo(t), t);
});

test('a "yes" is not trusted when another guess says no, don\'t or stop', () => {
  assert.equal(pick(['yeah', 'nah']).transcript, 'nah');
  assert.equal(pick(['okay', 'not okay']).transcript, 'not okay');
  assert.equal(pick(['sure', "don't"]).transcript, "don't");
  assert.equal(pick(['yes', 'nah', 'stop']).transcript, 'stop');
  assert.equal(pick(['yes', 'yes please']).transcript, 'yes');
});
