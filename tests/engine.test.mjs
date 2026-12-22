import test from 'node:test';
import assert from 'node:assert/strict';
import { pipeline, nodeById } from '../src/pipeline.js';
import { createState, start, tick, decide, reset } from '../src/engine.js';

const step = (s, ms) => tick(s, pipeline, ms);

function runTo(state, predicate, limit = 60000, dt = 100) {
  let s = state;
  for (let t = 0; t < limit; t += dt) {
    if (predicate(s)) return s;
    s = step(s, dt);
  }
  throw new Error('pipeline did not reach the expected state in time');
}

function toSpecGate(state) {
  return runTo(state, (s) => s.status === 'waiting' && s.waiting?.nodeId === 'gate-spec');
}

function toReleaseGate(state) {
  const s = toSpecGate(state);
  let d = decide(s, pipeline, 'gate-spec-approve');
  return runTo(d, (x) => x.status === 'waiting' && x.waiting?.nodeId === 'gate-release' && x.iteration >= 1);
}

test('старт запускает intake, остальные узлы ждут', () => {
  const s0 = createState(pipeline);
  assert.equal(s0.status, 'idle');
  const s = start(s0, pipeline);
  assert.equal(s.status, 'running');
  assert.equal(s.nodes.intake.status, 'active');
  assert.equal(s.nodes.spec.status, 'idle');
  assert.equal(s0.status, 'idle', 'исходное состояние не мутируется');
});

test('H1 останавливает конвейер и ждёт человека', () => {
  let s = runTo(start(createState(pipeline), pipeline), (x) => x.status === 'waiting');
  assert.equal(s.waiting.nodeId, 'gate-spec');
  assert.equal(s.nodes['gate-spec'].status, 'waiting');
  assert.equal(s.nodes.spec.status, 'done');
  assert.equal(s.edges['spec-gate'].status, 'active');
  assert.equal(s.nodes.design.status, 'idle');

  const before = s;
  s = step(s, 5000);
  assert.equal(s.nodes.design.status, 'idle', 'пока человек не решил, этапы не двигаются');
  assert.equal(s.waitElapsed, 5000);
  assert.equal(s.iteration, 0);
  assert.equal(decide(s, pipeline, 'gate-release-approve'), s, 'чужое ребро игнорируется');

  s = decide(s, pipeline, 'gate-spec-approve');
  assert.equal(s.status, 'running');
  assert.equal(s.waiting, null);
  assert.equal(s.nodes['gate-spec'].status, 'done');
  assert.equal(s.nodes['gate-spec'].decision, 'approve');
  assert.equal(s.nodes.design.status, 'active');
  assert.equal(s.edges['gate-spec-approve'].status, 'active');
  assert.equal(s.edges['spec-gate'].status, 'done');
  assert.equal(before.nodes.design.status, 'idle');
});

test('H1 «на доработку» возвращает на spec и считает итерацию', () => {
  let s = toSpecGate(start(createState(pipeline), pipeline));
  s = decide(s, pipeline, 'gate-spec-rework');
  assert.equal(s.iteration, 1);
  assert.equal(s.nodes.spec.status, 'active');
  assert.equal(s.nodes.spec.visits, 2);
  assert.equal(s.nodes.design.status, 'idle');
  assert.equal(s.nodes['gate-spec'].status, 'idle');
  assert.equal(s.edges['gate-spec-rework'].status, 'active');
  assert.equal(s.status, 'running');

  s = toSpecGate(s);
  assert.equal(s.iteration, 1);
  assert.equal(s.nodes['gate-spec'].status, 'waiting');
});

test('build запускает review и test параллельно', () => {
  let s = toSpecGate(start(createState(pipeline), pipeline));
  s = decide(s, pipeline, 'gate-spec-approve');
  s = runTo(s, (x) => x.nodes.review.status === 'active' && x.nodes.test.status === 'active');
  assert.equal(s.nodes.build.status, 'done');
  assert.equal(s.nodes.review.visits, 1);
  assert.equal(s.nodes.test.visits, 1);
  assert.equal(s.edges['build-review'].status, 'active');
  assert.equal(s.edges['build-test'].status, 'active');
});

test('провал тестов возвращает на build и сбрасывает ревью', () => {
  let s = toSpecGate(start(createState(pipeline), pipeline));
  s = decide(s, pipeline, 'gate-spec-approve');
  s = runTo(s, (x) => x.nodes.review.status === 'active' && x.nodes.test.status === 'active');
  s = step(s, 1300);

  assert.equal(s.iteration, 1);
  assert.equal(s.nodes.build.status, 'active');
  assert.equal(s.nodes.build.visits, 2);
  assert.equal(s.nodes.review.status, 'idle');
  assert.equal(s.nodes.test.status, 'idle');
  assert.equal(s.nodes['gate-release'].status, 'idle');
  assert.equal(s.edges['test-build'].status, 'active');
  assert.equal(s.edges['review-gate'].status, 'idle');
  assert.ok(s.events.some((e) => e.kind === 'rework'));
});

