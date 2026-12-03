import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { buildGrid, nearestFree, pathLength, plan, toCell } from '../js/planner.js';

const world = JSON.parse(readFileSync(new URL('../data/world.json', import.meta.url)));
const grid = buildGrid(world, world.robot_radius + 0.12);
const spawn = [world.spawn.x, world.spawn.y];

function assertClear(path) {
  for (let k = 1; k < path.length; k++) {
    const [a, b] = [path[k - 1], path[k]];
    const n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.02));
    for (let s = 0; s <= n; s++) {
      const x = a[0] + ((b[0] - a[0]) * s) / n, y = a[1] + ((b[1] - a[1]) * s) / n;
      const [i, j] = toCell(grid, x, y);
      assert.equal(grid.occ[j * grid.w + i], 0, `path enters inflated obstacle at ${x.toFixed(2)},${y.toFixed(2)}`);
    }
  }
}

test('every destination is reachable from the spawn without touching obstacles', () => {
  for (const loc of world.locations) {
    const p = plan(grid, spawn, loc.pose.slice(0, 2));
    assert.ok(p, `no path to ${loc.key}`);
    assertClear(p);
    const straight = Math.hypot(loc.pose[0] - spawn[0], loc.pose[1] - spawn[1]);
    assert.ok(pathLength(p) >= straight - 0.15, `${loc.key}: path shorter than straight line`);
  }
});

test('kitchen route uses a doorway (goes around the wall)', () => {
  const p = plan(grid, spawn, [1.5, 2.5]);
  assert.ok(p.some(([x, y]) => y > 0.5 && y < 1.5), 'expected a waypoint near the y=1 wall line');
});

test('a disc blocking the only doorway makes the goal unreachable; elsewhere it is routed around', () => {
  // meeting room door spans x 3..4 at y = -1
  assert.equal(plan(grid, spawn, [2.3, -2.8], [{ x: 3.5, y: -1, r: 0.8 }]), null);
  const p = plan(grid, spawn, [2.5, 0.0], [{ x: -1.0, y: -0.5, r: 0.4 }]);
  assert.ok(p);
  for (const [x, y] of p) assert.ok(Math.hypot(x + 1.0, y + 0.5) > 0.4);
});

test('goals inside furniture snap to the nearest free cell', () => {
  const q = nearestFree(grid, -4.5, 2.0);   // centre of the west table
  assert.ok(q && Math.hypot(q[0] + 4.5, q[1] - 2.0) < 1.0);
});
