import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Graph } from './components/Graph.jsx';
import { Popup } from './components/Popup.jsx';

const STATUS_TEXT = {
  idle: 'ОЖИДАНИЕ ЗАПУСКА',
  running: 'ВЫПОЛНЕНИЕ',
  waiting: 'ОЖИДАНИЕ ЧЕЛОВЕКА',
  done: 'ЗАВЕРШЕНО',
  rejected: 'ОТКЛОНЕНО',
  failed: 'ОШИБКА',
};

const RUN_LABEL = {
  idle: 'ЗАПУСТИТЬ',
  running: 'ВЫПОЛНЕНИЕ…',
  waiting: 'ОЖИДАНИЕ РЕШЕНИЯ',
  done: 'НОВЫЙ ЦИКЛ',
  rejected: 'ЗАПУСТИТЬ ЗАНОВО',
  failed: 'ЗАПУСТИТЬ ЗАНОВО',
};

const KIND_LABEL = { stage: 'ЭТАП · АГЕНТ', hitl: 'HITL-ГЕЙТ · ЧЕЛОВЕК', terminal: 'ТЕРМИНАЛ' };
const DECISION_LABEL = { approve: 'СОГЛАСОВАНО', rework: 'ВОЗВРАТ НА ДОРАБОТКУ', reject: 'ОТКЛОНЕНО' };

const pad2 = (n) => String(n).padStart(2, '0');

function fmtTime(ms) {
  const total = Math.max(0, Math.floor(ms));
  return `${pad2(Math.floor(total / 60000))}:${pad2(Math.floor(total / 1000) % 60)}.${Math.floor((total % 1000) / 100)}`;
}

function idleRun(pipeline) {
  const nodes = {};
  const edges = {};
  for (const n of pipeline?.nodes || []) nodes[n.id] = { status: 'idle', visits: 0, decision: null };
  for (const e of pipeline?.edges || []) edges[e.id] = { status: 'idle' };
  return {
    id: null,
    status: 'idle',
    cycle: 1,
    iteration: 0,
    elapsedMs: 0,
    waitElapsedMs: 0,
    waiting: null,
    nodes,
    edges,
    events: [],
    error: null,
  };
}

function StatusHud({ run }) {
  const [now, setNow] = useState(() => Date.now());
  const receivedAt = useRef(Date.now());
  useEffect(() => {
    receivedAt.current = Date.now();
    setNow(Date.now());
    if (run.status !== 'running' && run.status !== 'waiting') return undefined;
    const id = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(id);
  }, [run]);

  const active = run.status === 'running' || run.status === 'waiting';
  const delta = active ? Math.max(0, now - receivedAt.current) : 0;
  const elapsed = (run.elapsedMs || 0) + delta;
  const waiting = run.status === 'waiting' ? (run.waitElapsedMs || 0) + delta : 0;
  const text = STATUS_TEXT[run.status] || run.status;

  return (
    <div className="hud hud-tr" role="status" aria-live="polite">
      <div className="status" id="status" data-status={run.status}>
        <span className="status-dot" aria-hidden="true" />
        <span id="statusText">{text}</span>
      </div>
      <div className="status-meta" id="statusMeta">
        ЦИКЛ {pad2(run.cycle || 1)} · ИТЕРАЦИЯ {pad2(run.iteration || 0)} · {fmtTime(elapsed)}
        {run.status === 'waiting' ? ` · ⏱ ${fmtTime(waiting)}` : ''}
      </div>
    </div>
  );
}

function Ticker({ events }) {
  const evs = events.slice(-3);
  return (
    <ol className="ticker" id="ticker">
      {!evs.length ? (
        <li className="t-empty">Конвейер в ожидании запуска</li>
      ) : (
        evs.map((e) => (
          <li key={e.seq}>
            <span className="t-time">{fmtTime(e.t)}</span>
            <span className="t-text">{e.text}</span>
          </li>
        ))
      )}
    </ol>
  );
}

function statusLabel(node, ns) {
  if (ns.status === 'done' && node.kind === 'hitl' && ns.decision) return DECISION_LABEL[ns.decision] || 'ЗАВЕРШЁН';
  return (
    {
      idle: 'ПРОСТОЙ',
      active: 'ВЫПОЛНЯЕТСЯ',
      waiting: 'ОЖИДАЕТ ЧЕЛОВЕКА',
      done: 'ЗАВЕРШЁН',
      aborted: 'ОСТАНОВЛЕН',
    }[ns.status] || ns.status
  );
}

