// The browser port must reproduce the Python reference on every fixture.
//   node --test web/tests/        (fixtures: .venv/bin/python scripts/build_web_data.py)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { classifyGesture, detectLanguage, estimateHead, fuse, indexLocations, parseSpeech, seqRatio } from '../js/cuecordia.js';

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url)));
const fx = read('./fixtures.json');
const cfg = read('../data/config.json');
const world = read('../data/world.json');
const locs = indexLocations(world);

const close = (a, b, tol, msg) => {
  if (a === null || b === null) return assert.equal(a, b, msg);
  assert.ok(Math.abs(a - b) <= tol, `${msg}: ${a} vs ${b}`);
};
const closeArr = (a, b, tol, msg) => {
  assert.equal(a?.length, b?.length, msg);
  a?.forEach((x, i) => close(x, b[i], tol, `${msg}[${i}]`));
};

test('difflib ratio matches Python on known values', () => {
  assert.equal(seqRatio('kitchn', 'kitchen'), 12 / 13);
  assert.equal(seqRatio('abcd', 'bcde'), 0.75);
  assert.equal(seqRatio('', ''), 1);
});

test(`speech parser: ${fx.speech.length} cases`, () => {
  for (const c of fx.speech) {
    const got = parseSpeech(c.text, locs, cfg, c.asr, c.lang);
    const exp = c.expected;
    const msg = `${c.lang || 'en'} ${JSON.stringify(c.text)}`;
    for (const k of ['available', 'transcript', 'action', 'target', 'qualifier', 'mention']) assert.equal(got[k], exp[k], `${msg} ${k}`);
    close(got.confidence, exp.confidence, 1e-9, `${msg} confidence`);
  }
});

test(`language detection: ${fx.detect.length} cases`, () => {
  for (const c of fx.detect) assert.equal(detectLanguage(c.text, locs, cfg, c.preferred), c.expected, `${c.preferred} ${JSON.stringify(c.text)}`);
});

test(`gesture classifier: ${fx.gesture.length} cases`, () => {
  for (const [i, c] of fx.gesture.entries()) {
    const got = classifyGesture(c.landmarks, cfg, c.score);
    assert.equal(got.gesture, c.expected.gesture, `case ${i}`);
    assert.equal(got.available, c.expected.available, `case ${i}`);
    close(got.pointing_angle, c.expected.pointing_angle, 1e-6, `case ${i} angle`);
    close(got.confidence, c.expected.confidence, 1.1e-4, `case ${i} confidence`);
  }
});

test(`head pose: ${fx.head.length} cases`, () => {
  for (const [i, c] of fx.head.entries()) {
    const got = estimateHead(c.points, cfg, c.score);
    close(got.yaw, c.expected.yaw, 1e-5, `case ${i} yaw`);
    close(got.pitch, c.expected.pitch, 1e-5, `case ${i} pitch`);
    close(got.confidence, c.expected.confidence, 1.1e-4, `case ${i} confidence`);
  }
});

test(`fusion: ${fx.fusion.length} cases`, () => {
  for (const [i, c] of fx.fusion.entries()) {
    const human = { x: c.human[0], y: c.human[1], heading: c.human[2] };
    const robot = { x: c.robot[0], y: c.robot[1], heading: c.robot[2] };
    const got = fuse(c.speech, c.gesture, c.head, locs, human, robot, cfg);
    const exp = c.expected;
    const msg = `case ${i} (${exp.decision} ${exp.action} ${exp.target})`;
    for (const k of ['decision', 'action', 'target', 'question', 'explanation']) assert.equal(got[k], exp[k], `${msg} ${k}`);
    assert.deepEqual(got.options, exp.options, `${msg} options`);
    assert.deepEqual(got.conflicts, exp.conflicts, `${msg} conflicts`);
    assert.deepEqual(got.candidates, exp.candidates, `${msg} candidates`);
    close(got.confidence, exp.confidence, 1.1e-4, `${msg} confidence`);
    closeArr(got.probs, exp.probs, 1.1e-4, `${msg} probs`);
    closeArr(got.goal, exp.goal, 1e-6, `${msg} goal`);
    assert.deepEqual(Object.keys(got.modality_probs).sort(), Object.keys(exp.modality_probs).sort(), `${msg} modalities`);
    for (const m of Object.keys(exp.modality_probs)) closeArr(got.modality_probs[m], exp.modality_probs[m], 1.1e-4, `${msg} ${m}`);
  }
});

test('scenarios: browser reproduces the Python decision for every research case', () => {
  for (const sc of read('../data/scenarios.json')) {
    const [rx, ry, ryaw] = sc.robot;
    const robot = { x: rx, y: ry, heading: (ryaw * Math.PI) / 180 };
    const human = { x: sc.human[0], y: sc.human[1], heading: Math.atan2(ry - sc.human[1], rx - sc.human[0]) };
    const got = fuse(sc.observed.speech, sc.observed.gesture, sc.observed.head, locs, human, robot, cfg);
    assert.equal(got.decision, sc.expected.decision, sc.id);
    assert.equal(got.target, sc.expected.target, sc.id);
    assert.deepEqual(got.options, sc.expected.options, sc.id);
  }
});
