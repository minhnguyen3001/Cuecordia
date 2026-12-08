// Cuecordia web demo: floor plan, controls, live intent preview, and a simple driving robot.
import {
  ACTION_TEXT, CLARIFY, EXECUTE, REJECT, classifyGesture, estimateHead, facing, fuse, headFromYaw,
  blocksAction, detectLanguage, indexLocations, negates, noGesture, noHead, noSpeech, parseSpeech, pyFixed, relativeBearing,
} from './cuecordia.js';
import { buildGrid, nearestFree, pathLength, plan } from './planner.js';
import { pedestrianDiscs, stepPedestrians, stepRobot } from './drive.js';
import { chooseAlternative, couldBeNo, EXAMPLES, isPlain, languageNote, yesNo } from './phrases.js';
import { loadModel, MODEL, suggestionOf } from './llm.js';

const $ = (s, root = document) => root.querySelector(s);
const SVGNS = 'http://www.w3.org/2000/svg';
const DEG = Math.PI / 180;
const PAD = 0.3;                       // metres of paper around the house

let world, cfg, locs, grid, scenarios, results;
let X, Y, toWorld;                     // world <-> SVG coordinate helpers
const ui = {};                         // cached SVG nodes

const state = {
  person: { x: -3.4, y: -1.5 },
  robot: { x: -4.5, y: -2.5, heading: 0 },
  hand: 'none', handTip: null,
  gaze: 'robot', gazeTip: null,
  options: [], askedAt: 0,   // the choices of the question on screen, and when it was asked
  conf: { speech: 0.95, hand: 0.9, face: 0.95 },
  camera: null, cameraStop: null, cameraRays: { hand: null, gaze: null },
  preview: null, previewKey: '',
  nav: null, peds: [],
  activeCase: null,
  bubbleTimer: 0,
  signal: null,                        // kind of the latest user signal, consumed by the next preview
};

// ---------------------------------------------------------------- setup
async function main() {
  const load = (f) => fetch(`data/${f}.json`).then((r) => { if (!r.ok) throw new Error(`${f}.json: ${r.status}`); return r.json(); });
  [world, cfg, scenarios, results] = await Promise.all(['world', 'config', 'scenarios', 'results'].map(load));
  locs = indexLocations(world);
  grid = buildGrid(world, world.robot_radius + 0.12);
  state.robot = { x: world.spawn.x, y: world.spawn.y, heading: world.spawn.yaw };
  state.peds = world.pedestrians.map((p) => ({ ...p, dir: 1 }));

  const { xmin, xmax, ymin, ymax } = world.bounds;
  X = (x) => x - xmin + PAD;
  Y = (y) => ymax - y + PAD;
  toWorld = (sx, sy) => [sx + xmin - PAD, ymax + PAD - sy];

  drawStatic();
  bindControls();
  renderCases();
  renderResults();
  setStatus('The robot is waiting in the lobby. Give it an instruction.');
  update();
  requestAnimationFrame(loop);
}

const el = (tag, attrs = {}, parent) => {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
};

function drawStatic() {
  const svg = $('#map');
  const { xmin, xmax, ymin, ymax } = world.bounds;
  svg.setAttribute('viewBox', `0 0 ${xmax - xmin + 2 * PAD} ${ymax - ymin + 2 * PAD}`);
  const layer = (name) => el('g', { class: name }, svg);
  const floor = layer('floor'), halos = layer('halos'), furniture = layer('furniture-layer'), walls = layer('walls');
  const labels = layer('labels'), dynamic = layer('dynamic');

  for (const f of world.furniture) {
    el('rect', { class: 'furniture', x: X(f.x - f.w / 2), y: Y(f.y + f.h / 2), width: f.w, height: f.h, rx: 0.04 }, furniture);
  }
  const t = world.wall_thickness;
  for (const w of world.walls) {
    const x0 = Math.min(w.x1, w.x2) - t / 2, x1 = Math.max(w.x1, w.x2) + t / 2;
    const y0 = Math.min(w.y1, w.y2) - t / 2, y1 = Math.max(w.y1, w.y2) + t / 2;
    el('rect', { class: 'wall', x: X(x0), y: Y(y1), width: x1 - x0, height: y1 - y0 }, walls);
  }
  for (const r of world.rooms) {
    const txt = el('text', { class: 'room-label', x: X(r.x), y: Y(r.y), 'text-anchor': 'middle' }, labels);
    txt.textContent = r.name;
  }
  ui.halos = new Map();
  for (const l of world.locations) {
    ui.halos.set(l.key, el('circle', { class: 'halo', cx: X(l.point[0]), cy: Y(l.point[1]), r: 0, opacity: 0 }, halos));
    if (l.category === 'table' || l.category === 'dock') {
      const f = world.furniture.find((ff) => Math.hypot(ff.x - l.point[0], ff.y - l.point[1]) < 0.05);
      const below = f ? f.h / 2 + 0.24 : 0.3;
      // the robot parks on the dock, so its label sits beside it rather than under it
      const pos = l.category === 'dock' ? { x: X(l.point[0] + 0.38), y: Y(l.point[1] - 0.07), 'text-anchor': 'start' }
        : { x: X(l.point[0]), y: Y(l.point[1] - below), 'text-anchor': 'middle' };
      const txt = el('text', { class: 'place-label', ...pos }, labels);
      txt.textContent = l.category === 'dock' ? 'Home dock' : l.label.charAt(0).toUpperCase() + l.label.slice(1);
    }
    el('circle', { class: 'place-dot', cx: X(l.point[0]), cy: Y(l.point[1]), r: 0.045 }, labels);
  }
  ui.speechRings = el('g', {}, dynamic);
  ui.path = el('polyline', { class: 'path', points: '' }, dynamic);
  ui.goal = el('circle', { class: 'goal', r: 0.2, opacity: 0 }, dynamic);
  ui.peds = state.peds.map(() => el('rect', { class: 'pedestrian', width: 0.4, height: 0.3, rx: 0.12 }, dynamic));
  ui.handRay = el('line', { class: 'ray-hand' }, dynamic);
  ui.gazeRay = el('line', { class: 'ray-gaze' }, dynamic);

  // robot
  ui.robot = el('g', { class: 'robot draggable', tabindex: 0, role: 'button',
    'aria-label': 'Robot. Drag, or use the arrow keys, to move it while it is idle.' }, dynamic);
  el('circle', { class: 'focus-ring', r: 0.34 }, ui.robot);
  el('circle', { class: 'robot-body', r: world.robot_radius }, ui.robot);
  el('line', { class: 'robot-nose', x1: 0.06, y1: 0, x2: 0.19, y2: 0 }, ui.robot);
  el('circle', { class: 'robot-lidar', r: 0.045 }, ui.robot);

  // person
  ui.person = el('g', { class: 'person draggable', tabindex: 0, role: 'button',
    'aria-label': 'You. Drag, or use the arrow keys, to move. You always face the robot.' }, dynamic);
  el('circle', { class: 'focus-ring', r: 0.36 }, ui.person);
  el('ellipse', { class: 'person-body', rx: 0.12, ry: 0.25 }, ui.person);
  el('circle', { class: 'person-head', cx: 0.05, r: 0.11 }, ui.person);

  const handle = (cls, label) => {
    const g = el('g', { class: `handle ${cls}`, tabindex: 0, role: 'slider', 'aria-label': label,
      'aria-valuemin': -180, 'aria-valuemax': 180, 'aria-valuenow': 0 }, dynamic);
    el('circle', { class: 'handle-ring', r: 0.3 }, g);
    el('circle', { class: 'handle-focus', r: 0.17 }, g);
    el('circle', { class: cls === 'h-hand' ? 'handle-hand' : 'handle-gaze', r: 0.1 }, g);
    return g;
  };
  ui.handHandle = handle('h-hand', 'Pointing direction. Left and right arrow keys aim it.');
  ui.gazeHandle = handle('h-gaze', 'Gaze direction. Left and right arrow keys aim it.');
}