function Inspector({ node, run, onClose }) {
  if (!node) return null;
  const ns = run.nodes[node.id] || { status: 'idle', visits: 0, decision: null };
  const events = run.events.filter((e) => e.nodeId === node.id).slice(-6);
  const displayStatus =
    ns.status === 'done' && node.kind === 'hitl' && ns.decision === 'reject' ? 'aborted' : ns.status;
  return (
    <aside className="inspector" id="inspector" aria-label="Детали узла">
      <button className="ins-close" type="button" aria-label="Закрыть детали" onClick={onClose}>
        ✕
      </button>
      <p className="ins-kicker">
        УЗЕЛ {node.code} / {node.en}
      </p>
      <h2 className="ins-title">{node.title}</h2>
      <p className="ins-status" data-status={displayStatus}>
        <span className="dot" aria-hidden="true" />
        <span>{statusLabel(node, ns)}</span>
        {node.kind === 'stage' && ns.visits >= 2 ? <span className="ins-visits">· ВИЗИТОВ {ns.visits}</span> : null}
      </p>
      <p className="ins-summary">{node.summary}</p>
      <dl className="ins-grid">
        <div>
          <dt>ТИП</dt>
          <dd>{KIND_LABEL[node.kind] || node.kind}</dd>
        </div>
        <div>
          <dt>ВЛАДЕЛЕЦ</dt>
          <dd>{node.owner}</dd>
        </div>
        <div>
          <dt>ВХОД</dt>
          <dd>{node.input}</dd>
        </div>
        <div>
          <dt>ВЫХОД</dt>
          <dd>{node.output}</dd>
        </div>
      </dl>
      <div className="ins-log-head">
        <span>ЖУРНАЛ УЗЛА</span>
        <span>{events.length ? `${events.length} СОБ.` : ''}</span>
      </div>
      <ol className="ins-log">
        {!events.length ? (
          <li className="t-empty">Событий пока нет</li>
        ) : (
          events.map((e) => (
            <li key={e.seq}>
              <span className="t-time">{fmtTime(e.t)}</span>
              <span>{e.text}</span>
            </li>
          ))
        )}
      </ol>
    </aside>
  );
}

function errorText(payload, fallback) {
  if (!payload) return fallback;
  if (typeof payload.detail === 'string') return payload.detail;
  return fallback;
}

