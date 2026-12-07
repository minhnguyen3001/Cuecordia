// Movement in the browser preview: the walking people and the robot following its path.
// No DOM here, so the tests can run whole drives.
import { wrap } from './cuecordia.js';
import { nearestReachable, plan } from './planner.js';

export const SPEED = 0.9, TURN = 2.6;     // robot m/s and rad/s (Nav2 in the full sim runs at up to 0.5 m/s)
export const PED_RADIUS = 0.3;

export const STILL_MS = 3000;       // someone who has not moved for this long is something to go around
const STILL_MOVE = 0.1;             // m: smaller shifts do not count as moving
const PASS = 0.28;                  // added to the robot's radius: planned clearance from someone standing still
const HOLD = 0.2;                   // added to the robot's radius: it never moves closer than this (< PASS, room to turn)
const GOAL_SLACK = 0.3;             // a path that ends further from the goal than this has not reached it

export function pedestrianDiscs(peds, world, extra = 0) {
  return peds.map((p) => ({ x: p.x, y: p.y, r: PED_RADIUS + world.robot_radius + extra }));
}

export function stepPedestrians(peds, robot, person, world, dt) {
  for (const p of peds) {
    const pos = p.axis === 'x' ? p.x : p.y;
    if (pos >= p.high) p.dir = -1; else if (pos <= p.low) p.dir = 1;
    const dx = robot.x - p.x, dy = robot.y - p.y;
    const ahead = (p.axis === 'x' ? dx : dy) * p.dir > 0;
    if (ahead && Math.hypot(dx, dy) < world.yield_distance) continue;          // give way to the robot
    if (Math.hypot(person.x - p.x, person.y - p.y) < 0.6 && ((p.axis === 'x' ? person.x - p.x : person.y - p.y) * p.dir > 0)) continue;
    if (p.axis === 'x') p.x += p.dir * p.speed * dt; else p.y += p.dir * p.speed * dt;
  }
}

/** Advance one frame. `env` is { robot, peds, person, grid, world }. Returns { arrived, status }. */
export function stepRobot(nav, env, dt, t) {
  const { robot: r, world } = env;
  nav.goal ??= nav.path[nav.path.length - 1];
  const obstacles = observe(nav, env, t);
  let status = null;
  if (t - nav.lastCheck > 250) {
    nav.lastCheck = t;
    status = reroute(nav, env, obstacles);
  }
  const done = { arrived: false, status };
  if (nav.waiting) return done;

  if (nav.idx >= nav.path.length) {
    if (nav.retreating) { nav.retreating = false; nav.waiting = true; return done; }     // made room: not the goal
    if (nav.goalYaw === null) return { arrived: true, status };
    const err = wrap(nav.goalYaw - r.heading);
    if (Math.abs(err) < 0.05) return { arrived: true, status };
    r.heading = wrap(r.heading + Math.sign(err) * Math.min(Math.abs(err), TURN * dt));
    return done;
  }
  const [tx, ty] = nav.path[nav.idx];
  const d = Math.hypot(tx - r.x, ty - r.y);
  if (d < 0.08) { nav.idx++; return done; }
  const err = wrap(Math.atan2(ty - r.y, tx - r.x) - r.heading);
  r.heading = wrap(r.heading + Math.sign(err) * Math.min(Math.abs(err), TURN * dt));     // may always turn
  const step = Math.min(SPEED * Math.max(0, Math.cos(err)) ** 2 * dt, d);
  const x = r.x + step * Math.cos(r.heading), y = r.y + step * Math.sin(r.heading);
  const collides = obstacles.some((o) => {                 // never move closer to someone who is already too close
    const next = Math.hypot(o.x - x, o.y - y);
    return next < Math.hypot(o.x - r.x, o.y - r.y) && next < (o.still ? world.robot_radius + HOLD : 0.62);
  });
  if (collides) return done;
  r.x = x;
  r.y = y;
  nav.travelled += step;
  return done;
}