// ---------------------------------------------------------------- inputs
const human = () => ({ x: state.person.x, y: state.person.y, heading: facing([state.person.x, state.person.y], [state.robot.x, state.robot.y]) });

function observations() {
  const text = $('#say').value;
  const speech = text.trim() ? parseSpeech(text, locs, cfg, state.conf.speech, languageOf(text)) : noSpeech();
  if (state.camera) return { speech, gesture: state.camera.gesture, head: state.camera.head };
  const h = human();
  let gesture;
  if (state.hand === 'point') {
    const a = relativeBearing(h, state.handTip);
    gesture = { available: true, gesture: a > 0 ? 'point_left' : 'point_right', pointing_angle: a, confidence: state.conf.hand };
  } else {
    gesture = { available: true, gesture: state.hand, pointing_angle: null, confidence: state.hand === 'none' ? 0 : state.conf.hand };
  }
  let head = noHead();
  if (state.gaze === 'robot') head = headFromYaw(0, cfg, state.conf.face);
  if (state.gaze === 'away') head = headFromYaw(relativeBearing(h, state.gazeTip), cfg, state.conf.face);
  return { speech, gesture, head };
}

function compute() {
  const o = observations();
  return { obs: o, est: fuse(o.speech, o.gesture, o.head, locs, human(), state.robot, cfg) };
}

let pending = false;
function update() {
  if (pending) return;
  pending = true;
  requestAnimationFrame(() => { pending = false; refreshPreview(); });
}

/** A user signal (words, hand, gaze, camera): refresh the reading and let the robot respond by itself. */
function signal(kind) { state.signal = kind; update(); }

function refreshPreview() {
  const { obs, est } = compute();
  state.preview = { obs, est };
  if (state.signal) { autoAct(obs, est, state.signal); state.signal = null; }
  const key = JSON.stringify([est.decision, est.action, est.target, est.probs, est.question, est.explanation, Object.keys(est.modality_probs)]);
  if (key !== state.previewKey) {
    state.previewKey = key;
    renderReading(obs, est);
    renderCaseCheck(est);
  }
  renderHalos(obs, est);
}

// ---------------------------------------------------------------- reading panel
const idle = (obs) => !obs.speech.available && (!obs.gesture.available || obs.gesture.gesture === 'none');

