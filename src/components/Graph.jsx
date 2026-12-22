import { useEffect, useMemo, useRef } from 'react';
import { buildLayout } from '../layout.js';

export function Graph({ pipeline, run, onSelect }) {
  const layout = useMemo(() => buildLayout(pipeline), [pipeline]);
  const edgeRefs = useRef(new Map());

  useEffect(() => {
    let raf = 0;
    const tick = (ts) => {
      for (const edge of layout.edges) {
        const status = run?.edges?.[edge.id]?.status ?? 'idle';
        if (status !== 'active') continue;
        const refs = edgeRefs.current.get(edge.id);
        if (!refs || !refs.flow) continue;
        if (!refs.len) refs.len = refs.flow.getTotalLength();
        if (!refs.len) continue;
        refs.dots.forEach((dot, k) => {
          if (!dot) return;
          const phase = (((ts / 950 + k * 0.5) % 1) + 1) % 1;
          const point = refs.flow.getPointAtLength(phase * refs.len);
          dot.setAttribute('cx', point.x.toFixed(1));
          dot.setAttribute('cy', point.y.toFixed(1));
        });
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [layout, run?.edges]);

  const setEdgeRef = (edgeId, part, k = 0) => (el) => {
    let current = edgeRefs.current.get(edgeId);
    if (!current) {
      current = { flow: null, len: 0, dots: [] };
      edgeRefs.current.set(edgeId, current);
    }
    if (part === 'flow') {
      current.flow = el;
      current.len = 0;
    } else if (el) {
      current.dots[k] = el;
    } else {
      current.dots[k] = null;
    }
  };

  return (
    <div className="graph-wrap">
      <svg
        id="graph"
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        preserveAspectRatio="xMidYMid meet"
        role="group"
        aria-label="Интерактивный граф SDLC-конвейера. Клик по узлу открывает детали этапа."
      >
        <g className="edges">
          {layout.edges.map((edge, i) => {
            const status = run?.edges?.[edge.id]?.status ?? 'idle';
            return (
              <g
                key={edge.id}
                className={`edge edge--${edge.kind} ${status === 'active' ? 'is-active' : ''} ${
                  status === 'done' ? 'is-done' : ''
                }`}
                data-id={edge.id}
                style={{ '--i': i }}
              >
                <path className="edge-line" d={edge.d} />
                <path className="edge-flow" d={edge.d} ref={setEdgeRef(edge.id, 'flow')} id={`flow-${edge.id}`} />
                <polygon className="edge-arrow" points={edge.arrow} />
                {[0, 1].map((k) => (
                  <circle key={k} className="edge-dot" r={2.1} ref={setEdgeRef(edge.id, 'dot', k)} />
                ))}
                {edge.label ? (
                  <text className="edge-label" x={edge.labelPos.x} y={edge.labelPos.y}>
                    {edge.label}
                  </text>
                ) : null}
              </g>
            );
          })}
        </g>
        <g className="nodes">
          {pipeline.nodes.map((node, i) => {
            const geo = layout.nodes[node.id];
            if (!geo) return null;
            const st = run?.nodes?.[node.id] ?? { status: 'idle', visits: 0, decision: null };
            const status = st.status || 'idle';
            const extra = node.kind === 'stage' && st.visits >= 2 ? ' has-badge' : '';
            const classes = `node node--${node.kind} is-${status}${extra}`;
            const isHitl = node.kind === 'hitl';
            return (
              <g
                key={node.id}
                className={classes}
                data-id={node.id}
                data-decision={isHitl ? st.decision ?? '' : undefined}
                transform={`translate(${geo.x} ${geo.y})`}
                style={{ '--i': i }}
                tabIndex={0}
                role="button"
                aria-label={`${node.title}. ${
                  isHitl ? 'HITL-гейт, решение человека' : 'этап агента'
                }. Открыть детали`}
                onClick={() => onSelect(node.id)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    e.stopPropagation();
                    onSelect(node.id);
                  }
                }}
              >
                <g className="node-pop">
                  {isHitl ? (
                    <>
                      <rect className="node-hit" x={-52} y={-52} width={104} height={104} />
                      <rect className="gate-halo" x={-45} y={-45} width={90} height={90} rx={21} />
                      <rect className="gate-box" x={-36} y={-36} width={72} height={72} rx={14} />
                      <g className="gate-pause">
                        <rect x={-7.5} y={-26} width={5} height={14} rx={1.5} />
                        <rect x={2.5} y={-26} width={5} height={14} rx={1.5} />
                      </g>
                      <text className="gate-code" y={status === 'waiting' ? 16 : 5}>
                        {node.code}
                      </text>
                      <g className="gate-badge" transform="translate(31 -31)">
                        <circle r={9.5} />
                        <text className="gate-badge-glyph" y={0}>
                          {st.decision === 'approve' ? '✓' : st.decision === 'rework' ? '↺' : st.decision === 'reject' ? '×' : ''}
                        </text>
                      </g>
                      <text className="node-title" y={59}>
                        {node.title}
                      </text>
                      <text className="node-meta" y={75}>
                        {node.en}
                      </text>
                    </>
                  ) : (
                    <>
                      <circle className="node-hit" r={52} />
                      <circle className="node-halo" r={47} />
                      <circle className="node-disc" r={34} />
                      <circle
                        className="node-progress"
                        r={40}
                        pathLength={100}
                        strokeDasharray={100}
                        strokeDashoffset={status === 'active' ? 68 : 100}
                        transform="rotate(-90)"
                      />
                      <text className="node-code" y={4}>
                        {node.code}
                      </text>
                      <g className="node-badge" transform="translate(30 -30)">
                        <circle r={9.5} />
                        <text className="node-badge-text" y={0.5}>
                          ×{st.visits}
                        </text>
                      </g>
                      <text className="node-title" y={59}>
                        {node.title}
                      </text>
                      <text className="node-meta" y={75}>
                        {node.en} · {node.owner}
                      </text>
                    </>
                  )}
                </g>
              </g>
            );
          })}
        </g>
      </svg>
    </div>
  );
}
