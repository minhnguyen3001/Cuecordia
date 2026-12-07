// Lightweight navigation preview for the browser: occupancy grid from the world layout,
// obstacle inflation, A* with a clearance cost, and line-of-sight smoothing.
// This stands in for Nav2 on the website only; the ROS 2 stack runs the real planner and controller.

export const RES = 0.1;            // m per cell
const SQRT2 = Math.SQRT2;

export function buildGrid(world, inflation) {
  const { xmin, xmax, ymin, ymax } = world.bounds;
  const w = Math.round((xmax - xmin) / RES), h = Math.round((ymax - ymin) / RES);
  const occ = new Uint8Array(w * h);
  const boxes = [
    ...world.walls.map((s) => ({
      x0: Math.min(s.x1, s.x2) - world.wall_thickness / 2, x1: Math.max(s.x1, s.x2) + world.wall_thickness / 2,
      y0: Math.min(s.y1, s.y2) - world.wall_thickness / 2, y1: Math.max(s.y1, s.y2) + world.wall_thickness / 2 })),
    ...world.furniture.map((f) => ({ x0: f.x - f.w / 2, x1: f.x + f.w / 2, y0: f.y - f.h / 2, y1: f.y + f.h / 2 })),
  ];
  const grid = { w, h, xmin, ymin, occ, cost: new Float32Array(w * h), inflation, boxes };
  for (let j = 0; j < h; j++) {
    for (let i = 0; i < w; i++) {
      const [x, y] = cellCenter(grid, i, j);
      let d = Infinity;
      for (const b of boxes) d = Math.min(d, Math.hypot(Math.max(b.x0 - x, 0, x - b.x1), Math.max(b.y0 - y, 0, y - b.y1)));
      const k = j * w + i;
      if (d <= inflation) occ[k] = 1;
      else grid.cost[k] = 2.0 * Math.max(0, 0.6 - (d - inflation)) / 0.6;   // prefer the middle of corridors
    }
  }
  return grid;
}

export const cellCenter = (g, i, j) => [g.xmin + (i + 0.5) * RES, g.ymin + (j + 0.5) * RES];
export const toCell = (g, x, y) => [Math.floor((x - g.xmin) / RES), Math.floor((y - g.ymin) / RES)];
const inside = (g, i, j) => i >= 0 && j >= 0 && i < g.w && j < g.h;

/** Blocked cells: static obstacles plus discs (dynamic obstacles) passed in. */
function blockedFn(g, discs) {
  return (i, j) => {
    if (!inside(g, i, j) || g.occ[j * g.w + i]) return true;
    if (!discs.length) return false;
    const [x, y] = cellCenter(g, i, j);
    return discs.some((d) => Math.hypot(x - d.x, y - d.y) <= d.r);
  };
}

/** Nearest free cell centre to (x, y) by breadth-first search, or null. */
export function nearestFree(g, x, y, discs = []) {
  const blocked = blockedFn(g, discs);
  const [si, sj] = toCell(g, x, y);
  const seen = new Uint8Array(g.w * g.h);
  const q = [[Math.min(Math.max(si, 0), g.w - 1), Math.min(Math.max(sj, 0), g.h - 1)]];
  seen[q[0][1] * g.w + q[0][0]] = 1;
  for (let head = 0; head < q.length; head++) {
    const [i, j] = q[head];
    if (!blocked(i, j)) return cellCenter(g, i, j);
    for (const [di, dj] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const ni = i + di, nj = j + dj;
      if (inside(g, ni, nj) && !seen[nj * g.w + ni]) { seen[nj * g.w + ni] = 1; q.push([ni, nj]); }
    }
  }
  return null;
}

/** Closest cell that can be driven to from (x, y) and passes `ok`, or null. */
export function nearestReachable(g, x, y, discs, ok) {
  const blocked = blockedFn(g, discs), start = nearestFree(g, x, y, discs);
  if (!start) return null;
  const q = [toCell(g, start[0], start[1])], seen = new Set([q[0].join()]);
  for (let head = 0; head < q.length; head++) {
    const [i, j] = q[head];
    if (ok(...cellCenter(g, i, j))) return cellCenter(g, i, j);
    for (const [di, dj] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const n = [i + di, j + dj];
      if (!blocked(...n) && !seen.has(n.join())) { seen.add(n.join()); q.push(n); }
    }
  }
  return null;
}

