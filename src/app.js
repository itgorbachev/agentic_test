// Рендерер и взаимодействие. Единственный источник данных — граф из pipeline.js.
import { pipeline, nodeById } from './pipeline.js';
import { buildLayout } from './layout.js';
import { createState, start, tick, decide, reset } from './engine.js';

const SVG_NS = 'http://www.w3.org/2000/svg';
const layout = buildLayout(pipeline);

let state = createState(pipeline);
let inspectorNode = null;
let dockNodeId = null;
let lastTs = 0;
let lastAnnounced = 'idle';
let tickerKey = '';
let lastStatusText = '';
let lastMeta = '';

const $ = (sel) => document.querySelector(sel);
const graphEl = $('#graph');
const edgeLayer = svg('g', { class: 'edges' });
const nodeLayer = svg('g', { class: 'nodes' });
graphEl.append(edgeLayer, nodeLayer);

const edgeEls = new Map();
const nodeEls = new Map();

function svg(tag, attrs = {}) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== null && v !== undefined) el.setAttribute(k, v);
  }
  return el;
}

function svgText(tag, attrs, text) {
  const el = svg(tag, attrs);
  el.textContent = text;
  return el;
}

/* ── Сборка графа ─────────────────────────────────────────────── */

function buildGraph() {
  layout.edges.forEach((e, i) => {
    const g = svg('g', { class: `edge edge--${e.kind}`, 'data-id': e.id, style: `--i:${i}` });
    const line = svg('path', { class: 'edge-line', d: e.d });
    const flow = svg('path', { class: 'edge-flow', d: e.d, id: `flow-${e.id}` });
    const arrow = svg('polygon', { class: 'edge-arrow', points: e.arrow });
    const dots = [0, 1].map(() => svg('circle', { class: 'edge-dot', r: 2.1 }));
    g.append(line, flow, arrow, ...dots);
    if (e.label) g.append(svgText('text', { class: 'edge-label', x: e.labelPos.x, y: e.labelPos.y }, e.label));
    edgeLayer.append(g);
    edgeEls.set(e.id, { g, flow, dots, len: 0, st: '' });
  });

  pipeline.nodes.forEach((n, i) => {
    const geo = layout.nodes[n.id];
    const g = svg('g', {
      class: `node node--${n.kind}`,
      'data-id': n.id,
      transform: `translate(${geo.x} ${geo.y})`,
      style: `--i:${i}`,
      tabindex: 0,
      role: 'button',
      'aria-label': `${n.title}. ${n.kind === 'hitl' ? 'HITL-гейт, решение человека' : 'этап агента'}. Открыть детали`,
    });
    const pop = svg('g', { class: 'node-pop' });
    g.append(pop);

    if (n.kind === 'hitl') {
      pop.append(svg('rect', { class: 'node-hit', x: -52, y: -52, width: 104, height: 104 }));
      pop.append(svg('rect', { class: 'gate-halo', x: -45, y: -45, width: 90, height: 90, rx: 21 }));
      pop.append(svg('rect', { class: 'gate-box', x: -36, y: -36, width: 72, height: 72, rx: 14 }));
      const pause = svg('g', { class: 'gate-pause' });
      pause.append(svg('rect', { x: -7.5, y: -26, width: 5, height: 14, rx: 1.5 }));
      pause.append(svg('rect', { x: 2.5, y: -26, width: 5, height: 14, rx: 1.5 }));
      pop.append(pause);
      const code = svgText('text', { class: 'gate-code', y: 5 }, n.code);
      const badge = svg('g', { class: 'gate-badge', transform: 'translate(31 -31)' });
      const glyph = svgText('text', { class: 'gate-badge-glyph', y: 0 }, '');
      badge.append(svg('circle', { r: 9.5 }), glyph);
      pop.append(code, badge);
      pop.append(svgText('text', { class: 'node-title', y: 59 }, n.title));
      pop.append(svgText('text', { class: 'node-meta', y: 75 }, n.en));
      nodeEls.set(n.id, { g, code, glyph, st: '' });
    } else {
      pop.append(svg('circle', { class: 'node-hit', r: 52 }));
      pop.append(svg('circle', { class: 'node-halo', r: 47 }));
      pop.append(svg('circle', { class: 'node-disc', r: 34 }));
      const prog = svg('circle', {
        class: 'node-progress',
        r: 40,
        pathLength: 100,
        'stroke-dasharray': 100,
        'stroke-dashoffset': 100,
        transform: 'rotate(-90)',
      });
      pop.append(prog);
      pop.append(svgText('text', { class: 'node-code', y: 4 }, n.code));
      const badge = svg('g', { class: 'node-badge', transform: 'translate(30 -30)' });
      const badgeText = svgText('text', { class: 'node-badge-text', y: 0.5 }, '×2');
      badge.append(svg('circle', { r: 9.5 }), badgeText);
      pop.append(badge);
      pop.append(svgText('text', { class: 'node-title', y: 59 }, n.title));
      pop.append(svgText('text', { class: 'node-meta', y: 75 }, `${n.en} · ${n.owner}`));
      nodeEls.set(n.id, { g, prog, badgeText, off: '', st: '' });
    }

    nodeLayer.append(g);
  });
}