function renderReading(obs, est) {
  const v = $('#verdict');
  if (idle(obs)) {
    v.removeAttribute('data-decision');
    v.innerHTML = '<strong>Waiting for you</strong>Type or say an instruction, or use your hand.';
  } else {
    v.dataset.decision = est.decision;
    const target = est.target && locs.has(est.target) ? `the ${locs.get(est.target).label}` : '';
    let head, body;
    if (est.decision === EXECUTE) {
      head = est.action === 'go_to' ? `Will go to ${target}` : `Will ${ACTION_TEXT[est.action]}`;
      body = est.action === 'go_to' ? `${pyFixed(est.confidence * 100, 0)}% sure that is what you mean.`
        : est.action === 'stop' ? 'Stopping is always obeyed.' : est.explanation;
    } else if (est.decision === CLARIFY) {
      head = 'Will ask first';
      body = `“${est.question}”`;
    } else {
      head = "Won't act";
      body = est.explanation;
    }
    if (modelReads(obs)) { head = 'The AI model will read this'; body = 'Press Enter. The word lists only handle short commands.'; }
    v.innerHTML = '';
    const s = document.createElement('strong'); s.textContent = head;
    v.append(s, document.createTextNode(body));
  }

  const bars = $('#bars');
  bars.innerHTML = '';
  if (!est.probs.length) {
    const li = document.createElement('li');
    li.className = 'empty';
    li.textContent = idle(obs) ? 'Each place in the house will get a probability here.' : 'No destination to weigh for this instruction.';
    bars.append(li);
  } else {
    const order = est.probs.map((p, i) => i).sort((a, b) => est.probs[b] - est.probs[a]).filter((i) => est.probs[i] >= 0.01).slice(0, 4);
    for (const i of order) {
      const li = document.createElement('li');
      const loc = locs.get(est.candidates[i]);
      const name = document.createElement('span'); name.className = 'name'; name.textContent = cap(loc.label);
      const tracks = document.createElement('span'); tracks.className = 'tracks';
      const track = (cls, p, label) => {
        const t = document.createElement('span'); t.className = `track ${cls}`;
        const fill = document.createElement('i'); fill.style.width = `${(p * 100).toFixed(1)}%`;
        t.title = `${label}: ${pyFixed(p * 100, 0)}%`;
        t.append(fill); tracks.append(t);
      };
      track('all', est.probs[i], 'Combined');
      for (const [m, lbl] of [['speech', 'Words'], ['gesture', 'Pointing'], ['head', 'Gaze']]) {
        if (est.modality_probs[m]) track(m, est.modality_probs[m][i], lbl);
      }
      const pct = document.createElement('span'); pct.className = 'pct'; pct.textContent = `${pyFixed(est.probs[i] * 100, 0)}%`;
      li.append(name, tracks, pct);
      li.setAttribute('aria-label', `${loc.label}: ${pyFixed(est.probs[i] * 100, 0)} percent`);
      bars.append(li);
    }
  }
  $('#why').textContent = idle(obs) ? '' : est.explanation;
}

function renderHalos(obs, est) {
  const idx = new Map(est.candidates.map((k, i) => [k, i]));
  const best = est.probs.length ? est.candidates[est.probs.indexOf(Math.max(...est.probs))] : null;
  for (const [k, c] of ui.halos) {
    const p = idx.has(k) ? est.probs[idx.get(k)] : 0;
    c.setAttribute('r', p > 0.02 ? 0.16 + 0.62 * Math.sqrt(p) : 0);
    c.setAttribute('opacity', p > 0.02 ? 0.12 + 0.3 * p : 0);
    c.classList.toggle('top', k === best && est.decision === EXECUTE);
  }
  ui.speechRings.innerHTML = '';
  const sp = obs.speech;
  if (sp.available && sp.action === 'go_to' && sp.target) {
    const [category, room] = sp.target.split('@');
    const keys = locs.has(sp.target) ? [sp.target]
      : [...locs.values()].filter((l) => l.category === category && (!room || l.room === room)).map((l) => l.key);
    for (const k of keys) {
      const l = locs.get(k);
      el('circle', { class: 'speech-ring', cx: X(l.point[0]), cy: Y(l.point[1]), r: 0.3, opacity: keys.length > 1 ? 0.55 : 1 }, ui.speechRings);
    }
  }
}

// ---------------------------------------------------------------- acting on a decision
// The robot acts once a signal has held still: long enough not to act on half-typed words or a
// gesture caught mid-motion, short enough to feel immediate. Stop is (almost) instant.
const SETTLE_MS = { typing: 900, camera: 350, case: 300, click: 80, aim: 200 };
const auto = { key: '', done: '', timer: 0 };
// "Won't act" is never announced by itself (it would nag while someone is typing), except for research cases.
const intentKey = (obs, est, allowReject = false) => (idle(obs) || (est.decision === REJECT && !allowReject) ? ''
  : `${est.decision}|${est.action}|${est.target}|${est.options.join()}`);

function autoAct(obs, est, kind) {
  const key = intentKey(obs, est, kind === 'case');
  // "go ahead" said as a yes must not also drive forward: an answer waits for Enter or the end of speech
  if (reply() !== null && est.action !== 'stop') { clearTimeout(auto.timer); auto.key = ''; return; }
  if (key === auto.key && kind !== 'typing') return;   // same intent still held: let the countdown run
  clearTimeout(auto.timer);
  auto.key = key;
  if (modelReads(obs)) { auto.key = ''; return; }      // waits for Enter (or the end of speech), then the model
  if (!key || key === auto.done) return;               // nothing usable, or already carried out
  const stop = est.decision === EXECUTE && est.action === 'stop';
  auto.timer = setTimeout(() => {
    const now = compute();
    if (intentKey(now.obs, now.est, kind === 'case') !== key) return;
    auto.done = key;
    act(now.est);
  }, stop ? (kind === 'camera' ? 100 : 0) : SETTLE_MS[kind]);
}

function send() {
  clearTimeout(auto.timer);
  ai.turn++;
  const said = reply();
  if (said !== null) { answerAloud(said); return; }
  const { obs, est } = compute();
  if (idle(obs)) { say('Tell me where to go, or show me with your hand.', [], 3500); return; }
  if (modelReads(obs)) { auto.done = ''; halt(null); askModel(obs.speech.transcript, est); return; }
  auto.done = intentKey(obs, est);
  act(est);
  if (ai.understand && est.decision === REJECT && obs.speech.available && obs.speech.action === 'unknown') askModel(obs.speech.transcript);
}

// ---------------------------------------------------------------- the optional language model
// turn and the thinking bubble: a reply that arrives after something newer is dropped. question: the one on screen
const ai = { understand: null, turn: 0, question: null };

/** A sentence too long to trust the word lists with, and no hand signal to weigh it against. */
const modelReads = (obs) => !!ai.understand && !state.activeCase && obs.speech.available && obs.speech.action !== 'stop' && !isPlain(obs.speech.transcript)
  && (!obs.gesture.available || obs.gesture.gesture === 'none');

/**
 * Let the model read the sentence. It may stop the robot or ask to move it, never move it by itself. `lists` is what
 * the word lists would do: that goes ahead only if the model reads the same thing.
 */
