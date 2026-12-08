import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { stepPedestrians, stepRobot } from '../js/drive.js';
import { buildGrid, plan } from '../js/planner.js';

const world = JSON.parse(readFileSync(new URL('../data/world.json', import.meta.url)));
const grid = buildGrid(world, world.robot_radius + 0.12);
const place = (key) => world.locations.find((l) => l.key === key).pose.slice(0, 2);
const FAR = { x: 5.5, y: -3.5 };          // the user, out of the way
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

/** Run the page's loop at 30 frames a second until arrival or `seconds`; returns what happened. */
function drive(from, to, peds, { person = FAR, seconds = 60 } = {}) {
  const env = { robot: { x: from[0], y: from[1], heading: Math.PI / 2 }, peds: peds.map((p) => ({ ...p })), person, grid, world };
  const nav = { path: plan(grid, from, to), idx: 1, goalYaw: null, name: 'the goal', lastCheck: 0, waiting: false, replans: 0, travelled: 0 };
  const out = { arrived: false, seconds: 0, closest: Infinity, statuses: [], env };
  for (let i = 1; i <= seconds * 30 && !out.arrived; i++) {
    stepPedestrians(env.peds, env.robot, env.person, env.world, 1 / 30);
    const step = stepRobot(nav, env, 1 / 30, (i * 1000) / 30);
    for (const o of [...env.peds, env.person]) out.closest = Math.min(out.closest, dist(env.robot, o));
    if (step.status && out.statuses.at(-1) !== step.status) out.statuses.push(step.status);
    out.arrived = step.arrived;
    out.seconds = i / 30;
  }
  return out;
}

const still = (x, y) => ({ axis: 'x', x, y, low: x, high: x, speed: 0, dir: 1 });
const walker = (x, y) => ({ ...world.pedestrians[0], x, y, dir: 1 });

test('no stand-off with a walker who stopped by the only door to give way', () => {
  const run = drive([-2.1, -0.25], place('table_right'), [walker(-2.81, world.pedestrians[0].y)]);
  assert.ok(run.arrived, `stuck after ${run.seconds} s: ${run.statuses.at(-1)}`);
  assert.ok(run.seconds < 30);
  assert.ok(run.closest >= 0.4, `came within ${run.closest.toFixed(2)} m`);
});

test('a person standing still in open space is driven around after about 3 seconds', () => {
  const run = drive([-4.5, -2.5], [0.0, -2.5], [still(-2.25, -2.5)]);
  assert.ok(run.arrived, `stuck: ${run.statuses.at(-1)}`);
  assert.ok(run.closest >= 0.4, `came within ${run.closest.toFixed(2)} m`);
});

test('someone standing in the only doorway: the robot says so, keeps its distance, and goes once they leave', () => {
  const blocker = still(-3.0, 1.0);
  const run = drive([-3.0, -1.5], place('living_room'), [blocker], { seconds: 20 });
  assert.ok(!run.arrived);
  assert.ok(run.closest >= 0.4, `came within ${run.closest.toFixed(2)} m`);
  assert.match(run.statuses.at(-1), /^Someone is standing in the only way/);
  const after = drive([run.env.robot.x, run.env.robot.y], place('living_room'), []);
  assert.ok(after.arrived);
});

test('the user standing on the route is driven around, not through', () => {
  const run = drive([-4.5, -2.5], [0.0, -2.5], [], { person: { x: -2.25, y: -2.5 } });
  assert.ok(run.arrived, `stuck: ${run.statuses.at(-1)}`);
  assert.ok(run.closest >= 0.4, `came within ${run.closest.toFixed(2)} m`);
});

test('every destination is reached with the walkers moving, from many starting moments', () => {
  const failures = [];
  for (const loc of world.locations) {
    for (let x = -4; x <= 4; x += 0.5) {
      const run = drive(place('home'), loc.pose.slice(0, 2), [walker(x, world.pedestrians[0].y), { ...world.pedestrians[1], dir: 1 }]);
      if (!run.arrived && loc.key !== 'home') failures.push(`${loc.key} walker at ${x}: ${run.statuses.at(-1)}`);
    }
  }
  assert.deepEqual(failures, []);
});

test('the user standing in a doorway or on the destination is reported as standing there', () => {
  for (const [user, goal] of [[{ x: 3.45, y: -1.15 }, 'meeting_room'], [{ x: -2.25, y: 2.15 }, 'table_right']]) {
    const run = drive([-0.45, -1.45], place(goal), [], { person: user, seconds: 30 });
    assert.ok(!run.arrived);
    assert.match(run.statuses.at(-1), /^You are standing in the only way/, goal);
    assert.ok(run.closest >= 0.4, `came within ${run.closest.toFixed(2)} m`);
  }
});
