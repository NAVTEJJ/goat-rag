import { useEffect, useRef, useState, useCallback } from 'react';
import { getKnowledgeGraph, GraphData } from '../utils/api';

const TYPE_COLORS: Record<string, string> = {
  person:       '#60a5fa',
  organization: '#f59e0b',
  technology:   '#34d399',
  concept:      '#a78bfa',
  location:     '#fb7185',
  unknown:      '#6b7280',
};

const TYPE_DOT_CLASS: Record<string, string> = {
  person: 'node-dot-person', organization: 'node-dot-organization',
  technology: 'node-dot-technology', concept: 'node-dot-concept',
  location: 'node-dot-location',
};
const TYPE_LABEL_CLASS: Record<string, string> = {
  person: 'node-label-person', organization: 'node-label-organization',
  technology: 'node-label-technology', concept: 'node-label-concept',
  location: 'node-label-location',
};

interface NodePos {
  id: string; label: string; type: string; source?: string;
  x: number; y: number; vx: number; vy: number;
}

export default function KnowledgeGraphViewer() {
  const svgRef     = useRef<SVGSVGElement>(null);
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [loading,   setLoading]   = useState(true);
  const [error,     setError]     = useState('');
  const [selected,  setSelected]  = useState<NodePos | null>(null);
  const [stats,     setStats]     = useState({ nodes: 0, edges: 0 });
  const [isDragging,setIsDragging]= useState(false);
  const [search,    setSearch]    = useState('');
  const [typeFilter,setTypeFilter]= useState<string>('all');

  const [transform, setTransform] = useState({ x: 0, y: 0, scale: 1 });
  const dragging  = useRef(false);
  const lastPos   = useRef({ x: 0, y: 0 });
  const nodesRef  = useRef<NodePos[]>([]);

  const fetchGraph = async () => {
    setLoading(true); setError('');
    try {
      const data = await getKnowledgeGraph(300);
      setGraphData(data);
      setStats({ nodes: data.nodes.length, edges: data.edges.length });
    } catch (e: any) { setError(e.message || 'Failed to load graph'); }
    setLoading(false);
  };

  useEffect(() => { fetchGraph(); }, []);
  useEffect(() => { if (graphData && svgRef.current) renderGraph(graphData); }, [graphData, search, typeFilter]);

  const onWheel = useCallback((e: React.WheelEvent) => {
    e.preventDefault();
    const delta = e.deltaY > 0 ? 0.9 : 1.1;
    setTransform(t => ({ ...t, scale: Math.max(0.15, Math.min(6, t.scale * delta)) }));
  }, []);

  const onMouseDown = useCallback((e: React.MouseEvent) => {
    if (e.button !== 0) return;
    dragging.current = true; setIsDragging(true);
    lastPos.current = { x: e.clientX, y: e.clientY };
  }, []);

  const onMouseMove = useCallback((e: React.MouseEvent) => {
    if (!dragging.current) return;
    const dx = e.clientX - lastPos.current.x;
    const dy = e.clientY - lastPos.current.y;
    lastPos.current = { x: e.clientX, y: e.clientY };
    setTransform(t => ({ ...t, x: t.x + dx, y: t.y + dy }));
  }, []);

  const onMouseUp = useCallback(() => { dragging.current = false; setIsDragging(false); }, []);

  const renderGraph = (data: GraphData) => {
    const svg = svgRef.current!;
    const width = svg.clientWidth || 800;
    const height = svg.clientHeight || 600;
    while (svg.firstChild) svg.removeChild(svg.firstChild);

    // Filter nodes
    let nodes = data.nodes.filter(n => {
      const matchSearch = !search || n.label.toLowerCase().includes(search.toLowerCase());
      const matchType   = typeFilter === 'all' || n.type === typeFilter;
      return matchSearch && matchType;
    });

    const nodeIds = new Set(nodes.map(n => n.id));
    const edges   = data.edges.filter(e => nodeIds.has(e.source) && nodeIds.has(e.target));

    if (nodes.length === 0) {
      const ns = 'http://www.w3.org/2000/svg';
      const text = document.createElementNS(ns, 'text');
      text.setAttribute('x', String(width / 2));
      text.setAttribute('y', String(height / 2));
      text.setAttribute('text-anchor', 'middle');
      text.setAttribute('fill', '#4b5563');
      text.setAttribute('font-size', '14');
      text.textContent = search || typeFilter !== 'all'
        ? 'No nodes match current filters'
        : 'No knowledge graph yet — upload documents to build it.';
      svg.appendChild(text);
      return;
    }

    // Force-directed layout
    const positioned: NodePos[] = nodes.map((n, i) => ({
      ...n,
      x: width  / 2 + Math.cos((i / nodes.length) * Math.PI * 2) * Math.min(width, height) * 0.35,
      y: height / 2 + Math.sin((i / nodes.length) * Math.PI * 2) * Math.min(width, height) * 0.35,
      vx: 0, vy: 0,
    }));
    const nodeMap = new Map(positioned.map(n => [n.id, n]));

    for (let iter = 0; iter < 100; iter++) {
      for (let i = 0; i < positioned.length; i++) {
        for (let j = i + 1; j < positioned.length; j++) {
          const dx = positioned[j].x - positioned[i].x || 0.1;
          const dy = positioned[j].y - positioned[i].y || 0.1;
          const dist = Math.sqrt(dx * dx + dy * dy) || 1;
          const force = 1500 / (dist * dist);
          positioned[i].vx -= dx / dist * force;
          positioned[i].vy -= dy / dist * force;
          positioned[j].vx += dx / dist * force;
          positioned[j].vy += dy / dist * force;
        }
      }
      for (const edge of edges) {
        const a = nodeMap.get(edge.source), b = nodeMap.get(edge.target);
        if (!a || !b) continue;
        const dx = b.x - a.x, dy = b.y - a.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const force = (dist - 130) * 0.009;
        a.vx += dx / dist * force; a.vy += dy / dist * force;
        b.vx -= dx / dist * force; b.vy -= dy / dist * force;
      }
      for (const n of positioned) {
        n.vx += (width  / 2 - n.x) * 0.001;
        n.vy += (height / 2 - n.y) * 0.001;
        n.x += n.vx * 0.5; n.y += n.vy * 0.5;
        n.vx *= 0.85; n.vy *= 0.85;
        n.x = Math.max(50, Math.min(width - 50, n.x));
        n.y = Math.max(40, Math.min(height - 40, n.y));
      }
    }
    nodesRef.current = positioned;

    const ns = 'http://www.w3.org/2000/svg';

    // Defs
    const defs = document.createElementNS(ns, 'defs');

    // Arrowhead
    const marker = document.createElementNS(ns, 'marker');
    marker.setAttribute('id', 'arrow');
    marker.setAttribute('markerWidth', '6'); marker.setAttribute('markerHeight', '6');
    marker.setAttribute('refX', '16'); marker.setAttribute('refY', '3');
    marker.setAttribute('orient', 'auto');
    const arrowPath = document.createElementNS(ns, 'path');
    arrowPath.setAttribute('d', 'M0,0 L0,6 L6,3 z');
    arrowPath.setAttribute('fill', '#374151');
    marker.appendChild(arrowPath);
    defs.appendChild(marker);

    // Glow filter
    const filter = document.createElementNS(ns, 'filter');
    filter.setAttribute('id', 'glow');
    const feGaussian = document.createElementNS(ns, 'feGaussianBlur');
    feGaussian.setAttribute('stdDeviation', '3');
    feGaussian.setAttribute('result', 'coloredBlur');
    const feMerge = document.createElementNS(ns, 'feMerge');
    const feMergeNode1 = document.createElementNS(ns, 'feMergeNode');
    feMergeNode1.setAttribute('in', 'coloredBlur');
    const feMergeNode2 = document.createElementNS(ns, 'feMergeNode');
    feMergeNode2.setAttribute('in', 'SourceGraphic');
    feMerge.appendChild(feMergeNode1); feMerge.appendChild(feMergeNode2);
    filter.appendChild(feGaussian); filter.appendChild(feMerge);
    defs.appendChild(filter);
    svg.appendChild(defs);

    // Zoomable root group
    const g = document.createElementNS(ns, 'g');
    g.setAttribute('class', 'graph-root');
    svg.appendChild(g);

    // Edges
    for (const edge of edges.slice(0, 500)) {
      const a = nodeMap.get(edge.source), b = nodeMap.get(edge.target);
      if (!a || !b) continue;
      const line = document.createElementNS(ns, 'line');
      line.setAttribute('x1', String(a.x)); line.setAttribute('y1', String(a.y));
      line.setAttribute('x2', String(b.x)); line.setAttribute('y2', String(b.y));
      line.setAttribute('stroke', '#1f2937');
      line.setAttribute('stroke-width', '1.5');
      line.setAttribute('marker-end', 'url(#arrow)');
      g.appendChild(line);

      // Edge label for relation
      if (edge.relation && edge.relation !== 'related') {
        const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
        const edgeLabel = document.createElementNS(ns, 'text');
        edgeLabel.setAttribute('x', String(mx));
        edgeLabel.setAttribute('y', String(my - 3));
        edgeLabel.setAttribute('text-anchor', 'middle');
        edgeLabel.setAttribute('fill', '#374151');
        edgeLabel.setAttribute('font-size', '8');
        edgeLabel.setAttribute('font-family', 'Inter, ui-sans-serif, sans-serif');
        edgeLabel.textContent = edge.relation.slice(0, 12);
        g.appendChild(edgeLabel);
      }
    }

    // Nodes
    const isSearchMatch = (n: NodePos) => search && n.label.toLowerCase().includes(search.toLowerCase());

    for (const node of positioned) {
      const nodeG = document.createElementNS(ns, 'g');
      nodeG.setAttribute('class', 'graph-node');

      const color   = TYPE_COLORS[node.type] ?? TYPE_COLORS.unknown;
      const matched = isSearchMatch(node);
      const r       = matched ? 10 : 7;

      // Outer glow ring for selected/matched
      if (matched || (selected && selected.id === node.id)) {
        const ring = document.createElementNS(ns, 'circle');
        ring.setAttribute('cx', String(node.x)); ring.setAttribute('cy', String(node.y));
        ring.setAttribute('r', String(r + 5));
        ring.setAttribute('fill', 'none');
        ring.setAttribute('stroke', color);
        ring.setAttribute('stroke-width', '1.5');
        ring.setAttribute('opacity', '0.3');
        nodeG.appendChild(ring);
      }

      const circle = document.createElementNS(ns, 'circle');
      circle.setAttribute('cx', String(node.x)); circle.setAttribute('cy', String(node.y));
      circle.setAttribute('r', String(r));
      circle.setAttribute('fill', color);
      circle.setAttribute('stroke', '#030712');
      circle.setAttribute('stroke-width', '2');
      if (matched) circle.setAttribute('filter', 'url(#glow)');

      const label = document.createElementNS(ns, 'text');
      label.setAttribute('x', String(node.x));
      label.setAttribute('y', String(node.y - r - 4));
      label.setAttribute('text-anchor', 'middle');
      label.setAttribute('fill', matched ? '#f9fafb' : '#9ca3af');
      label.setAttribute('font-size', matched ? '11' : '9');
      label.setAttribute('font-weight', matched ? '600' : '400');
      label.setAttribute('font-family', 'Inter, ui-sans-serif, sans-serif');
      label.textContent = node.label.slice(0, 20);

      nodeG.appendChild(circle);
      nodeG.appendChild(label);
      nodeG.addEventListener('click', (e) => { e.stopPropagation(); setSelected(node); });
      g.appendChild(nodeG);
    }
  };

  // Apply pan/zoom transform
  useEffect(() => {
    const g = svgRef.current?.querySelector('.graph-root') as SVGGElement | null;
    if (g) g.setAttribute('transform', `translate(${transform.x},${transform.y}) scale(${transform.scale})`);
  }, [transform]);

  const uniqueTypes = graphData ? Array.from(new Set(graphData.nodes.map(n => n.type))).filter(Boolean) : [];

  return (
    <div className="h-full flex flex-col p-4 gap-3">

      {/* Header row */}
      <div className="flex items-center justify-between shrink-0 animate-fade-slide-up">
        <div>
          <h2 className="text-xl font-bold text-white">🕸️ Knowledge Graph</h2>
          <p className="text-sm text-gray-500">{stats.nodes} nodes · {stats.edges} relationships</p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => setTransform({ x: 0, y: 0, scale: 1 })} className="btn-secondary text-xs px-3 py-1.5">⊙ Reset</button>
          <button type="button" onClick={fetchGraph} className="btn-secondary text-xs px-3 py-1.5 flex items-center gap-1.5">
            <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            Refresh
          </button>
        </div>
      </div>

      {/* Search + filter bar */}
      <div className="flex gap-2 shrink-0 animate-fade-slide-up">
        <input type="text" placeholder="Search nodes…" value={search}
          onChange={e => setSearch(e.target.value)}
          className="input-base flex-1 py-2 text-xs" />
        <select value={typeFilter} onChange={e => setTypeFilter(e.target.value)}
          aria-label="Filter by node type"
          className="input-base py-2 text-xs shrink-0 cursor-pointer">
          <option value="all">All types</option>
          {uniqueTypes.map(t => <option key={t} value={t}>{t}</option>)}
        </select>
      </div>

      {/* Legend */}
      <div className="flex flex-wrap gap-3 shrink-0">
        {Object.entries(TYPE_COLORS).filter(([k]) => k !== 'unknown').map(([type]) => (
          <button key={type} type="button"
            onClick={() => setTypeFilter(typeFilter === type ? 'all' : type)}
            className={`flex items-center gap-1.5 text-xs transition-all rounded-full px-2 py-0.5
              ${typeFilter === type ? 'ring-1 ring-white/20 bg-white/5' : 'text-gray-500 hover:text-gray-300'}`}>
            <div className={`w-2 h-2 rounded-full ${TYPE_DOT_CLASS[type] ?? 'node-dot-unknown'}`} />
            <span className="capitalize">{type}</span>
          </button>
        ))}
        <span className="text-xs text-gray-700 ml-auto hidden md:block">Scroll=zoom · Drag=pan · Click=inspect</span>
      </div>

      {/* Graph canvas */}
      <div className="flex-1 card rounded-2xl overflow-hidden relative min-h-0 select-none">
        {loading && (
          <div className="absolute inset-0 flex items-center justify-center z-10 bg-gray-950/50">
            <div className="text-emerald-400 text-sm flex items-center gap-2">
              <svg className="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              Loading graph…
            </div>
          </div>
        )}
        {error && <div className="absolute inset-0 flex items-center justify-center text-red-400 text-sm">{error}</div>}

        <svg ref={svgRef}
          className={`w-full h-full ${isDragging ? 'cursor-grabbing' : 'cursor-grab'}`}
          onWheel={onWheel} onMouseDown={onMouseDown} onMouseMove={onMouseMove}
          onMouseUp={onMouseUp} onMouseLeave={onMouseUp}
          onClick={() => setSelected(null)} />

        {/* Zoom controls */}
        <div className="absolute bottom-4 right-4 flex flex-col gap-1">
          <button type="button"
            onClick={() => setTransform(t => ({ ...t, scale: Math.min(6, t.scale * 1.25) }))}
            className="w-8 h-8 glass rounded-xl flex items-center justify-center text-gray-300 hover:text-white text-lg font-light transition-colors">+</button>
          <button type="button"
            onClick={() => setTransform(t => ({ ...t, scale: Math.max(0.15, t.scale * 0.8) }))}
            className="w-8 h-8 glass rounded-xl flex items-center justify-center text-gray-300 hover:text-white text-lg font-light transition-colors">−</button>
        </div>

        {/* Node detail panel */}
        {selected && (
          <div className="absolute top-3 right-3 card rounded-2xl p-4 min-w-52 z-20 animate-fade-slide-up">
            <div className="flex justify-between items-start mb-3">
              <div className="font-semibold text-sm text-white leading-tight">{selected.label}</div>
              <button type="button" onClick={() => setSelected(null)} className="btn-ghost text-xs ml-2 shrink-0">✕</button>
            </div>
            <div className="space-y-1.5 text-xs">
              <div className="flex items-center gap-2">
                <span className="text-gray-600 w-12">Type</span>
                <span className={`capitalize font-medium ${TYPE_LABEL_CLASS[selected.type] ?? 'node-label-unknown'}`}>{selected.type}</span>
              </div>
              {selected.source && (
                <div className="flex items-start gap-2">
                  <span className="text-gray-600 w-12 shrink-0">Source</span>
                  <span className="text-gray-300 truncate">{selected.source}</span>
                </div>
              )}
              <div className="flex items-center gap-2">
                <span className="text-gray-600 w-12">ID</span>
                <span className="text-gray-600 font-mono">{selected.id.slice(0, 12)}…</span>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
