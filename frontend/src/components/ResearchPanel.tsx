import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { researchTopic } from '../utils/api';

const SUGGESTIONS = [
  'Artificial Intelligence in Healthcare',
  'Climate Change & Renewable Energy',
  'Quantum Computing Applications',
  'Large Language Models',
  'Blockchain & Web3',
  'Cybersecurity Threats 2025',
  'Gene Editing & CRISPR',
];

const DEPTH_CONFIG = [
  null, // index 0 unused
  {
    label: 'Quick Scan',
    color: 'text-blue-400',
    badge: 'bg-blue-900/40 border-blue-700/40 text-blue-400',
    desc: '~30s · 2 web sources · summary only',
    icon: '⚡',
  },
  {
    label: 'Standard',
    color: 'text-emerald-400',
    badge: 'bg-emerald-900/40 border-emerald-700/40 text-emerald-400',
    desc: '~60s · 4 web sources · structured report',
    icon: '🔍',
  },
  {
    label: 'Deep Dive',
    color: 'text-yellow-400',
    badge: 'bg-yellow-900/40 border-yellow-700/40 text-yellow-400',
    desc: '~90s · 6 sources + multi-angle queries · detailed analysis',
    icon: '🔬',
  },
  {
    label: 'Thorough',
    color: 'text-orange-400',
    badge: 'bg-orange-900/40 border-orange-700/40 text-orange-400',
    desc: '~2min · 8 sources · counter-arguments + applications',
    icon: '🧠',
  },
  {
    label: 'Exhaustive',
    color: 'text-red-400',
    badge: 'bg-red-900/40 border-red-700/40 text-red-400',
    desc: '~3-4min · 10 sources · full academic report · all angles',
    icon: '🎯',
  },
];

