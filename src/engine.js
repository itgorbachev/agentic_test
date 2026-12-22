// Чистый движок состояний конвейера: без DOM, покрыт тестами в tests/engine.test.mjs.
// Состояние иммутабельно: каждая операция возвращает новый снимок.

function buildIndex(pipeline) {
  const node = new Map(pipeline.nodes.map((n) => [n.id, n]));
  const out = new Map();
  const incoming = new Map();
  const incomingFlow = new Map();
  for (const e of pipeline.edges) {
    if (!out.has(e.from)) out.set(e.from, []);
    out.get(e.from).push(e);
    if (e.to) {
      if (!incoming.has(e.to)) incoming.set(e.to, []);
      incoming.get(e.to).push(e);
      if (e.kind === 'flow') {
        if (!incomingFlow.has(e.to)) incomingFlow.set(e.to, []);
        incomingFlow.get(e.to).push(e);
      }
    }
  }
  return { pipeline, node, out, incoming, incomingFlow };
}

function freshNodes(pipeline) {
  const nodes = {};
  for (const n of pipeline.nodes) {
    nodes[n.id] = { status: 'idle', visits: 0, remaining: 0, progress: 0, decision: null };
  }
  return nodes;
}

function freshEdges(pipeline) {
  const edges = {};
  for (const e of pipeline.edges) edges[e.id] = { status: 'idle' };
  return edges;
}

function ev(draft, kind, text, extra = {}) {
  draft.seq += 1;
  draft.events.push({ seq: draft.seq, t: Math.round(draft.elapsed), kind, text, ...extra });
}

export function createState(pipeline) {
  return {
    status: 'idle', // idle | running | waiting | done | rejected
    cycle: 1,
    iteration: 0,
    elapsed: 0,
    waitElapsed: 0,
    nodes: freshNodes(pipeline),
    edges: freshEdges(pipeline),
    arrivals: {},
    waiting: null,
    events: [],
    seq: 0,
  };
}

export function reset(pipeline) {
  return createState(pipeline);
}

function activate(draft, idx, nodeId, viaEdgeId) {
  const n = idx.node.get(nodeId);
  const r = draft.nodes[nodeId];
  if (!n || !r) return;
  if (viaEdgeId) draft.edges[viaEdgeId].status = 'active';

  if (n.kind === 'hitl') {
    r.status = 'waiting';
    r.decision = null;
    draft.status = 'waiting';
    draft.waiting = { nodeId };
    draft.waitElapsed = 0;
    ev(draft, 'hitl', `${n.code} ${n.title}: ожидание решения человека`, { nodeId });
    return;
  }

  r.status = 'active';
  r.visits += 1;
  r.remaining = n.duration;
  r.progress = 0;
  r.decision = null;
  ev(draft, 'start', `${n.code} ${n.title}: выполняется`, { nodeId });
}

function resetSubgraph(draft, idx, startId) {
  // Сбрасываем цель возврата и всё, что достижимо вперёд по основным переходам.
  const set = new Set([startId]);
  const queue = [startId];
  while (queue.length) {
    const cur = queue.shift();
    for (const e of idx.out.get(cur) ?? []) {
      if (e.kind === 'rework' || e.kind === 'feedback' || e.kind === 'abort') continue;
      if (!e.to) continue;
      if (!set.has(e.to)) {
        set.add(e.to);
        queue.push(e.to);
      }
    }
  }
  for (const id of set) {
    const r = draft.nodes[id];
    r.status = 'idle';
    r.remaining = 0;
    r.progress = 0;
    r.decision = null;
    delete draft.arrivals[id];
  }
  for (const e of idx.pipeline.edges) {
    if ((e.from && set.has(e.from)) || (e.to && set.has(e.to))) draft.edges[e.id].status = 'idle';
  }
  return set;
}

function followEdge(draft, idx, edge, sourceTitle) {
  if (edge.kind === 'feedback') return;
  if (!edge.to) return;
  const target = idx.node.get(edge.to);

  if (edge.kind === 'rework') {
    draft.iteration += 1;
    resetSubgraph(draft, idx, edge.to);
    ev(draft, 'rework', `${sourceTitle} → ${target.title}: возврат на доработку`, {
      nodeId: edge.to,
      edgeId: edge.id,
    });
    draft.edges[edge.id].status = 'active';
    activate(draft, idx, edge.to, edge.id);
    return;
  }

  // Узел-джойн (HITL-гейт с несколькими входящими ветками) ждёт все ветки.
  const incomingFlow = idx.incomingFlow.get(edge.to) ?? [];
  if (incomingFlow.length > 1) {
    const arrived = draft.arrivals[edge.to] ?? (draft.arrivals[edge.to] = []);
    if (!arrived.includes(edge.id)) arrived.push(edge.id);
    draft.edges[edge.id].status = 'active';
    if (arrived.length === incomingFlow.length) {
      delete draft.arrivals[edge.to];
      activate(draft, idx, edge.to, edge.id);
    }
    return;
  }

  activate(draft, idx, edge.to, edge.id);
}