/* ── Форматирование ───────────────────────────────────────────── */

const pad2 = (n) => String(n).padStart(2, '0');

function fmtTime(ms) {
  const total = Math.max(0, Math.floor(ms));
  return `${pad2(Math.floor(total / 60000))}:${pad2(Math.floor(total / 1000) % 60)}.${Math.floor((total % 1000) / 100)}`;
}

function fmtClock(ms) {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${pad2(Math.floor(total / 60))}:${pad2(total % 60)}`;
}

/* ── HUD ──────────────────────────────────────────────────────── */

const STATUS_TEXT = {
  idle: 'ОЖИДАНИЕ ЗАПУСКА',
  running: 'ВЫПОЛНЕНИЕ',
  waiting: 'ОЖИДАНИЕ ЧЕЛОВЕКА',
  done: 'ЗАВЕРШЕНО',
  rejected: 'ОТКЛОНЕНО',
};
const RUN_LABEL = {
  idle: 'ЗАПУСТИТЬ',
  running: 'ВЫПОЛНЕНИЕ…',
  waiting: 'ОЖИДАНИЕ РЕШЕНИЯ',
  done: 'НОВЫЙ ЦИКЛ',
  rejected: 'ЗАПУСТИТЬ ЗАНОВО',
};

const statusEl = $('#status');
const statusTextEl = $('#statusText');
const statusMetaEl = $('#statusMeta');
const runBtn = $('#runBtn');
const runLabel = $('#runLabel');
const resetBtn = $('#resetBtn');
const tickerEl = $('#ticker');
const announcer = $('#announcer');
const dockEl = $('#dock');
const inspectorEl = $('#inspector');

function renderHud() {
  const text = STATUS_TEXT[state.status];
  if (statusEl.dataset.status !== state.status) statusEl.dataset.status = state.status;
  if (lastStatusText !== text) {
    lastStatusText = text;
    statusTextEl.textContent = text;
  }
  const meta = `ЦИКЛ ${pad2(state.cycle)} · ИТЕРАЦИЯ ${pad2(state.iteration)} · ${fmtTime(state.elapsed)}`;
  if (lastMeta !== meta) {
    lastMeta = meta;
    statusMetaEl.textContent = meta;
  }
  const label = RUN_LABEL[state.status];
  if (runLabel.textContent !== label) runLabel.textContent = label;
  const disabled = state.status === 'running' || state.status === 'waiting';
  if (runBtn.disabled !== disabled) runBtn.disabled = disabled;
  document.body.classList.toggle('hitl-active', state.status === 'waiting');
}

function renderTicker() {
  const key = `${state.seq}:${state.status}`;
  if (key === tickerKey) return;
  tickerKey = key;
  const evs = state.events.slice(-3);
  if (!evs.length) {
    const li = document.createElement('li');
    li.className = 't-empty';
    li.textContent = 'Конвейер в ожидании запуска';
    tickerEl.replaceChildren(li);
    return;
  }
  tickerEl.replaceChildren(
    ...evs.map((e) => {
      const li = document.createElement('li');
      const t = document.createElement('span');
      t.className = 't-time';
      t.textContent = fmtTime(e.t);
      const x = document.createElement('span');
      x.className = 't-text';
      x.textContent = e.text;
      li.append(t, x);
      return li;
    }),
  );
}

/* ── HITL-док ────────────────────────────────────────────────── */

function renderDock() {
  if (state.status !== 'waiting' || !state.waiting) {
    if (dockNodeId) {
      dockNodeId = null;
      dockEl.hidden = true;
      dockEl.replaceChildren();
    }
    return;
  }
  const id = state.waiting.nodeId;
  if (dockNodeId === id) return;
  dockNodeId = id;
  const n = nodeById.get(id);
  const decisions = pipeline.edges.filter((e) => e.from === id && e.when);
  dockEl.innerHTML = `
    <div class="dock-head">
      <span class="dock-kicker">${n.review.kicker}</span>
      <span class="dock-wait">ОЖИДАНИЕ <span data-wait>00:00</span></span>
    </div>
    <h2 class="dock-title">${n.review.title}</h2>
    <p class="dock-desc">${n.review.description}</p>
    <div class="dock-chips">${n.review.chips.map((c) => `<span class="chip">${c}</span>`).join('')}</div>
    <div class="dock-actions">
      ${decisions
        .map((e) => {
          const cls = e.when === 'approve' ? 'btn-primary' : e.when === 'rework' ? 'btn-outline' : 'btn-danger';
          return `<button type="button" class="btn ${cls}" data-edge="${e.id}"><kbd>${e.key}</kbd>${e.action}</button>`;
        })
        .join('')}
    </div>`;
  dockEl.hidden = false;
  dockEl.classList.remove('is-enter');
  void dockEl.offsetWidth;
  dockEl.classList.add('is-enter');
}

function syncDockTimer() {
  if (dockNodeId) {
    const el = dockEl.querySelector('[data-wait]');
    if (el) el.textContent = fmtClock(state.waitElapsed);
  }
}

/* ── Инспектор ───────────────────────────────────────────────── */

const KIND_LABEL = { stage: 'ЭТАП · АГЕНТ', hitl: 'HITL-ГЕЙТ · ЧЕЛОВЕК', terminal: 'ТЕРМИНАЛ' };
const DECISION_LABEL = { approve: 'СОГЛАСОВАНО', rework: 'ВОЗВРАТ НА ДОРАБОТКУ', reject: 'ОТКЛОНЕНО' };

function statusLabel(n, r) {
  if (r.status === 'done' && n.kind === 'hitl' && r.decision) return DECISION_LABEL[r.decision] ?? 'ЗАВЕРШЁН';
  return { idle: 'ПРОСТОЙ', active: 'ВЫПОЛНЯЕТСЯ', waiting: 'ОЖИДАЕТ ЧЕЛОВЕКА', done: 'ЗАВЕРШЁН', aborted: 'ОСТАНОВЛЕН' }[
    r.status
  ];
}

function openInspector(id) {
  if (!nodeById.has(id)) return;
  inspectorNode = id;
  const n = nodeById.get(id);
  inspectorEl.innerHTML = `
    <button class="ins-close" type="button" aria-label="Закрыть детали">✕</button>
    <p class="ins-kicker">УЗЕЛ ${n.code} / ${n.en}</p>
    <h2 class="ins-title">${n.title}</h2>
    <p class="ins-status" data-ins-status><span class="dot" aria-hidden="true"></span><span data-ins-status-text></span><span class="ins-visits" data-ins-visits></span></p>
    <p class="ins-summary">${n.summary}</p>
    <dl class="ins-grid">
      <div><dt>ТИП</dt><dd>${KIND_LABEL[n.kind]}</dd></div>
      <div><dt>ВЛАДЕЛЕЦ</dt><dd>${n.owner}</dd></div>
      <div><dt>ВХОД</dt><dd>${n.input}</dd></div>
      <div><dt>ВЫХОД</dt><dd>${n.output}</dd></div>
    </dl>
    <div class="ins-log-head"><span>ЖУРНАЛ УЗЛА</span><span data-ins-count></span></div>
    <ol class="ins-log" data-ins-log></ol>`;
  inspectorEl.hidden = false;
  document.body.classList.add('inspector-open');
  syncInspector(true);
}

function closeInspector() {
  if (!inspectorNode) return;
  inspectorNode = null;
  document.body.classList.remove('inspector-open');
  inspectorEl.hidden = true;
}

function syncInspector(force = false) {
  if (!inspectorNode) return;
  const n = nodeById.get(inspectorNode);
  const r = state.nodes[inspectorNode];
  const status = inspectorEl.querySelector('[data-ins-status]');
  if (status) status.dataset.status = r.status === 'done' && n.kind === 'hitl' && r.decision === 'reject' ? 'aborted' : r.status;
  const stText = inspectorEl.querySelector('[data-ins-status-text]');
  if (stText) stText.textContent = statusLabel(n, r);
  const visits = inspectorEl.querySelector('[data-ins-visits]');
  if (visits) visits.textContent = n.kind === 'stage' && r.visits >= 2 ? `· ВИЗИТОВ ${r.visits}` : '';
  const log = inspectorEl.querySelector('[data-ins-log]');
  const evs = state.events.filter((e) => e.nodeId === inspectorNode).slice(-6);
  const key = `${evs.length}:${evs[evs.length - 1]?.seq ?? 0}`;
  if (log && (force || log.dataset.key !== key)) {
    log.dataset.key = key;
    if (!evs.length) {
      const li = document.createElement('li');
      li.className = 't-empty';
      li.textContent = 'Событий пока нет';
      log.replaceChildren(li);
    } else {
      log.replaceChildren(
        ...evs.map((e) => {
          const li = document.createElement('li');
          const t = document.createElement('span');
          t.className = 't-time';
          t.textContent = fmtTime(e.t);
          const x = document.createElement('span');
          x.textContent = e.text;
          li.append(t, x);
          return li;
        }),
      );
    }
    const count = inspectorEl.querySelector('[data-ins-count]');
    if (count) count.textContent = evs.length ? `${evs.length} СОБ.` : '';
  }
}

/* ── Рендер кадра ────────────────────────────────────────────── */

function render(ts) {
  for (const n of pipeline.nodes) {
    const r = state.nodes[n.id];
    const el = nodeEls.get(n.id);
    const key = `${r.status}|${r.decision ?? ''}|${n.kind === 'stage' && r.visits >= 2 ? r.visits : 0}`;
    if (el.st !== key) {
      el.st = key;
      el.g.classList.toggle('is-idle', r.status === 'idle');
      el.g.classList.toggle('is-active', r.status === 'active');
      el.g.classList.toggle('is-done', r.status === 'done');
      el.g.classList.toggle('is-waiting', r.status === 'waiting');
      el.g.classList.toggle('is-aborted', r.status === 'aborted');
      if (n.kind === 'hitl') {
        el.g.dataset.decision = r.decision ?? '';
        el.code.setAttribute('y', r.status === 'waiting' ? 16 : 5);
        el.glyph.textContent = r.decision === 'approve' ? '✓' : r.decision === 'rework' ? '↺' : r.decision === 'reject' ? '×' : '';
      } else {
        el.g.classList.toggle('has-badge', r.visits >= 2);
        if (r.visits >= 2) el.badgeText.textContent = `×${r.visits}`;
      }
    }
    if (r.status === 'active') {
      const off = (100 * (1 - Math.max(0, Math.min(1, r.progress)))).toFixed(1);
      if (el.off !== off) {
        el.off = off;
        el.prog.setAttribute('stroke-dashoffset', off);
      }
    }
  }

  for (const e of layout.edges) {
    const st = state.edges[e.id].status;
    const el = edgeEls.get(e.id);
    if (el.st !== st) {
      el.st = st;
      el.g.classList.toggle('is-active', st === 'active');
      el.g.classList.toggle('is-done', st === 'done');
    }
    if (st === 'active') {
      if (!el.len) el.len = el.flow.getTotalLength();
      for (let k = 0; k < el.dots.length; k++) {
        const phase = ((ts / 950 + k * 0.5) % 1 + 1) % 1;
        const p = el.flow.getPointAtLength(phase * el.len);
        el.dots[k].setAttribute('cx', p.x.toFixed(1));
        el.dots[k].setAttribute('cy', p.y.toFixed(1));
      }
    }
  }

  renderHud();
  renderTicker();
  renderDock();
  syncDockTimer();
  syncInspector();

  if (state.status !== lastAnnounced) {
    lastAnnounced = state.status;
    if (state.status === 'waiting' && state.waiting) {
      announcer.textContent = `Требуется решение человека: ${nodeById.get(state.waiting.nodeId).review.title}`;
    } else if (state.status === 'done') {
      announcer.textContent = 'Конвейер завершён';
    } else if (state.status === 'rejected') {
      announcer.textContent = 'Выпуск отклонён, конвейер остановлен';
    } else if (state.status === 'running') {
      announcer.textContent = 'Конвейер запущен';
    }
  }
}

/* ── Действия ────────────────────────────────────────────────── */

function onRun() {
  const next = start(state, pipeline);
  if (next !== state) state = next;
}

function doDecide(edgeId) {
  const next = decide(state, pipeline, edgeId);
  if (next !== state) state = next;
}

function onReset() {
  state = reset(pipeline);
  closeInspector();
}

runBtn.addEventListener('click', onRun);
resetBtn.addEventListener('click', onReset);

dockEl.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-edge]');
  if (btn) doDecide(btn.dataset.edge);
});

inspectorEl.addEventListener('click', (e) => {
  if (e.target.closest('.ins-close')) closeInspector();
});

graphEl.addEventListener('click', (e) => {
  const g = e.target.closest?.('.node');
  if (g) openInspector(g.dataset.id);
  else closeInspector();
});

document.addEventListener('keydown', (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const onNode = e.target.closest?.('.node');
  if (onNode && (e.key === 'Enter' || e.key === ' ')) {
    e.preventDefault();
    openInspector(onNode.dataset.id);
    return;
  }
  if (e.key === 'Escape') {
    closeInspector();
    return;
  }
  if (e.code === 'Space') {
    e.preventDefault();
    if (!runBtn.disabled) onRun();
    return;
  }
  if (state.status === 'waiting' && state.waiting) {
    const k = e.key.toLowerCase();
    const edge = pipeline.edges.find((ed) => ed.from === state.waiting.nodeId && ed.key?.toLowerCase() === k);
    if (edge) {
      e.preventDefault();
      doDecide(edge.id);
    }
  }
});

/* ── Старт ───────────────────────────────────────────────────── */

buildGraph();

function frame(ts) {
  const dt = lastTs ? Math.min(120, ts - lastTs) : 0;
  lastTs = ts;
  if (dt > 0 && (state.status === 'running' || state.status === 'waiting')) {
    state = tick(state, pipeline, dt);
  }
  render(ts);
  requestAnimationFrame(frame);
}

requestAnimationFrame(frame);