test('после доработки обе ветки зелёные и H2 ждёт человека', () => {
  let s = toReleaseGate(start(createState(pipeline), pipeline));
  assert.equal(s.nodes.review.status, 'done');
  assert.equal(s.nodes.test.status, 'done');
  assert.equal(s.nodes.test.visits, 2);
  assert.equal(s.nodes.build.visits, 2);
  assert.equal(s.edges['review-gate'].status, 'active');
  assert.equal(s.edges['test-gate'].status, 'active');
  assert.deepEqual(s.arrivals, {});
  assert.equal(s.nodes.deploy.status, 'idle');
});

test('H2 «на доработку» возвращает на build, затем согласование доводит до done', () => {
  let s = toReleaseGate(start(createState(pipeline), pipeline));
  s = decide(s, pipeline, 'gate-release-rework');
  assert.equal(s.iteration, 2);
  assert.equal(s.nodes.build.status, 'active');
  assert.equal(s.nodes.build.visits, 3);
  assert.equal(s.nodes.review.status, 'idle');
  assert.equal(s.nodes.test.status, 'idle');
  assert.equal(s.nodes['gate-release'].status, 'idle');
  assert.equal(s.edges['gate-release-rework'].status, 'active');

  s = runTo(s, (x) => x.status === 'waiting' && x.waiting?.nodeId === 'gate-release');
  assert.equal(s.iteration, 2);
  s = decide(s, pipeline, 'gate-release-approve');
  assert.equal(s.nodes.deploy.status, 'active');
  assert.equal(s.edges['gate-release-approve'].status, 'active');

  s = step(s, 1200);
  assert.equal(s.nodes.observe.status, 'active');
  s = step(s, 1100);
  assert.equal(s.status, 'done');
  assert.equal(s.nodes.observe.status, 'done');
  assert.ok(s.events.some((e) => e.kind === 'done'));
});

test('H2 «отклонить» останавливает конвейер', () => {
  let s = toReleaseGate(start(createState(pipeline), pipeline));
  s = decide(s, pipeline, 'gate-release-reject');
  assert.equal(s.status, 'rejected');
  assert.equal(s.waiting, null);
  assert.equal(s.nodes['gate-release'].status, 'done');
  assert.equal(s.nodes['gate-release'].decision, 'reject');
  assert.equal(s.nodes.deploy.status, 'idle');
  assert.equal(s.nodes.observe.status, 'idle');

  const frozen = step(s, 5000);
  assert.equal(frozen.elapsed, s.elapsed);
  assert.equal(frozen.nodes.deploy.status, 'idle');
});

test('после завершения можно запустить следующий цикл через обратную связь', () => {
  let s = toReleaseGate(start(createState(pipeline), pipeline));
  s = decide(s, pipeline, 'gate-release-approve');
  s = step(s, 1200);
  s = step(s, 1100);
  assert.equal(s.status, 'done');

  s = start(s, pipeline);
  assert.equal(s.cycle, 2);
  assert.equal(s.status, 'running');
  assert.equal(s.iteration, 0);
  assert.equal(s.nodes.intake.status, 'active');
  assert.equal(s.nodes.intake.visits, 1);
  assert.equal(s.nodes.observe.status, 'idle');
  assert.equal(s.edges['observe-intake'].status, 'active');

  s = step(s, 1000);
  assert.equal(s.nodes.intake.status, 'done');
  assert.equal(s.nodes.spec.status, 'active');
  assert.equal(s.edges['observe-intake'].status, 'done');
});

test('после отказа запуск начинает новый цикл с нуля', () => {
  let s = toReleaseGate(start(createState(pipeline), pipeline));
  s = decide(s, pipeline, 'gate-release-reject');
  s = start(s, pipeline);
  assert.equal(s.status, 'running');
  assert.equal(s.cycle, 1);
  assert.equal(s.nodes.intake.status, 'active');
  assert.equal(s.nodes.test.visits, 0);
});

test('reset возвращает исходное состояние', () => {
  let s = toReleaseGate(start(createState(pipeline), pipeline));
  assert.deepEqual(reset(pipeline), createState(pipeline));
});

test('все узлы и рёбра графа согласованы', () => {
  const ids = new Set(pipeline.nodes.map((n) => n.id));
  for (const e of pipeline.edges) {
    assert.ok(ids.has(e.from), `неизвестный источник ${e.from}`);
    if (e.to) assert.ok(ids.has(e.to), `неизвестная цель ${e.to}`);
  }
  const waiting = pipeline.nodes.filter((n) => n.kind === 'hitl');
  for (const gate of waiting) {
    const decisions = pipeline.edges.filter((e) => e.from === gate.id && e.when);
    assert.ok(decisions.length >= 2, `у гейта ${gate.id} должно быть минимум два решения`);
    assert.ok(decisions.every((e) => e.key && e.action));
  }
  assert.equal(nodeById.get('intake').kind, 'stage');
});