async function askModel(text, lists) {
  const turn = ai.turn, negated = negates(text, cfg, languageOf(text));
  say('Let me think about that…');
  const thinking = $('#bubble p');
  let reply;
  try { reply = await ai.understand(text); } catch (err) { console.error(err); reply = { action: 'none', place: 'none' }; }
  // anything done meanwhile (a gesture, a stop, Escape, new words) replaced or hid the thinking bubble
  if (turn !== ai.turn || $('#say').value !== text || $('#bubble').hidden || $('#bubble p') !== thinking) return;
  const s = suggestionOf(reply, locs, negated);
  if (s?.stop) { halt('Stopped. Waiting for the next instruction.'); say('Stopping.', [], 1800); return; }
  if (state.nav) { hideBubble(); return; }                 // it has since set off on something else
  if (!s) { say("I didn't find an instruction in that.", [], 4000); return; }
  const doing = locs.has(lists?.target) ? locs.get(lists.target).label : ACTION_TEXT[lists?.action];
  if (lists?.decision === EXECUTE && doing === s.options[0]) { hideBubble(); act(lists); return; }    // both agree
  say(s.question, s.options, 0, false);                    // no focus: an Enter already on its way must not say yes
  ai.question = $('#bubble p');
  setStatus(`The robot is asking: ${s.question}`);
}

/** Newer words make the model's question about older ones stale: take it away. */
function dropModelQuestion() {
  if (ai.question && $('#bubble p') === ai.question) hideBubble();
}

function setupModel() {
  if (window.self !== window.top || !navigator.gpu) return;    // needs WebGPU and its own tab
  const button = $('#ai-load'), msg = $('#ai-msg');
  $('#ai').hidden = false;
  msg.textContent = `Optional: a free AI model (${MODEL.name}, about ${MODEL.megabytes} MB, downloaded once) runs on your `
    + 'computer and reads longer or unusual sentences. It never moves the robot on its own say-so: it asks you.';
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      ai.understand = await loadModel(MODEL.id, (p) => { msg.textContent = `Loading the model: ${Math.round(p * 100)}%`; });
      button.hidden = true;
      msg.textContent = `${MODEL.name} is ready. Say or type anything. For longer sentences, press Enter.`;
    } catch (err) {
      console.error(err);
      button.disabled = false;
      msg.textContent = "The model couldn't load on this computer. The built-in word lists still work.";
    }
  });
}

function act(est) {
  if (est.decision === EXECUTE) {
    if (est.action === 'stop') { halt('Stopped. Waiting for the next instruction.'); say('Stopping.', [], 1800); return; }
    if (!est.goal) { say("I don't know where that is.", [], 3000); return; }
    const isPlace = est.action === 'go_to' || est.action === 'come_back';
    const loc = isPlace && locs.has(est.target) ? locs.get(est.target) : null;
    const name = loc ? `the ${loc.label}` : est.action === 'come_here' ? 'you' : est.action === 'move_forward' ? 'a spot ahead' : 'a spot behind';
    navigate(est.goal, loc ? loc.pose[2] : null, name, est.action);
  } else if (est.decision === CLARIFY) {
    halt(null);
    say(est.question, est.options);
    setStatus(`The robot is asking: ${est.question}`);
  } else {
    halt(null);
    say(`${est.explanation} ${est.question}`.trim(), [], 5000);
    setStatus("The robot didn't act: it couldn't make out an instruction.");
  }
}

function answer(option) {
  hideBubble();
  const loc = [...locs.values()].find((l) => l.label === option);
  const actionKey = Object.keys(ACTION_TEXT).find((k) => ACTION_TEXT[k] === option);
  if (loc || actionKey) {
    const speech = { available: true, transcript: option, action: loc ? 'go_to' : actionKey, target: loc ? loc.key : '',
      qualifier: '', confidence: 1 };
    act(fuse(speech, noGesture(), noHead(), locs, human(), state.robot, cfg));
  } else {
    say("Okay, I'll stay here. Tell me again when you're ready.", [], 3000);
    setStatus('The robot is waiting for a new instruction.');
  }
}

const ANSWER_MS = 30000;     // as on the robot (D21): a late "yes" must not move it

/** "yes" or "no" in the box while a question is on screen: true or false, otherwise null. */
const reply = () => (!$('#bubble').hidden && $('#bubble button') ? yesNo($('#say').value) : null);

function answerAloud(yes) {
  const proposals = state.options.filter((o) => o !== 'no' && o !== 'something else');
  $('#say').value = '';                    // used up: left there, "go ahead" would next read as "move forward"
  const now = compute();
  auto.done = intentKey(now.obs, now.est); // a hand still held up does not reopen the question
  if (performance.now() - state.askedAt > ANSWER_MS) {
    say('That question has expired. Please tell me again.', [], 3500);
    setStatus('The robot is waiting for a new instruction.');
  } else if (!yes) answer('no');
  else if (proposals.length === 1) answer(proposals[0]);
  else setStatus(`Say which one: ${proposals.join(' or ')}.`);
  update();
}

function navigate(goal, goalYaw, name, action) {
  hideBubble();
  const start = [state.robot.x, state.robot.y];
  const path = plan(grid, start, goal, pedestrianDiscs(state.peds, world)) || plan(grid, start, goal);
  if (!path) { say(`I can't find a way to ${name}.`, [], 3500); setStatus(`No route to ${name}.`); return; }
  state.nav = { path, goal: nearestFree(grid, goal[0], goal[1]), idx: 1, goalYaw, name, action, t0: performance.now(), travelled: 0, lastCheck: 0, waiting: false, replans: 0 };
  setStatus(`Heading to ${name}, about ${pathLength(path).toFixed(1)} m away.`);
}

function halt(message) {
  state.nav = null;
  if (message) setStatus(message);
}

