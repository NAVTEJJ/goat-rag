type View = 'chat' | 'upload' | 'sources' | 'research' | 'graph';

interface SidebarProps {
  activeView: View;
  onViewChange: (v: View) => void;
  healthy: boolean | null;
  sourcesCount?: number;
}

const nav: { id: View; label: string; icon: string; desc: string; color: string }[] = [
  { id: 'chat',     label: 'Chat',     icon: '💬', desc: 'RAG Q&A',        color: 'text-emerald-400' },
  { id: 'upload',   label: 'Upload',   icon: '📤', desc: 'Ingest docs',    color: 'text-blue-400' },
  { id: 'sources',  label: 'Sources',  icon: '📚', desc: 'Knowledge base', color: 'text-purple-400' },
  { id: 'research', label: 'Research', icon: '🔬', desc: 'Auto research',  color: 'text-yellow-400' },
  { id: 'graph',    label: 'Graph',    icon: '🕸️', desc: 'Knowledge map',  color: 'text-pink-400' },
];

export default function Sidebar({ activeView, onViewChange, healthy, sourcesCount }: SidebarProps) {
  return (
    <aside className="w-16 md:w-60 glass-strong border-r border-white/5 flex flex-col py-5 shrink-0 relative">
      {/* Top logo area */}
      <div className="px-4 mb-6 hidden md:flex items-center gap-3">
        <div className="w-8 h-8 rounded-xl bg-emerald-600/20 border border-emerald-600/30 flex items-center justify-center text-base animate-float">
          🐐
        </div>
        <div>
          <div className="text-sm font-bold text-white tracking-tight">GOAT-RAG</div>
          <div className="text-xs text-gray-600">Knowledge AI</div>
        </div>
      </div>

      {/* Mobile logo */}
      <div className="md:hidden flex justify-center mb-4">
        <div className="w-9 h-9 rounded-xl bg-emerald-600/20 border border-emerald-600/30 flex items-center justify-center text-lg">
          🐐
        </div>
      </div>

      {/* Section label */}
      <div className="px-4 mb-2 hidden md:block">
        <div className="text-xs text-gray-600 font-medium uppercase tracking-widest">Navigation</div>
      </div>

      <nav className="flex-1 px-2 space-y-0.5">
        {nav.map(item => {
          const isActive = activeView === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onViewChange(item.id)}
              title={item.label}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all duration-200 text-left group relative
                ${isActive ? 'nav-active' : 'hover:bg-white/4 text-gray-500 hover:text-gray-200'}`}
            >
              {/* Active left bar */}
              {isActive && (
                <span className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-5 bg-emerald-500 rounded-r-full" />
              )}

              <span className={`text-xl shrink-0 transition-transform duration-200 ${isActive ? 'scale-110' : 'group-hover:scale-105'}`}>
                {item.icon}
              </span>

              <div className="hidden md:flex flex-1 items-center justify-between min-w-0">
                <div className="min-w-0">
                  <div className={`text-sm font-medium truncate transition-colors ${isActive ? item.color : ''}`}>
                    {item.label}
                  </div>
                  <div className="text-xs text-gray-600 truncate">{item.desc}</div>
                </div>

                {/* Sources count badge */}
                {item.id === 'sources' && sourcesCount != null && sourcesCount > 0 && (
                  <span className="badge-green ml-2 shrink-0 font-mono">{sourcesCount}</span>
                )}
              </div>

              {/* Mobile: badge dot for sources */}
              {item.id === 'sources' && sourcesCount != null && sourcesCount > 0 && (
                <span className="md:hidden absolute top-1 right-1 w-2 h-2 bg-emerald-500 rounded-full" />
              )}
            </button>
          );
        })}
      </nav>

      {/* Divider */}
      <div className="mx-4 my-3 border-t border-white/5 hidden md:block" />

      {/* Footer */}
      <div className="px-4 hidden md:block">
        <div className="flex items-center gap-2">
          <span className={`w-2 h-2 rounded-full shrink-0 ${
            healthy === true ? 'bg-emerald-500 status-dot-online' :
            healthy === false ? 'bg-red-500' : 'bg-gray-600'
          }`} />
          <span className="text-xs text-gray-600">
            {healthy === true ? 'Backend online' : healthy === false ? 'Backend offline' : 'Connecting…'}
          </span>
        </div>
        <div className="text-xs text-gray-700 mt-2">v2.0 · Phase 1</div>
      </div>
    </aside>
  );
}
