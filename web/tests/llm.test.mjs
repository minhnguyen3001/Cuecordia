// The model's answer is never trusted to move the robot: it can stop it, or ask.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { ACTION_TEXT, indexLocations } from '../js/cuecordia.js';
import { ACTIONS, messages, readReply, suggestionOf } from '../js/llm.js';

const locs = indexLocations(JSON.parse(readFileSync(new URL('../data/world.json', import.meta.url))));
const of = (content) => suggestionOf(readReply(content), locs);

test('a stop is obeyed at once', () => {
  assert.deepEqual(of('{"action":"stop","place":"none"}'), { stop: true });
});

test('every movement the model proposes is only a question, answerable with the page\'s own options', () => {
  assert.deepEqual(of('{"action":"go","place":"kitchen"}'),
    { question: 'Did you mean: go to the kitchen?', options: [locs.get('kitchen').label, 'no'] });
  for (const action of ['come_here', 'forward', 'backward']) {
    const s = of(JSON.stringify({ action, place: 'none' }));
    assert.equal(s.stop, undefined);
    assert.ok(Object.values(ACTION_TEXT).includes(s.options[0]), action);
    assert.equal(s.options.at(-1), 'no');
  }
});

test('every place the model may name exists in the house', () => {
  const prompt = messages('x')[0].content;
  for (const key of locs.keys()) assert.ok(prompt.includes(`"${key}"`), key);
});

test('nonsense, unknown places and half-finished replies suggest nothing', () => {
  for (const content of ['', 'sure!', '{"action":"fly","place":"kitchen"}', '{"action":"go","place":"roof"}',
    '{"action":"go","place":"constructor"}', '{"action":"go"', 'null', '{"action":"none","place":"kitchen"}']) {
    assert.equal(of(content), null, content);
  }
  assert.ok(ACTIONS.includes('none'));
});

test('a very long sentence is cut before it reaches the model', () => {
  assert.equal(messages('a'.repeat(5000)).at(-1).content.length, 300);
});

test('the empty "thinking" block Qwen writes before its answer is skipped', () => {
  assert.deepEqual(readReply('<think>\n\n</think>\n\n{"action":"go","place":"living_room"}'), { action: 'go', place: 'living_room' });
  assert.deepEqual(readReply('<think>they said {"action":"go"}, but'), { action: 'none', place: 'none' });   // cut off mid-thought
});

test('after "don\'t" the model may still stop the robot, but may not even ask to move it', () => {
  assert.deepEqual(suggestionOf({ action: 'stop', place: 'none' }, locs, true), { stop: true });
  assert.equal(suggestionOf({ action: 'go', place: 'kitchen' }, locs, true), null);
  assert.equal(suggestionOf({ action: 'come_here', place: 'none' }, locs, true), null);
});