// ---------------------------------------------------------------- simulation loop
let lastT = performance.now();
function loop(t) {
  const dt = Math.min(0.05, (t - lastT) / 1000);
  lastT = t;
  stepPedestrians(state.peds, state.robot, state.person, world, dt);
  if (state.nav) {
    const step = stepRobot(state.nav, { robot: state.robot, peds: state.peds, person: state.person, grid, world }, dt, t);
    if (step.status) setStatus(step.status);
    if (step.arrived) arrive();
    update();
  }
  renderDynamic();
  requestAnimationFrame(loop);
}

function arrive() {
  const nav = state.nav;
  state.nav = null;
  const secs = (performance.now() - nav.t0) / 1000;
  const what = nav.action === 'come_here' ? 'Here I am.' : nav.action.startsWith('move_') ? 'Done.' : `I'm at ${nav.name}.`;
  say(what, [], 2500);
  setStatus(`Arrived at ${nav.name}: ${nav.travelled.toFixed(1)} m in ${secs.toFixed(1)} s${nav.replans ? `, rerouted ${nav.replans}×` : ''}.`);
  update();
}

// ---------------------------------------------------------------- dynamic rendering
const rot = (a) => (-a * 180) / Math.PI;   // world CCW radians -> SVG degrees (y is flipped)

function renderDynamic() {
  const r = state.robot, h = human();
  ui.robot.setAttribute('transform', `translate(${X(r.x)} ${Y(r.y)}) rotate(${rot(r.heading)})`);
  const mood = state.nav ? EXECUTE : state.preview && !idle(state.preview.obs) ? state.preview.est.decision : '';
  if (mood) ui.robot.dataset.mood = mood; else delete ui.robot.dataset.mood;
  ui.person.setAttribute('transform', `translate(${X(h.x)} ${Y(h.y)}) rotate(${rot(h.heading)})`);
  state.peds.forEach((p, i) => {
    const w = p.axis === 'x' ? 0.4 : 0.3, hh = p.axis === 'x' ? 0.3 : 0.4;
    ui.peds[i].setAttribute('x', X(p.x) - w / 2); ui.peds[i].setAttribute('y', Y(p.y) - hh / 2);
    ui.peds[i].setAttribute('width', w); ui.peds[i].setAttribute('height', hh);
  });

  if (state.nav) {
    const pts = [[r.x, r.y], ...state.nav.path.slice(state.nav.idx)];
    ui.path.setAttribute('points', pts.map(([x, y]) => `${X(x)},${Y(y)}`).join(' '));
    const g = state.nav.path[state.nav.path.length - 1];
    ui.goal.setAttribute('cx', X(g[0])); ui.goal.setAttribute('cy', Y(g[1])); ui.goal.setAttribute('opacity', 1);
  } else {
    ui.path.setAttribute('points', ''); ui.goal.setAttribute('opacity', 0);
  }

  const ray = (line, handle, tip, show) => {
    line.style.display = show ? '' : 'none';
    if (handle) handle.style.display = show && !state.camera ? '' : 'none';
    if (!show) return;
    line.setAttribute('x1', X(h.x)); line.setAttribute('y1', Y(h.y));
    line.setAttribute('x2', X(tip[0])); line.setAttribute('y2', Y(tip[1]));
    if (handle) {
      handle.setAttribute('transform', `translate(${X(tip[0])} ${Y(tip[1])})`);
      handle.setAttribute('aria-valuenow', Math.round(relativeBearing(h, tip) / DEG));
    }
  };
  if (state.camera) {
    ray(ui.handRay, ui.handHandle, state.cameraRays.hand, !!state.cameraRays.hand);
    ray(ui.gazeRay, ui.gazeHandle, state.cameraRays.gaze, !!state.cameraRays.gaze);
  } else {
    ray(ui.handRay, ui.handHandle, state.handTip, state.hand === 'point');
    ray(ui.gazeRay, ui.gazeHandle, state.gazeTip, state.gaze === 'away');
  }
  positionBubble();
}

// ---------------------------------------------------------------- speech bubble
function say(text, options = [], hideAfter = 0, focus = true) {
  const b = $('#bubble');
  dropAnswer();
  state.options = options;
  state.askedAt = performance.now();
  clearTimeout(state.bubbleTimer);
  b.innerHTML = '';
  const p = document.createElement('p'); p.textContent = text; b.append(p);
  if (options.length) {
    const row = document.createElement('div'); row.className = 'options';
    for (const o of options) {
      const btn = document.createElement('button'); btn.type = 'button'; btn.textContent = cap(o);
      btn.addEventListener('click', () => answer(o));
      row.append(btn);
    }
    b.append(row);
  }
  b.hidden = false;
  positionBubble();
  if (options.length && focus) b.querySelector('button').focus({ preventScroll: true });
  if (hideAfter) state.bubbleTimer = setTimeout(hideBubble, hideAfter);
}
function hideBubble() { dropAnswer(); $('#bubble').hidden = true; }

/** A question is leaving the screen: a "go ahead" meant for it must not linger and later read as "move forward". */
function dropAnswer() {
  if (reply() !== null) $('#say').value = '';
}

function positionBubble() {
  const b = $('#bubble');
  if (b.hidden) return;
  const svg = $('#map'), vb = svg.viewBox.baseVal, rect = svg.getBoundingClientRect();
  const ax = (X(state.robot.x) / vb.width) * rect.width, ay = (Y(state.robot.y) / vb.height) * rect.height;
  const half = b.offsetWidth / 2, left = Math.min(Math.max(ax, half + 6), rect.width - half - 6);
  const below = ay - b.offsetHeight - 30 < 0;          // robot near the top edge: open downwards
  b.classList.toggle('below', below);
  b.style.left = `${left}px`;
  b.style.top = `${below ? ay + 6 : ay - 6}px`;
  b.style.setProperty('--arrow', `${ax - left}px`);
}

