import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App.jsx';

const pipeline = {
  meta: { name: 'SDLC//GRAPH', tagline: 'TEST TAGLINE' },
  layout: { width: 600, height: 300, centerY: 150, marginX: 80, colGap: 140, rowGap: 80 },
  nodes: [
    {
      id: 'intake',
      kind: 'stage',
      code: '01',
      title: 'БРИФ',
      en: 'INTAKE',
      owner: 'ЧЕЛОВЕК · АГЕНТ',
      col: 0,
      row: 0,
      summary: 'Ввод intent',
      input: 'intent',
      output: 'context',
    },
  ],
  edges: [],
};

const idleRun = {
  id: null,
  status: 'idle',
  cycle: 1,
  iteration: 0,
  elapsedMs: 0,
  waitElapsedMs: 0,
  waiting: null,
  nodes: { intake: { status: 'idle', visits: 0, decision: null } },
  edges: {},
  events: [],
  error: null,
};

const waitingRun = {
  ...idleRun,
  id: 'run-1',
  status: 'waiting',
  nodes: { intake: { status: 'waiting', visits: 1, decision: null } },
  events: [{ seq: 1, t: 10, kind: 'hitl', text: '01 БРИФ: ожидание человека', nodeId: 'intake' }],
  waiting: {
    nodeId: 'intake',
    type: 'intent',
    kicker: '01 · БРИФ',
    title: 'Опишите intent изменения',
    description: 'Свободный ввод',
    input: { label: 'INTENT', placeholder: 'Опишите…', required: true },
    actions: [{ id: 'submit', label: 'ПЕРЕДАТЬ INTENT', style: 'primary', key: 'Enter' }],
  },
};

describe('App', () => {
  beforeEach(() => {
    let currentRun = null;
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url, opts = {}) => {
        if (url === '/api/pipeline') return { ok: true, status: 200, json: async () => pipeline };
        if (url === '/api/state') return { ok: true, status: 200, json: async () => ({ run: currentRun || idleRun }) };
        if (url === '/api/runs' && opts.method === 'POST') {
          currentRun = waitingRun;
          return { ok: true, status: 201, json: async () => waitingRun };
        }
        return { ok: false, status: 404, json: async () => ({ detail: 'not found' }) };
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('loads pipeline, renders graph and starts run into intent popup', async () => {
    render(<App />);
    expect(await screen.findByText('SDLC//GRAPH')).toBeInTheDocument();
    expect(screen.getByText('БРИФ')).toBeInTheDocument();
    expect(screen.getByText('ОЖИДАНИЕ ЗАПУСКА')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /ЗАПУСТИТЬ/ }));

    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    expect(screen.getByText('Опишите intent изменения')).toBeInTheDocument();
    expect(screen.getByText('ОЖИДАНИЕ ЧЕЛОВЕКА')).toBeInTheDocument();

    fireEvent.click(screen.getByText('БРИФ'));
    await waitFor(() => expect(screen.getByText('Ввод intent')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Закрыть окно' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    const reopen = screen.getByRole('button', { name: 'ВЕРНУТЬСЯ К ОКНУ ОТВЕТА' });
    fireEvent.click(reopen);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });
});
