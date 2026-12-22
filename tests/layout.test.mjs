import { describe, expect, it } from 'vitest';
import { buildLayout } from '../src/layout.js';

describe('buildLayout', () => {
  it('builds node coordinates and edge geometry from pipeline config', () => {
    const pipeline = {
      layout: { width: 1000, height: 500, centerY: 250, marginX: 100, colGap: 150, rowGap: 100 },
      nodes: [
        { id: 'a', kind: 'stage', col: 0, row: 0 },
        { id: 'b', kind: 'hitl', col: 1, row: 0 },
        { id: 'c', kind: 'stage', col: 2, row: 0 },
      ],
      edges: [
        { id: 'a-b', from: 'a', to: 'b', kind: 'flow', label: 'go' },
        { id: 'b-c', from: 'b', to: 'c', kind: 'rework', route: { type: 'ortho', from: 'top', to: 'top', y: 100 } },
        { id: 'b-reject', from: 'b', to: null, kind: 'abort' },
      ],
    };
    const layout = buildLayout(pipeline);
    expect(layout.nodes.a).toMatchObject({ x: 100, y: 250, half: 34 });
    expect(layout.nodes.b).toMatchObject({ x: 250, y: 250, half: 36 });
    expect(layout.edges.map((e) => e.id)).toEqual(['a-b', 'b-c']);
    expect(layout.edges[0].d.startsWith('M ')).toBe(true);
    expect(layout.edges[0].arrow.split(' ')).toHaveLength(3);
    expect(layout.edges[0].label).toBe('go');
    expect(layout.edges[1].d).toContain('Q');
  });
});