// ---------------------------------------------------------------- controls
function bindControls() {
  $('#say-form').addEventListener('submit', (e) => { e.preventDefault(); send(); });
  // while an input method is still composing a word (Chinese, Japanese, Korean, Hindi, Vietnamese), wait for the finished word
  $('#say').addEventListener('input', (e) => { if (!e.isComposing) typed(); });
  $('#say').addEventListener('compositionend', typed);
  let saved = null;
  try { saved = localStorage.getItem('cuecordia-lang'); } catch { /* storage unavailable */ }
  if (saved && $(`#lang option[value="${saved}"]`)) $('#lang').value = saved;
  showLanguage();
  $('#lang').addEventListener('change', () => {
    try { localStorage.setItem('cuecordia-lang', $('#lang').value); } catch { /* the choice lasts this visit */ }
    $('#say').value = '';
    ai.turn++;
    if ($('#bubble button')) hideBubble();
    leaveCase(); showLanguage(); update();
  });
  for (const r of document.querySelectorAll('input[name="hand"]')) r.addEventListener('change', () => { setHand(r.value); leaveCase(); signal('click'); });
  for (const r of document.querySelectorAll('input[name="gaze"]')) r.addEventListener('change', () => { setGaze(r.value); leaveCase(); signal('click'); });
  for (const k of ['speech', 'hand', 'face']) {
    $(`#conf-${k}`).addEventListener('input', (e) => { setConf(k, Number(e.target.value)); leaveCase(); });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && (state.nav || !$('#bubble').hidden)) { ai.turn++; halt('Stopped. Waiting for the next instruction.'); hideBubble(); auto.done = ''; }
  });
  window.addEventListener('resize', positionBubble);
  setupTheme();
  setupModel();

  makeDraggable(ui.person, (x, y) => { state.person = clampPoint(x, y); }, 'person');
  makeDraggable(ui.robot, (x, y) => {
    halt(null);
    const [cx, cy] = clampPoint(x, y, true);
    state.robot.x = cx; state.robot.y = cy;
  }, 'robot');
  makeDraggable(ui.handHandle, (x, y) => { state.handTip = clampTip(x, y); }, 'hand');
  makeDraggable(ui.gazeHandle, (x, y) => { state.gazeTip = clampTip(x, y); }, 'gaze');

  // embedded viewers (e.g. sandboxed iframes) refuse camera and microphone, so don't offer them there
  if (window.self !== window.top) { $('.camera').hidden = true; return; }
  setupVoice();
  $('#camera').addEventListener('click', toggleCamera);
}

function clampPoint(x, y, snapFree = false) {
  const { xmin, xmax, ymin, ymax } = world.bounds;
  let p = [Math.min(Math.max(x, xmin + 0.25), xmax - 0.25), Math.min(Math.max(y, ymin + 0.25), ymax - 0.25)];
  if (snapFree) p = nearestFree(grid, p[0], p[1]) || p;
  return snapFree ? p : { x: p[0], y: p[1] };
}
function clampTip(x, y) {
  const { xmin, xmax, ymin, ymax } = world.bounds;
  return [Math.min(Math.max(x, xmin - 0.2), xmax + 0.2), Math.min(Math.max(y, ymin - 0.2), ymax + 0.2)];
}

function makeDraggable(node, onMove, kind) {
  const svg = $('#map');
  const toSvg = (e) => { const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY; return pt.matrixTransform(svg.getScreenCTM().inverse()); };
  let dragging = false;
  node.addEventListener('pointerdown', (e) => { dragging = true; node.setPointerCapture(e.pointerId); e.preventDefault(); leaveCase(); });
  node.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const p = toSvg(e);
    onMove(...toWorld(p.x, p.y));
    if (kind === 'robot') auto.done = '';   // moved by hand: the same instruction should work again
    if (kind === 'hand' || kind === 'gaze') signal('aim'); else update();
  });
  const end = () => { if (dragging) { dragging = false; if (kind === 'robot') { const [x, y] = clampPoint(state.robot.x, state.robot.y, true); state.robot.x = x; state.robot.y = y; } update(); } };
  node.addEventListener('pointerup', end);
  node.addEventListener('pointercancel', end);
  node.addEventListener('keydown', (e) => {
    const step = e.shiftKey ? 0.5 : 0.1;
    const keys = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] };
    if (!keys[e.key]) return;
    e.preventDefault(); leaveCase();
    if (kind === 'hand' || kind === 'gaze') {
      const tip = kind === 'hand' ? state.handTip : state.gazeTip;
      const a = Math.atan2(tip[1] - state.person.y, tip[0] - state.person.x) + (e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? 5 : -5) * DEG;
      const L = Math.hypot(tip[0] - state.person.x, tip[1] - state.person.y);
      const nt = [state.person.x + L * Math.cos(a), state.person.y + L * Math.sin(a)];
      if (kind === 'hand') state.handTip = nt; else state.gazeTip = nt;
    } else if (kind === 'person') {
      state.person = clampPoint(state.person.x + keys[e.key][0], state.person.y + keys[e.key][1]);
    } else {
      halt(null);
      auto.done = '';
      const [x, y] = clampPoint(state.robot.x + keys[e.key][0], state.robot.y + keys[e.key][1], true);
      state.robot.x = x; state.robot.y = y;
    }
    if (kind === 'hand' || kind === 'gaze') signal('aim'); else update();
  });
}