export default function ResearchPanel({ sessionId }: { sessionId: string }) {
  const [topic,   setTopic]   = useState('');
  const [depth,   setDepth]   = useState(2);
  const [loading, setLoading] = useState(false);
  const [result,  setResult]  = useState<any>(null);
  const [steps,   setSteps]   = useState<string[]>([]);
  const [copied,  setCopied]  = useState(false);

  const runResearch = async () => {
    if (!topic.trim() || loading) return;
    setLoading(true);
    setResult(null);
    setSteps([`🚀 Launching ${DEPTH_CONFIG[depth]?.label} research…`]);
    try {
      const res = await researchTopic(topic.trim(), depth, sessionId);
      setSteps(res.steps || []);
      setResult(res);
    } catch (err: any) {
      setSteps(prev => [...prev, `❌ Error: ${err.message}`]);
    }
    setLoading(false);
  };

  const copyReport = async () => {
    if (!result?.report) return;
    try {
      await navigator.clipboard.writeText(result.report);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { /* ignore */ }
  };

  const cfg = DEPTH_CONFIG[depth]!;

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-3xl mx-auto space-y-5">

        {/* Header */}
        <div className="animate-fade-slide-up">
          <h2 className="text-xl font-bold text-white mb-0.5">🔬 Autonomous Research</h2>
          <p className="text-sm text-gray-500">
            Agent searches your KB + the web, synthesizes sources, and generates a structured report
          </p>
        </div>

        {/* Input card */}
        <div className="card space-y-4 animate-fade-slide-up">
          <div>
            <label className="text-xs text-gray-500 uppercase tracking-widest font-medium block mb-2">
              Research Topic
            </label>
            <input
              value={topic}
              onChange={e => setTopic(e.target.value)}
              placeholder="Enter a topic to research…"
              className="input-base w-full"
              onKeyDown={e => e.key === 'Enter' && runResearch()}
            />
          </div>

          {/* Depth slider */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs text-gray-500 uppercase tracking-widest font-medium">
                Research Depth
              </label>
              <span className={`text-xs font-semibold px-2.5 py-1 rounded-full border ${cfg.badge}`}>
                {cfg.icon} {cfg.label}
              </span>
            </div>
            <input
              type="range" min={1} max={5} value={depth}
              aria-label="Research depth"
              onChange={e => setDepth(Number(e.target.value))}
              className="w-full accent-emerald-500 cursor-pointer"
            />
            <div className="flex justify-between text-xs text-gray-700 mt-1">
              <span>Quick</span>
              <span className={`text-xs ${cfg.color}`}>{cfg.desc}</span>
              <span>Exhaustive</span>
            </div>
          </div>

          {/* Depth detail card */}
          <div className={`text-xs rounded-lg px-3 py-2 border bg-white/3 border-white/6`}>
            <div className="flex flex-wrap gap-3 text-gray-400">
              <span>🌐 <b className="text-gray-300">{[2,4,6,8,10][depth-1]}</b> web sources</span>
              <span>📄 <b className="text-gray-300">{[1,3,5,7,9][depth-1]}</b> pages scraped</span>
              <span>📚 <b className="text-gray-300">{[3,6,10,14,20][depth-1]}</b> KB contexts</span>
              <span>✍️ <b className="text-gray-300">{['~300','~600','~1000','~1600','~2500+'][depth-1]}</b> word report</span>
              {depth >= 3 && <span>🔍 <b className="text-gray-300">Multi-angle</b> queries</span>}
              {depth >= 4 && <span>⚖️ <b className="text-gray-300">Counter-arguments</b></span>}
              {depth >= 5 && <span>🎓 <b className="text-gray-300">Academic structure</b></span>}
            </div>
          </div>

          <button
            type="button"
            onClick={runResearch}
            disabled={!topic.trim() || loading}
            className="btn-primary w-full py-2.5 flex items-center justify-center gap-2"
          >
            {loading ? (
              <>
                <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                Researching ({cfg.label})…
              </>
            ) : `${cfg.icon} Launch ${cfg.label} Research`}
          </button>
        </div>

        {/* Suggestions */}
        {!result && !loading && (
          <div className="animate-fade-slide-up">
            <div className="text-xs text-gray-600 uppercase tracking-widest mb-2.5 font-medium">Quick starts</div>
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.map(s => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setTopic(s)}
                  className="text-xs bg-white/4 hover:bg-white/8 border border-white/6 hover:border-emerald-500/30 text-gray-400 hover:text-emerald-400 px-3 py-1.5 rounded-xl transition-all"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Research timeline */}
        {steps.length > 0 && (
          <div className="card animate-fade-slide-up">
            <div className="text-xs font-semibold text-gray-400 uppercase tracking-widest mb-4">
              Research Progress
            </div>
            <div className="relative">
              {steps.length > 1 && (
                <div className="absolute left-2.5 top-4 bottom-4 w-px timeline-line opacity-30" />
              )}
              <ol className="space-y-3">
                {steps.map((step, i) => (
                  <li key={i} className="flex items-start gap-3 animate-fade-slide-up">
                    <div className={`w-5 h-5 rounded-full flex items-center justify-center shrink-0 mt-0.5 text-xs font-bold
                      ${i === steps.length - 1 && loading
                        ? 'bg-emerald-600/30 border border-emerald-500/50 text-emerald-400'
                        : 'bg-emerald-900/40 border border-emerald-800/40 text-emerald-500'}`}>
                      {i === steps.length - 1 && loading
                        ? <span className="w-2 h-2 bg-emerald-400 rounded-full animate-pulse" />
                        : '✓'}
                    </div>
                    <span className="text-sm text-gray-300 leading-relaxed">{step}</span>
                  </li>
                ))}
                {loading && (
                  <li className="flex items-center gap-3 text-sm text-emerald-400">
                    <div className="w-5 h-5 rounded-full bg-emerald-900/40 border border-emerald-700/40 flex items-center justify-center shrink-0">
                      <svg className="w-3 h-3 animate-spin" fill="none" viewBox="0 0 24 24">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                      </svg>
                    </div>
                    <span>Working…</span>
                  </li>
                )}
              </ol>
            </div>
          </div>
        )}

        {/* Report */}
        {result && (
          <div className="card space-y-4 animate-fade-slide-up">
            {/* Report header */}
            <div className="flex items-center justify-between">
              <div>
                <h3 className="font-bold text-white">📋 Research Report</h3>
                <div className="flex items-center gap-2 mt-0.5">
                  <p className="text-xs text-gray-600">{result.topic}</p>
                  {result.depth_label && (
                    <span className={`text-xs px-2 py-0.5 rounded-full border ${DEPTH_CONFIG[result.depth]?.badge ?? ''}`}>
                      {DEPTH_CONFIG[result.depth]?.icon} {result.depth_label}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <span className={`badge-${result.confidence > 0.6 ? 'green' : 'yellow'}`}>
                  {(result.confidence * 100).toFixed(0)}% confidence
                </span>
                <button
                  type="button"
                  onClick={copyReport}
                  className="btn-secondary text-xs px-3 py-1.5 flex items-center gap-1.5"
                >
                  {copied
                    ? <><span className="text-emerald-400">✓</span> Copied</>
                    : <><span>⎘</span> Copy</>}
                </button>
              </div>
            </div>

            {/* Report body */}
            <div className="prose prose-invert prose-sm max-w-none border-t border-white/5 pt-4">
              <ReactMarkdown>{result.report}</ReactMarkdown>
            </div>

            {/* Sources */}
            {result.sources?.length > 0 && (
              <div className="border-t border-white/5 pt-4">
                <div className="text-xs font-semibold text-gray-500 uppercase tracking-widest mb-2">
                  Sources ({result.sources.length})
                </div>
                <div className="space-y-1">
                  {result.sources.map((src: any, i: number) => (
                    <div key={i} className="text-xs text-gray-500 flex gap-2 hover:text-gray-300 transition-colors">
                      <span className="text-emerald-600 shrink-0">[{src.index}]</span>
                      <span className="truncate">{src.source}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
