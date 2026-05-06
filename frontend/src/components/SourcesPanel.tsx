import { useEffect, useState } from 'react';
import { getSources, deleteSource, IngestedSource } from '../utils/api';

function formatBytes(bytes: number): string {
  if (!bytes) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  } catch { return iso; }
}

const TYPE_LABELS: Record<string, string> = {
  pdf: 'PDF', txt: 'Text', md: 'Markdown', docx: 'Word',
  web: 'Web', text: 'Text', png: 'Image', jpg: 'Image',
  jpeg: 'Image', webp: 'Image', mp3: 'Audio', wav: 'Audio', m4a: 'Audio',
};

interface ExtendedSource extends IngestedSource {
  tags?: string[];
  summary?: string;
}

interface Props { refreshTrigger?: number; onSourceDeleted?: () => void; }

export default function SourcesPanel({ refreshTrigger, onSourceDeleted }: Props) {
  const [sources,  setSources]  = useState<ExtendedSource[]>([]);
  const [total,    setTotal]    = useState(0);
  const [loading,  setLoading]  = useState(true);
  const [filter,   setFilter]   = useState('');
  const [expanded, setExpanded] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [confirmId, setConfirmId] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await getSources();
      setSources(res.sources as ExtendedSource[]);
      setTotal(res.total);
    } catch { /* backend not ready */ }
    setLoading(false);
  };

  const handleDelete = async (docId: string) => {
    setDeleting(docId);
    try {
      await deleteSource(docId);
      setSources(prev => prev.filter(s => s.doc_id !== docId));
      setTotal(prev => prev - 1);
      setConfirmId(null);
      onSourceDeleted?.();
    } catch { /* toast or ignore */ }
    setDeleting(null);
  };

  useEffect(() => { load(); }, [refreshTrigger]);

  const filtered = filter
    ? sources.filter(s =>
        s.name.toLowerCase().includes(filter.toLowerCase()) ||
        s.type.toLowerCase().includes(filter.toLowerCase()) ||
        (s as ExtendedSource).tags?.some(t => t.toLowerCase().includes(filter.toLowerCase()))
      )
    : sources;

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-2xl mx-auto space-y-5">

        {/* Header */}
        <div className="flex items-center justify-between animate-fade-slide-up">
          <div>
            <h2 className="text-xl font-bold text-white">📚 Knowledge Base</h2>
            <p className="text-sm text-gray-500">
              {total === 0 ? 'No sources yet' : `${total} source${total !== 1 ? 's' : ''} ingested`}
            </p>
          </div>
          <button type="button" onClick={load} className="btn-secondary text-sm flex items-center gap-2">
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            Refresh
          </button>
        </div>

        {/* Search */}
        {total > 0 && (
          <input type="text" placeholder="Search by name, type or tag…"
            value={filter} onChange={e => setFilter(e.target.value)}
            className="input-base w-full animate-fade-slide-up" />
        )}

        {/* Loading */}
        {loading && (
          <div className="flex items-center justify-center py-12 text-emerald-400 gap-2 text-sm">
            <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
            Loading…
          </div>
        )}

        {/* Empty state */}
        {!loading && total === 0 && (
          <div className="card p-10 text-center space-y-3 animate-fade-slide-up">
            <div className="text-5xl">📭</div>
            <p className="text-gray-300 font-medium">Knowledge base is empty</p>
            <p className="text-gray-600 text-sm">Go to <span className="text-emerald-400">Upload</span> to add documents.</p>
          </div>
        )}

        {/* Source list */}
        {!loading && filtered.length > 0 && (
          <div className="space-y-2">
            {filtered.map((src, i) => {
              const isExpanded = expanded === src.doc_id;
              const extSrc = src as ExtendedSource;
              return (
                <div key={src.doc_id || i}
                  className={`card-hover rounded-2xl animate-fade-slide-up border border-white/5 stagger-${Math.min(i + 1, 8)}`}
                  onClick={() => setExpanded(isExpanded ? null : src.doc_id)}>

                  <div className="flex items-center gap-3">
                    <div className="text-2xl shrink-0">{src.icon}</div>

                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-gray-100 truncate" title={src.name}>{src.name}</p>
                      <div className="flex items-center gap-2 mt-0.5 flex-wrap">
                        <span className="badge-green">{TYPE_LABELS[src.type] ?? src.type.toUpperCase()}</span>
                        <span className="text-xs text-gray-600">{formatBytes(src.size_bytes)}</span>
                        <span className="text-xs text-gray-700">·</span>
                        <span className="text-xs text-gray-600">{formatDate(src.timestamp)}</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-xs font-mono text-gray-700 hidden md:block">{src.doc_id.slice(0, 8)}…</span>

                      {/* Delete button */}
                      {confirmId === src.doc_id ? (
                        <div className="flex items-center gap-1" onClick={e => e.stopPropagation()}>
                          <button
                            onClick={() => handleDelete(src.doc_id)}
                            disabled={deleting === src.doc_id}
                            className="text-xs bg-red-600/80 hover:bg-red-500 text-white px-2 py-0.5 rounded-lg transition-all disabled:opacity-50"
                          >
                            {deleting === src.doc_id ? 'Deleting…' : 'Confirm'}
                          </button>
                          <button
                            onClick={() => setConfirmId(null)}
                            className="text-xs text-gray-500 hover:text-gray-300 px-1.5 py-0.5 rounded-lg transition-all"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          onClick={e => { e.stopPropagation(); setConfirmId(src.doc_id); }}
                          title="Delete source"
                          className="text-gray-700 hover:text-red-400 transition-colors p-1 rounded-lg hover:bg-red-500/10"
                        >
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                          </svg>
                        </button>
                      )}

                      <span className={`text-gray-600 text-xs transition-transform duration-200 ${isExpanded ? 'rotate-180' : ''}`}>▼</span>
                    </div>
                  </div>

                  {/* Tags row */}
                  {extSrc.tags && extSrc.tags.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-2.5 pl-9">
                      {extSrc.tags.map(tag => (
                        <span key={tag} className="badge-gray">{tag}</span>
                      ))}
                    </div>
                  )}

                  {/* Expanded summary */}
                  {isExpanded && extSrc.summary && (
                    <div className="mt-3 pl-9 border-t border-white/5 pt-3 animate-fade-slide-up">
                      <p className="text-xs text-gray-500 font-medium uppercase tracking-widest mb-1.5">Summary</p>
                      <p className="text-sm text-gray-300 leading-relaxed">{extSrc.summary}</p>
                    </div>
                  )}
                  {isExpanded && !extSrc.summary && (
                    <div className="mt-3 pl-9 border-t border-white/5 pt-3">
                      <p className="text-xs text-gray-600">No summary available (uploaded before auto-tagging).</p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* No match */}
        {!loading && total > 0 && filtered.length === 0 && (
          <p className="text-center text-gray-600 text-sm py-8">No sources match "{filter}"</p>
        )}
      </div>
    </div>
  );
}