function defaultTip(offsetDeg) {
  const h = human(), a = h.heading + offsetDeg * DEG;
  return clampTip(h.x + 2.4 * Math.cos(a), h.y + 2.4 * Math.sin(a));
}
function setHand(v) {
  state.hand = v;
  if (v === 'point' && !state.handTip) state.handTip = defaultTip(50);
  const r = document.querySelector(`input[name="hand"][value="${v}"]`); if (r) r.checked = true;
  update();
}
function setGaze(v) {
  state.gaze = v;
  if (v === 'away' && !state.gazeTip) state.gazeTip = defaultTip(-45);
  const r = document.querySelector(`input[name="gaze"][value="${v}"]`); if (r) r.checked = true;
  update();
}
function setConf(k, v) {
  state.conf[k] = v;
  const input = $(`#conf-${k}`);
  input.value = v;
  $(`output[for="conf-${k}"]`).textContent = `${Math.round(v * 100)}%`;
  update();
}

function typed() {
  leaveCase();
  const text = $('#say').value;
  dropModelQuestion();
  // some languages put "don't" after the place, so the robot may have set off already: stop it
  if (negates(text, cfg, languageOf(text))) {
    if (state.nav) { halt('Stopped: you said not to. Waiting for the next instruction.'); auto.done = ''; }
    // and no old question stays to be said yes to; a "no" being typed is the answer to it, not a new "don't"
    if ($('#bubble button') && !couldBeNo(text)) { hideBubble(); auto.done = ''; }
  }
  signal('typing');
}

// ---------------------------------------------------------------- language
const language = () => $('#lang').value.slice(0, 2);            // picked: for the microphone and the examples
const languageOf = (text) => detectLanguage(text, locs, cfg, language());   // of the words themselves

function showLanguage() {
  const lang = language(), box = $('#examples');
  box.replaceChildren(...EXAMPLES[lang].go.map((text) => {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = text; b.lang = $('#lang').value;
    b.addEventListener('click', () => { dropModelQuestion(); $('#say').value = text; leaveCase(); signal('click'); $('#say').focus(); });
    return b;
  }));
  $('#say').placeholder = EXAMPLES[lang].go[1];
  $('#lang-note').textContent = languageNote(lang);
}

// ---------------------------------------------------------------- voice and camera (optional)
async function setupVoice() {
  const { attachVoice } = await import('./voice.js');
  $('.mic-tip').hidden = !attachVoice($('#mic'), {
    language: () => $('#lang').value,
    interim: (text) => {
      $('#say').value = text;
      // a stop does not wait for the end of the sentence
      if (state.nav && parseSpeech(text, locs, cfg, 1, languageOf(text)).action === 'stop') {
        halt('Stopped. Waiting for the next instruction.'); say('Stopping.', [], 1800);
      }
      update();
    },
    final: (guesses) => {
      const { transcript, confidence } = chooseAlternative(guesses,
        (t) => parseSpeech(t, locs, cfg, 1, languageOf(t)), (t) => blocksAction(t, cfg, languageOf(t)));
      $('#say').value = transcript;
      if (confidence > 0) setConf('speech', Math.round(confidence * 100) / 100);
      leaveCase(); refreshPreview(); send();
    },
    error: (msg) => setStatus(msg),
  });
}

async function toggleCamera() {
  const btn = $('#camera'), msg = $('#camera-msg');
  if (state.cameraStop) {
    state.cameraStop(); state.cameraStop = null; state.camera = null;
    btn.setAttribute('aria-pressed', 'false'); btn.textContent = 'Use my camera for hand and gaze';
    $('#hand').disabled = false; $('#gaze').disabled = false; msg.textContent = '';
    setHand(state.hand); setGaze(state.gaze);          // back to the choices made by hand
    update();
    return;
  }
  msg.textContent = 'Starting the camera and loading the hand and face models (about 12 MB, once)…';
  try {
    const { startCamera } = await import('./camera.js');
    state.cameraStop = await startCamera($('#video'), (frame) => {
      const h = human();
      const gesture = frame.hand ? classifyGesture(frame.hand, cfg, frame.handScore * state.conf.hand) : noGesture();
      const head = frame.face ? estimateHead(frame.face, cfg, state.conf.face) : noHead();
      state.camera = { gesture, head };
      // show at once which choice the camera sees
      const seen = !gesture.available ? 'none' : gesture.gesture.startsWith('point_') ? 'point' : gesture.gesture;
      const gazing = !head.available ? 'hidden' : Math.abs(head.yaw / DEG) < cfg.head.looking_at_robot_deg ? 'robot' : 'away';
      for (const [name, value] of [['hand', seen], ['gaze', gazing]]) {
        const input = $(`input[name="${name}"][value="${value}"]`);
        if (input) input.checked = true;
      }
      const tipAt = (a) => [h.x + 2.4 * Math.cos(h.heading + a), h.y + 2.4 * Math.sin(h.heading + a)];
      state.cameraRays.hand = gesture.pointing_angle !== null && gesture.available ? tipAt(gesture.pointing_angle) : null;
      state.cameraRays.gaze = head.available && Math.abs(head.yaw / DEG) >= cfg.head.looking_at_robot_deg ? tipAt(head.yaw) : null;
      signal('camera');
    });
    btn.setAttribute('aria-pressed', 'true'); btn.textContent = 'Stop using the camera';
    $('#hand').disabled = true; $('#gaze').disabled = true; leaveCase();
    msg.textContent = 'Face the screen as if it were the robot. Point to your left or right, raise a palm to stop, or show two fingers to call it, as described above. The choice the camera sees lights up.';
  } catch (err) {
    state.camera = null;
    msg.textContent = err && err.name === 'NotAllowedError'
      ? 'Camera access is blocked here. Some embedded viewers never allow it; open this page in its own browser tab, or keep using the controls above.'
      : "The camera or the tracking models couldn't load here. Open this page in its own browser tab, or keep using the controls above.";
    update();
  }
}