/** A* from start to goal (world coords). Returns a smoothed list of [x, y] or null if unreachable. */
export function plan(g, start, goal, discs = []) {
  const blocked = blockedFn(g, discs);
  const s = nearestFree(g, start[0], start[1], discs), t = nearestFree(g, goal[0], goal[1], discs);
  if (!s || !t) return null;
  const [si, sj] = toCell(g, s[0], s[1]), [ti, tj] = toCell(g, t[0], t[1]);
  const n = g.w * g.h, gScore = new Float32Array(n).fill(Infinity), came = new Int32Array(n).fill(-1);
  const closed = new Uint8Array(n);
  const heap = new MinHeap();
  const hfun = (i, j) => { const dx = Math.abs(i - ti), dy = Math.abs(j - tj); return dx + dy + (SQRT2 - 2) * Math.min(dx, dy); };
  const sk = sj * g.w + si, tk = tj * g.w + ti;
  gScore[sk] = 0; heap.push(hfun(si, sj), sk);
  while (heap.size) {
    const k = heap.pop();
    if (k === tk) break;
    if (closed[k]) continue;
    closed[k] = 1;
    const i = k % g.w, j = (k / g.w) | 0;
    for (let dj = -1; dj <= 1; dj++) {
      for (let di = -1; di <= 1; di++) {
        if (!di && !dj) continue;
        const ni = i + di, nj = j + dj;
        if (blocked(ni, nj)) continue;
        if (di && dj && (blocked(i + di, j) || blocked(i, j + dj))) continue;   // no corner cutting
        const nk = nj * g.w + ni;
        const step = (di && dj ? SQRT2 : 1) * (1 + g.cost[nk]);
        const cand = gScore[k] + step;
        if (cand < gScore[nk]) { gScore[nk] = cand; came[nk] = k; heap.push(cand + hfun(ni, nj), nk); }
      }
    }
  }
  if (sk !== tk && came[tk] < 0) return null;
  const cells = [];
  for (let k = tk; k !== -1; k = k === sk ? -1 : came[k]) cells.push(k);
  cells.reverse();
  const pts = cells.map((k) => cellCenter(g, k % g.w, (k / g.w) | 0));
  return smooth(g, [start, ...pts.slice(1, -1), goal].map((p, idx, arr) => (idx === arr.length - 1 ? t : idx === 0 ? s : p)), blocked);
}

/** Keep only waypoints needed for straight, collision-free (and clearance-respecting) segments. */
function smooth(g, pts, blocked) {
  if (pts.length <= 2) return pts;
  const out = [pts[0]];
  let anchor = 0;
  for (let k = 2; k < pts.length; k++) {
    if (!clearLine(g, pts[anchor], pts[k], blocked)) { out.push(pts[k - 1]); anchor = k - 1; }
  }
  out.push(pts[pts.length - 1]);
  return out;
}

function clearLine(g, a, b, blocked) {
  const L = Math.hypot(b[0] - a[0], b[1] - a[1]);
  const steps = Math.max(1, Math.ceil(L / 0.01));   // 1 cm samples: no corner clipping between samples
  for (let s = 0; s <= steps; s++) {
    const x = a[0] + ((b[0] - a[0]) * s) / steps, y = a[1] + ((b[1] - a[1]) * s) / steps;
    const [i, j] = toCell(g, x, y);
    if (blocked(i, j)) return false;   // inflation already keeps the robot's radius plus a margin off obstacles
  }
  return true;
}

export const pathLength = (p) => p.slice(1).reduce((acc, q, i) => acc + Math.hypot(q[0] - p[i][0], q[1] - p[i][1]), 0);

class MinHeap {
  constructor() { this.k = []; this.v = []; }
  get size() { return this.k.length; }
  push(key, val) {
    const k = this.k, v = this.v; let i = k.length; k.push(key); v.push(val);
    while (i > 0) { const p = (i - 1) >> 1; if (k[p] <= key) break; k[i] = k[p]; v[i] = v[p]; i = p; }
    k[i] = key; v[i] = val;
  }
  pop() {
    const k = this.k, v = this.v, top = v[0], lk = k.pop(), lv = v.pop();
    if (k.length) {
      let i = 0;
      for (;;) {
        let c = 2 * i + 1; if (c >= k.length) break;
        if (c + 1 < k.length && k[c + 1] < k[c]) c++;
        if (k[c] >= lk) break;
        k[i] = k[c]; v[i] = v[c]; i = c;
      }
      k[i] = lk; v[i] = lv;
    }
    return top;
  }
}
