// Геометрия графа: координаты узлов, SVG-пути рёбер, позиции подписей и стрелок.
// Никаких ручных координат в разметке — всё выводится из pipeline.layout и описаний route.

const HALF = { stage: 34, hitl: 36, terminal: 16 };
const CORNER = 14;

function anchor(n, side) {
  switch (side) {
    case 'right':
      return { x: n.x + n.half, y: n.y };
    case 'left':
      return { x: n.x - n.half, y: n.y };
    case 'top':
      return { x: n.x, y: n.y - n.half };
    case 'bottom':
      return { x: n.x, y: n.y + n.half };
    default:
      throw new Error(`unknown side: ${side}`);
  }
}

function curveGeo(a, b) {
  const p0 = anchor(a, 'right');
  const p3 = anchor(b, 'left');
  const dx = p3.x - p0.x;
  const p1 = { x: p0.x + dx * 0.5, y: p0.y };
  const p2 = { x: p3.x - dx * 0.5, y: p3.y };
  const d = `M ${p0.x} ${p0.y} C ${p1.x} ${p1.y} ${p2.x} ${p2.y} ${p3.x} ${p3.y}`;
  const labelPos = {
    x: (p0.x + 3 * p1.x + 3 * p2.x + p3.x) / 8,
    y: (p0.y + 3 * p1.y + 3 * p2.y + p3.y) / 8,
  };
  const arrow = arrowGeo(p3, { x: p3.x - p2.x, y: p3.y - p2.y });
  return { d, labelPos, arrow };
}

function roundedPolyline(points) {
  const pts = points.filter((p, i) => i === 0 || Math.abs(p.x - points[i - 1].x) + Math.abs(p.y - points[i - 1].y) > 0.5);
  let d = `M ${pts[0].x} ${pts[0].y}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const prev = pts[i - 1];
    const cur = pts[i];
    const next = pts[i + 1];
    const l1 = Math.hypot(cur.x - prev.x, cur.y - prev.y);
    const l2 = Math.hypot(next.x - cur.x, next.y - cur.y);
    const r = Math.min(CORNER, l1 * 0.45, l2 * 0.45);
    const u1 = { x: (cur.x - prev.x) / l1, y: (cur.y - prev.y) / l1 };
    const u2 = { x: (next.x - cur.x) / l2, y: (next.y - cur.y) / l2 };
    const a = { x: cur.x - u1.x * r, y: cur.y - u1.y * r };
    const b = { x: cur.x + u2.x * r, y: cur.y + u2.y * r };
    d += ` L ${a.x} ${a.y} Q ${cur.x} ${cur.y} ${b.x} ${b.y}`;
  }
  const last = pts[pts.length - 1];
  d += ` L ${last.x} ${last.y}`;
  return { d, pts };
}

function orthoGeo(a, b, route) {
  const start = anchor(a, route.from);
  const end = anchor(b, route.to);
  const points = [start];
  if (route.from === 'top' || route.from === 'bottom') {
    points.push({ x: start.x, y: route.y });
    if (route.to === 'top' || route.to === 'bottom') {
      points.push({ x: end.x, y: route.y });
      points.push(end);
    } else {
      points.push({ x: end.x, y: route.y });
      points.push(end);
    }
  } else {
    throw new Error(`unsupported ortho route: ${route.from} → ${route.to}`);
  }
  const { d, pts } = roundedPolyline(points);

  // Подпись — на середине самого длинного горизонтального сегмента.
  let best = null;
  for (let i = 1; i < pts.length; i++) {
    const p = pts[i - 1];
    const q = pts[i];
    if (Math.abs(p.y - q.y) < 0.5) {
      const len = Math.abs(q.x - p.x);
      if (!best || len > best.len) best = { len, x: (p.x + q.x) / 2, y: p.y };
    }
  }
  const labelPos = best ? { x: best.x, y: best.y } : { x: end.x, y: end.y };
  const before = pts[pts.length - 2];
  const arrow = arrowGeo(end, { x: end.x - before.x, y: end.y - before.y });
  return { d, labelPos, arrow };
}

function arrowGeo(tip, dir) {
  const len = Math.hypot(dir.x, dir.y) || 1;
  const u = { x: dir.x / len, y: dir.y / len };
  const n = { x: -u.y, y: u.x };
  const size = 8;
  const half = 3.8;
  const base = { x: tip.x - u.x * size, y: tip.y - u.y * size };
  const l = { x: base.x + n.x * half, y: base.y + n.y * half };
  const r = { x: base.x - n.x * half, y: base.y - n.y * half };
  return `${tip.x.toFixed(1)},${tip.y.toFixed(1)} ${l.x.toFixed(1)},${l.y.toFixed(1)} ${r.x.toFixed(1)},${r.y.toFixed(1)}`;
}

export function buildLayout(pipeline) {
  const L = pipeline.layout;
  const nodes = {};
  for (const n of pipeline.nodes) {
    const half = HALF[n.kind] ?? HALF.stage;
    nodes[n.id] = {
      x: L.marginX + n.col * L.colGap,
      y: L.centerY + n.row * L.rowGap,
      half,
    };
  }

  const edges = [];
  for (const e of pipeline.edges) {
    if (!e.to) continue; // решение без перехода (отклонить) не рисуется как ребро
    const a = nodes[e.from];
    const b = nodes[e.to];
    const geo = e.route?.type === 'ortho' ? orthoGeo(a, b, e.route) : curveGeo(a, b);
    edges.push({
      id: e.id,
      from: e.from,
      to: e.to,
      kind: e.kind,
      label: e.label ?? '',
      d: geo.d,
      labelPos: geo.labelPos,
      arrow: geo.arrow,
    });
  }

  return { width: L.width, height: L.height, nodes, edges };
}
