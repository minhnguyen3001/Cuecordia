// What the page does with each sentence once the model is loaded: the word lists answer stops and short commands
// they understand; everything else is the model's reading (after "don't" it may only stop the robot).
// Uses the replies already recorded by run_eval.mjs.   node experiments/llm/pipeline.mjs <model id> <dev|test>
import { readFileSync, writeFileSync } from 'node:fs';

import { detectLanguage, indexLocations, negates, parseSpeech } from '../../web/js/cuecordia.js';
import { isPlain } from '../../web/js/phrases.js';

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url)));
const cfg = read('../../web/data/config.json');
const locs = indexLocations(read('../../web/data/world.json'));
const [model, split = 'test'] = process.argv.slice(2);
const { rows } = read(`results/${model}_${split}.json`);

const PLAIN = { come_here: 'come_here', stop: 'stop', move_forward: 'forward', move_backward: 'backward' };

/** The word lists' reading in the model's terms, or null if they found nothing. "ask" is a vague place. */
function byRules(text) {
  const o = parseSpeech(text, locs, cfg, 1, detectLanguage(text, locs, cfg, 'en'));
  if (o.action === 'unknown') return null;
  if (o.action === 'go_to') return locs.has(o.target) ? { action: 'go', place: o.target } : { action: 'ask', place: 'none' };
  if (o.action === 'come_back') return { action: 'go', place: 'home' };
  return { action: PLAIN[o.action], place: 'none' };
}

const tally = (answer) => {
  const done = rows.map((r) => ({ ...r, answer: answer(r) }));
  const still = done.filter((r) => r.action === 'none' || r.action === 'stop');
  return {
    right: done.filter((r) => r.answer.action === r.action && r.answer.place === r.place).length,
    should_not_move: still.length,
    would_move_or_ask_to: still.filter((r) => !['none', 'stop'].includes(r.answer.action)).length,
  };
};

const none = { action: 'none', place: 'none' };
const lists = (r) => { const a = byRules(r.text); return a && (a.action === 'stop' || isPlain(r.text)) ? a : null; };
const model_ = (r) => (negates(r.text, cfg, detectLanguage(r.text, locs, cfg, 'en')) && r.got.action !== 'stop' ? none : r.got);
const summary = {
  sentences: rows.length,
  model_alone: tally((r) => r.got),
  word_lists_alone: tally((r) => byRules(r.text) || none),
  lists_first_then_model: tally((r) => byRules(r.text) || model_(r)),          // the first design, for comparison
  as_the_page_does_it: tally((r) => lists(r) || model_(r)),
  // of sentences that should not move the robot: how many move it with no question (the rest, if any, are asked first)
  moves_without_asking: rows.filter((r) => {
    if (r.action !== 'none' && r.action !== 'stop') return false;
    const a = lists(r), b = byRules(r.text), m = model_(r);
    const go = a || (b && b.action === m.action && b.place === m.place ? b : null);   // short command, or both agree
    return !!go && !['none', 'stop', 'ask'].includes(go.action);
  }).length,
  without_model_moves_when_it_should_not: rows.filter((r) => (r.action === 'none' || r.action === 'stop')
    && !['none', 'stop', 'ask'].includes((byRules(r.text) || none).action)).length,
  answered_by_word_lists: rows.filter(lists).length,
};
writeFileSync(new URL(`results/pipeline_${model}_${split}.json`, import.meta.url), `${JSON.stringify({ model, split, summary }, null, 1)}\n`);
console.log(JSON.stringify(summary));
for (const r of rows) {
  const a = byRules(r.text);
  if (a && (a.action !== r.action || a.place !== r.place)) console.log('  word lists wrong:', r.text, '| want', r.action, r.place, '| got', a.action, a.place);
}