/** The walkers and the user, each marked `still` if it has not moved for STILL_MS. */
function observe(nav, { peds, person }, t) {
  nav.seen ??= [];
  const walkers = peds.map((p, i) => {
    const was = nav.seen[i];
    if (!was || Math.hypot(p.x - was.x, p.y - was.y) > STILL_MOVE) nav.seen[i] = { x: p.x, y: p.y, t };
    return { x: p.x, y: p.y, still: t - nav.seen[i].t >= STILL_MS, walker: true };
  });
  return [...walkers, { x: person.x, y: person.y, still: true, walker: false }];
}

/** Check the way ahead and change the path if someone is on it. Returns a new status line or null. */
function reroute(nav, { robot: r, grid, world }, obstacles) {
  const radius = (o) => world.robot_radius + (o.still ? PASS : PED_RADIUS + 0.05);
  const blocked = obstacles.some((o) => nearPath(nav, r, o, 1.6, radius(o) - 0.02));
  if (!blocked && !nav.waiting && !nav.retreating) return null;

  const discs = obstacles.map((o) => ({ x: o.x, y: o.y, r: radius(o) }));
  const toGoal = (ds) => {                      // a path that really ends at the goal, or null
    const p = plan(grid, [r.x, r.y], nav.goal, ds), end = p && p[p.length - 1];
    return end && Math.hypot(end[0] - nav.goal[0], end[1] - nav.goal[1]) <= GOAL_SLACK ? p : null;
  };
  const fresh = toGoal(discs);
  if (fresh) {
    const resumed = nav.waiting || nav.retreating;
    nav.path = fresh; nav.idx = 1; nav.waiting = false; nav.retreating = false;
    if (!blocked) return `Heading to ${nav.name}.`;
    if (!resumed) nav.replans++;
    return `Going around someone on the way to ${nav.name}.`;
  }
  if (nav.retreating) return null;

  // A walker who stopped to give way to the robot never moves while the robot stays close: back off.
  const stopped = obstacles.find((o) => o.walker && o.still && Math.hypot(o.x - r.x, o.y - r.y) < world.yield_distance + 0.1);
  if (stopped) {
    const clear = world.yield_distance + 0.6;
    const spot = nearestReachable(grid, r.x, r.y, discs, (x, y) => Math.hypot(x - stopped.x, y - stopped.y) >= clear);
    const back = spot && plan(grid, [r.x, r.y], spot, discs);
    if (back) {
      nav.path = back; nav.idx = 1; nav.retreating = true; nav.waiting = false; nav.replans++;
      return 'Making room so they can pass.';
    }
  }
  nav.waiting = true;
  const without = (gone) => toGoal(discs.filter((_, i) => obstacles[i].still && !gone(obstacles[i])));
  if (without(() => false)) return `Waiting for someone to pass on the way to ${nav.name}.`;
  return without((o) => !o.walker)          // the user is the one obstacle that is not a walker
    ? `You are standing in the only way to ${nav.name}. Move yourself on the map and the robot will go on.`
    : `Someone is standing in the only way to ${nav.name}. Waiting for them to move.`;
}

function nearPath(nav, robot, p, lookahead, radius) {
  const pts = [[robot.x, robot.y], ...nav.path.slice(nav.idx)];
  let left = lookahead;
  for (let k = 1; k < pts.length && left > 0; k++) {
    const [a, b] = [pts[k - 1], pts[k]];
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]), part = Math.min(L, left);
    const n = Math.max(1, Math.ceil(part / 0.1));
    for (let s = 0; s <= n; s++) {
      const f = (part / Math.max(L, 1e-9)) * (s / n);
      if (Math.hypot(a[0] + (b[0] - a[0]) * f - p.x, a[1] + (b[1] - a[1]) * f - p.y) < radius) return true;
    }
    left -= L;
  }
  return false;
}