// ---------------------------------------------------------------- research cases
function renderCases() {
  const list = $('#case-list');
  const verdictWord = { EXECUTE: 'Goes', CLARIFY: 'Asks first', REJECT: "Won't act" };
  for (const sc of scenarios) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'case'; b.dataset.id = sc.id; b.setAttribute('aria-pressed', 'false');
    b.innerHTML = '<span class="case-title"></span><span class="case-outcome"></span><span class="case-story"></span><span class="case-check" aria-live="polite"></span>';
    b.querySelector('.case-title').textContent = sc.title;
    const out = b.querySelector('.case-outcome');
    out.dataset.decision = sc.expected.decision; out.textContent = verdictWord[sc.expected.decision];
    b.querySelector('.case-story').textContent = sc.story;
    b.addEventListener('click', () => loadCase(sc));
    list.append(b);
  }
}

function loadCase(sc) {
  halt(null); hideBubble();
  if (state.cameraStop) toggleCamera();
  state.person = { x: sc.human[0], y: sc.human[1] };
  state.robot = { x: sc.robot[0], y: sc.robot[1], heading: sc.robot[2] * DEG };
  $('#lang').value = 'en-US'; showLanguage();          // the research cases are written in English
  $('#say').value = sc.speech ? sc.speech.text : '';
  setConf('speech', sc.speech ? sc.speech.confidence : 0.95);
  const h = human();
  const tip = (a) => clampTip(h.x + 2.6 * Math.cos(h.heading + a), h.y + 2.6 * Math.sin(h.heading + a));
  const g = sc.observed.gesture;
  if (g.available && g.pointing_angle !== null) { state.handTip = tip(g.pointing_angle); setHand('point'); setConf('hand', g.confidence); }
  else if (g.available) { setHand(g.gesture); setConf('hand', g.confidence); }
  else { setHand('none'); setConf('hand', 0.9); }
  const hd = sc.observed.head;
  setConf('face', sc.head && sc.head.score !== undefined ? sc.head.score : 0.95);
  if (!hd.available) setGaze('robot');
  else if (Math.abs(hd.yaw / DEG) < cfg.head.looking_at_robot_deg) setGaze('robot');
  else { state.gazeTip = tip(hd.yaw); setGaze('away'); }
  if (!sc.head) setGaze('robot');
  state.activeCase = sc;
  for (const b of document.querySelectorAll('.case')) b.setAttribute('aria-pressed', String(b.dataset.id === sc.id));
  setStatus(`${sc.title}. Watch how the robot responds.`);
  signal('case');
  $('.stage').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
}

function leaveCase() {
  if (!state.activeCase) return;
  state.activeCase = null;
  for (const b of document.querySelectorAll('.case')) b.setAttribute('aria-pressed', 'false');
}

function renderCaseCheck(est) {
  for (const b of document.querySelectorAll('.case')) {
    const check = b.querySelector('.case-check');
    const sc = state.activeCase;
    if (!sc || b.dataset.id !== sc.id) { check.textContent = ''; continue; }
    const e = sc.expected;
    const same = est.decision === e.decision && est.action === e.action && est.target === e.target
      && JSON.stringify(est.options) === JSON.stringify(e.options);
    check.classList.toggle('off', !same);
    check.textContent = same ? '✓ Same decision as the Python reference' : 'Differs from the Python reference';
  }
}

// ---------------------------------------------------------------- results
function addRow(body, cells) {
  const tr = document.createElement('tr');
  cells.forEach((c, i) => { const td = document.createElement(i ? 'td' : 'th'); if (!i) td.scope = 'row'; else td.className = 'num'; td.textContent = c; tr.append(td); });
  body.append(tr);
}
function renderResults() {
  for (const r of results.navigation) {
    addRow($('#nav-results tbody'), [r.label, `${r.reached} of ${r.goals}`, String(r.collisions), String(r.recoveries),
      r.reached > 1 ? `${pyFixed(r.mean_path_ratio, 2)}×` : 'n/a (stuck)']);
  }
  const f = results.fusion, pct = (x, d = 0) => `${pyFixed(x * 100, d)}%`;
  $('#fusion-count').textContent = f.test_scenes.toLocaleString('en-US');
  for (const r of f.rows) {
    addRow($('#fusion-results tbody'), [r.label, pct(r.accuracy), pct(r.wrong_if_always_acting), pct(r.wrong_action, 1), pct(r.asks)]);
  }
  $('#fusion-robot').textContent = `Combining signals helps, and asking prevents most wrong moves at the cost of many questions. `
    + `The robot on this page also asks when words and pointing disagree: it then moves wrongly in ${pct(f.robot.wrong_action, 1)} `
    + `of scenes and asks in ${pct(f.robot.asks)}.`;
  const s = results.slam_map;
  $('#slam-result').textContent = `The map the robot built while driving: ${pyFixed(s.precision * 100, 0)}% of the walls it drew are real, `
    + `it traced ${pyFixed(s.boundary_recall * 100, 0)}% of the real wall and furniture edges, and it explored ${pyFixed(s.free_coverage * 100, 0)}% of the floor.`;
}

// ---------------------------------------------------------------- theme
const SUN = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6 6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4 6 18M18 6l1.4-1.4"/></svg>';
const MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg>';
function setupTheme() {
  const btn = $('#theme'), root = document.documentElement, system = matchMedia('(prefers-color-scheme: dark)');
  const current = () => root.dataset.theme || (system.matches ? 'dark' : 'light');
  const paint = () => {
    const dark = current() === 'dark';
    btn.innerHTML = dark ? SUN : MOON;
    btn.setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
    btn.title = btn.getAttribute('aria-label');
  };
  btn.addEventListener('click', () => {
    root.dataset.theme = current() === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('cuecordia-theme', root.dataset.theme); } catch { /* storage unavailable: theme lasts this visit */ }
    paint();
  });
  system.addEventListener('change', paint);
  paint();
}

// ---------------------------------------------------------------- misc
function setStatus(text) { $('#status').textContent = text; }
function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

main().catch((err) => {
  setStatus(`The demo could not start: ${err.message}. Reload the page to try again.`);
  console.error(err);
});