export default function App() {
  const [pipeline, setPipeline] = useState(null);
  const [run, setRun] = useState(null);
  const [bootError, setBootError] = useState('');
  const [inputError, setInputError] = useState('');
  const [pending, setPending] = useState(false);
  const [starting, setStarting] = useState(false);
  const [inspectorId, setInspectorId] = useState(null);
  const [dismissedKey, setDismissedKey] = useState(null);
  const activeTask = useRef(false);

  useEffect(() => {
    let alive = true;
    fetch('/api/pipeline')
      .then((r) => {
        if (!r.ok) throw new Error(`pipeline ${r.status}`);
        return r.json();
      })
      .then((data) => {
        if (alive) setPipeline(data);
      })
      .catch((e) => {
        if (alive) setBootError(String(e.message || e));
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    let alive = true;
    let timer = null;
    async function poll() {
      try {
        const r = await fetch('/api/state');
        if (!r.ok) throw new Error(`state ${r.status}`);
        const data = await r.json();
        if (alive && !activeTask.current) setRun(data.run);
      } catch {
        // transient polling errors are retried on the next tick
      } finally {
        if (alive) timer = setTimeout(poll, 400);
      }
    }
    poll();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, []);

  const current = useMemo(() => run || idleRun(pipeline), [run, pipeline]);
  const active = current.status === 'running' || current.status === 'waiting' || starting;
  const hitlEvents = current.events.filter((e) => e.kind === 'hitl').length;
  const popupKey = current.waiting ? `${current.id}:${current.waiting.nodeId}:${hitlEvents}` : 'none';
  const popupOpen = Boolean(current.waiting) && dismissedKey !== popupKey;

  useEffect(() => {
    document.body.classList.toggle('hitl-active', current.status === 'waiting' && popupOpen);
  }, [current.status, popupOpen]);

  useEffect(() => {
    document.body.classList.toggle('inspector-open', Boolean(inspectorId));
    return () => document.body.classList.remove('inspector-open');
  }, [inspectorId]);

  const startRun = useCallback(async () => {
    if (!pipeline || activeTask.current) return;
    activeTask.current = true;
    setStarting(true);
    setInputError('');
    try {
      const r = await fetch('/api/runs', { method: 'POST' });
      const data = await r.json();
      if (!r.ok) throw new Error(errorText(data, `start ${r.status}`));
      setRun(data);
      setInspectorId(null);
      setDismissedKey(null);
    } catch (e) {
      setInputError(String(e.message || e));
    } finally {
      activeTask.current = false;
      setStarting(false);
    }
  }, [pipeline]);

  const resetRun = useCallback(async () => {
    activeTask.current = true;
    setStarting(true);
    try {
      const r = await fetch('/api/reset', { method: 'POST' });
      if (r.ok) {
        setRun(null);
        setInspectorId(null);
        setDismissedKey(null);
        setInputError('');
      }
    } finally {
      activeTask.current = false;
      setStarting(false);
    }
  }, []);

  const submitInput = useCallback(
    async (value) => {
      if (!current.waiting || !current.id || pending) return;
      activeTask.current = true;
      setPending(true);
      setInputError('');
      try {
        const r = await fetch(`/api/runs/${current.id}/input`, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(value),
        });
        const data = await r.json();
        if (!r.ok) throw new Error(errorText(data, `input ${r.status}`));
        setRun(data);
      } catch (e) {
        setInputError(String(e.message || e));
      } finally {
        activeTask.current = false;
        setPending(false);
      }
    },
    [current.id, current.waiting, pending],
  );

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === 'Escape') {
        setInspectorId(null);
        return;
      }
      if (e.code === 'Space' && !current.waiting && !active && pipeline) {
        const tag = e.target?.tagName;
        if (tag === 'TEXTAREA' || tag === 'INPUT' || tag === 'BUTTON') return;
        e.preventDefault();
        startRun();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [active, current.waiting, pipeline, startRun]);

  if (!pipeline) {
    return (
      <div className="boot">
        {bootError ? `ОШИБКА ЗАГРУЗКИ: ${bootError}` : 'ЗАГРУЗКА SDLC//GRAPH…'}
      </div>
    );
  }

  const inspectorNode = inspectorId ? pipeline.nodes.find((n) => n.id === inspectorId) : null;
  const runLabel = RUN_LABEL[current.status] || 'ЗАПУСТИТЬ';
  const startDisabled = active || current.status === 'running' || current.status === 'waiting';

  return (
    <>
      <div className="bg" aria-hidden="true" />
      <div className="frame" aria-hidden="true">
        <span className="corner tl" />
        <span className="corner tr" />
        <span className="corner bl" />
        <span className="corner br" />
      </div>

      <header className="hud hud-tl">
        <div className="brand">
          <svg className="brand-mark" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
            <rect x="0.5" y="0.5" width="15" height="15" fill="none" stroke="currentColor" />
            <rect x="4.5" y="4.5" width="7" height="7" fill="currentColor" />
          </svg>
          <span className="brand-name">{pipeline.meta.name}</span>
        </div>
        <p className="brand-sub">{pipeline.meta.tagline}</p>
      </header>

      <StatusHud run={current} />

      <main className="stage" aria-label="Граф SDLC-конвейера">
        <Graph pipeline={pipeline} run={current} onSelect={setInspectorId} />
      </main>

      <section className="hud hud-bl" aria-label="Лента событий и легенда">
        <Ticker events={current.events} />
        <ul className="legend">
          <li>
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
              <circle cx="7" cy="7" r="4" fill="none" stroke="currentColor" />
            </svg>
            ЭТАП · АГЕНТ
          </li>
          <li>
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
              <rect x="3.5" y="3.5" width="7" height="7" rx="1.5" fill="none" stroke="currentColor" />
            </svg>
            HITL · ЧЕЛОВЕК
          </li>
          <li>
            <svg width="18" height="14" viewBox="0 0 18 14" aria-hidden="true">
              <path d="M1 7h16" stroke="currentColor" strokeDasharray="2 3" />
            </svg>
            ДОРАБОТКА
          </li>
        </ul>
      </section>

      <section className="hud hud-br" aria-label="Управление">
        <p className="hint">SPACE — запуск · A / R / X — решения · клик по узлу — детали</p>
        <div className="controls">
          <button
            id="resetBtn"
            className="btn btn-ghost"
            type="button"
            title="Сбросить конвейер"
            aria-label="Сбросить конвейер"
            onClick={resetRun}
            disabled={starting}
          >
            <svg width="13" height="13" viewBox="0 0 13 13" aria-hidden="true">
              <path d="M11 6.5a4.5 4.5 0 1 1-1.35-3.2" fill="none" stroke="currentColor" strokeWidth="1.2" />
              <path d="M10.4 1v2.8H7.6" fill="none" stroke="currentColor" strokeWidth="1.2" />
            </svg>
          </button>
          <button id="runBtn" className="btn btn-primary" type="button" onClick={startRun} disabled={startDisabled}>
            <svg width="8" height="10" viewBox="0 0 8 10" aria-hidden="true">
              <path d="M0 0l8 5-8 5z" fill="currentColor" />
            </svg>
            <span id="runLabel">{runLabel}</span>
          </button>
        </div>
      </section>

      <Inspector node={inspectorNode} run={current} onClose={() => setInspectorId(null)} />

      {current.waiting && popupOpen ? (
        <Popup
          key={popupKey}
          popup={current.waiting}
          onSubmit={submitInput}
          onClose={() => setDismissedKey(popupKey)}
          pending={pending}
          error={inputError}
        />
      ) : null}

      {current.waiting && !popupOpen ? (
        <button
          type="button"
          className="btn btn-primary popup-reopen"
          onClick={() => setDismissedKey(null)}
        >
          ВЕРНУТЬСЯ К ОКНУ ОТВЕТА
        </button>
      ) : null}

      {bootError ? <p className="popup-error boot-error">{bootError}</p> : null}
      <div className="sr-only" id="announcer" aria-live="polite">
        {current.status === 'waiting' && current.waiting ? `Требуется ответ человека: ${current.waiting.title}` : ''}
      </div>
    </>
  );
}