function completeNode(draft, idx, nodeId) {
  const n = idx.node.get(nodeId);
  const r = draft.nodes[nodeId];
  r.status = 'done';
  r.progress = 1;
  r.remaining = 0;
  for (const e of idx.incoming.get(nodeId) ?? []) {
    if (draft.edges[e.id].status === 'active') draft.edges[e.id].status = 'done';
  }

  const outcome = idx.pipeline.outcomes?.[nodeId]?.(r, draft) ?? 'pass';
  ev(
    draft,
    'complete',
    `${n.code} ${n.title}: завершено${outcome === 'fail' ? ' · проверка не пройдена' : ''}`,
    { nodeId, outcome },
  );

  const next = (idx.out.get(nodeId) ?? []).filter(
    (e) => e.kind !== 'feedback' && (!e.when || e.when === outcome),
  );
  for (const e of next) followEdge(draft, idx, e, n.title);
}

export function start(state, pipeline) {
  if (state.status === 'rejected') return start(reset(pipeline), pipeline);
  if (state.status !== 'idle' && state.status !== 'done') return state;

  const idx = buildIndex(pipeline);
  const d = structuredClone(state);

  if (d.status === 'done') {
    d.cycle += 1;
    d.iteration = 0;
    d.elapsed = 0;
    d.waitElapsed = 0;
    d.arrivals = {};
    d.waiting = null;
    d.nodes = freshNodes(pipeline);
    d.edges = freshEdges(pipeline);
    const feedback = pipeline.edges.find((e) => e.kind === 'feedback');
    if (feedback) d.edges[feedback.id].status = 'active';
    ev(d, 'cycle', `Цикл ${String(d.cycle).padStart(2, '0')}: обратная связь возвращается в БРИФ`, {});
  } else {
    ev(d, 'cycle', 'Конвейер запущен', {});
  }

  d.status = 'running';
  activate(d, idx, 'intake', null);
  return d;
}

export function tick(state, pipeline, dtMs) {
  if (state.status === 'idle' || state.status === 'done' || state.status === 'rejected') return state;
  const dt = Math.max(0, dtMs);
  const d = structuredClone(state);
  const idx = buildIndex(pipeline);

  d.elapsed += dt;
  if (d.status === 'waiting') {
    d.waitElapsed += dt;
    return d;
  }

  const completed = [];
  for (const n of pipeline.nodes) {
    const r = d.nodes[n.id];
    if (r.status !== 'active') continue;
    r.remaining -= dt;
    r.progress = Math.min(1, Math.max(0, 1 - r.remaining / n.duration));
    if (r.remaining <= 0) {
      r.remaining = 0;
      r.progress = 1;
      completed.push(n.id);
    }
  }

  for (const id of completed) {
    // Ветку могли сбросить другой веткой в этом же тике (провал тестов) — пропускаем устаревшее завершение.
    if (d.nodes[id].status !== 'active') continue;
    completeNode(d, idx, id);
    if (d.status !== 'running') break;
  }

  if (d.status === 'running') {
    const stillActive = pipeline.nodes.some((n) => d.nodes[n.id].status === 'active');
    if (!stillActive && !d.waiting) {
      d.status = 'done';
      ev(d, 'done', 'Конвейер завершён: изменение в проде, метрики собраны', {});
    }
  }
  return d;
}

export function decide(state, pipeline, edgeId) {
  if (state.status !== 'waiting' || !state.waiting) return state;
  const gateId = state.waiting.nodeId;
  const edge = pipeline.edges.find((e) => e.id === edgeId);
  if (!edge || edge.from !== gateId) return state;

  const idx = buildIndex(pipeline);
  const d = structuredClone(state);
  const gate = idx.node.get(gateId);
  const dEdge = idx.pipeline.edges.find((e) => e.id === edgeId);

  d.nodes[gateId].status = 'done';
  d.nodes[gateId].decision = edge.when;
  for (const e of idx.incoming.get(gateId) ?? []) {
    if (d.edges[e.id].status === 'active') d.edges[e.id].status = 'done';
  }
  d.waiting = null;
  d.waitElapsed = 0;
  d.status = 'running';

  if (edge.kind === 'abort' || !edge.to) {
    ev(d, 'decision', `${gate.title}: ${(edge.action ?? edge.label).toLowerCase()}`, {
      nodeId: gateId,
      edgeId: edge.id,
    });
    d.status = 'rejected';
    ev(d, 'reject', 'Выпуск отклонён человеком. Конвейер остановлен.', { nodeId: gateId });
    return d;
  }

  const target = idx.node.get(edge.to);
  if (edge.kind === 'rework') {
    d.iteration += 1;
    resetSubgraph(d, idx, edge.to);
    ev(d, 'decision', `${gate.title}: ${(edge.action ?? edge.label).toLowerCase()} → ${target.title}`, {
      nodeId: edge.to,
      edgeId: edge.id,
    });
    d.edges[dEdge.id].status = 'active';
    activate(d, idx, edge.to, edge.id);
    return d;
  }

  ev(d, 'decision', `${gate.title}: ${(edge.action ?? edge.label).toLowerCase()} → ${target.title}`, {
    nodeId: target.id,
    edgeId: edge.id,
  });
  d.edges[dEdge.id].status = 'active';
  activate(d, idx, edge.to, edge.id);
  return d;
}
