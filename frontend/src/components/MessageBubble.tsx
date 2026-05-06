import { useState, useCallback } from 'react';
import ReactMarkdown from 'react-markdown';

interface ConfidenceBreakdown {
  overall: number;
  source_quality: number;
  recency: number;
  coverage: number;
}

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources?: any[];
  confidence?: number;
  confidenceBreakdown?: ConfidenceBreakdown;
  reasoning?: string[];
  modelUsed?: string;
  relatedQuestions?: string[];
  subQueries?: string[];
  streaming?: boolean;
  statusText?: string;
  timestamp: Date;
}

interface Props {
  message: Message;
  onRelatedQuestion?: (q: string) => void;
}

function ConfidenceBar({ label, value, colorClass }: { label: string; value: number; colorClass: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-gray-500 w-24 shrink-0">{label}</span>
      <div className="flex-1 h-1 bg-gray-800 rounded-full overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-700 ${colorClass}`} style={{ width: `${Math.round(value * 100)}%` }} />
      </div>
      <span className="text-xs text-gray-500 w-8 text-right tabular-nums">{Math.round(value * 100)}%</span>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { /* ignore */ }
  }, [text]);
  return (
    <button
      type="button"
      onClick={copy}
      title="Copy answer"
      className="btn-ghost text-xs flex items-center gap-1 opacity-0 group-hover/bubble:opacity-100 transition-opacity"
    >
      {copied ? (
        <><span className="text-emerald-400">✓</span><span className="text-emerald-400">Copied</span></>
      ) : (
        <><span>⎘</span><span>Copy</span></>
      )}
    </button>
  );
}

export default function MessageBubble({ message, onRelatedQuestion }: Props) {
  const [showSources,    setShowSources]    = useState(false);
  const [showReasoning,  setShowReasoning]  = useState(false);
  const [showConfidence, setShowConfidence] = useState(false);
  const isUser      = message.role === 'user';
  const isStreaming  = message.streaming;
  const hasContent   = message.content.length > 0;

  return (
    <div className={`flex items-start gap-3 msg-enter group/msg ${isUser ? 'flex-row-reverse' : ''}`}>

      {/* Avatar */}
      <div className={`w-8 h-8 rounded-xl flex items-center justify-center text-sm shrink-0 font-bold ring-1
        ${isUser
          ? 'bg-blue-600/80 text-white ring-blue-500/30'
          : 'bg-emerald-600/20 text-emerald-400 ring-emerald-500/20'
        }`}>
        {isUser ? 'U' : '🐐'}
      </div>

      {/* Bubble + metadata */}
      <div className={`max-w-3xl flex flex-col gap-1.5 ${isUser ? 'items-end' : 'items-start'}`}>

        {/* Sub-query badges */}
        {!isUser && message.subQueries && message.subQueries.length > 0 && (
          <div className="flex flex-wrap gap-1.5 px-1 animate-fade-in">
            <span className="text-xs text-gray-600">Decomposed:</span>
            {message.subQueries.map((q, i) => (
              <span key={i} className="badge-purple">{q}</span>
            ))}
          </div>
        )}

        {/* Status thought bubble */}
        {!isUser && isStreaming && message.statusText && !hasContent && (
          <div className="glass rounded-2xl rounded-tl-none px-4 py-3 text-sm text-gray-400 flex items-center gap-2.5 animate-fade-in">
            <span className="w-1.5 h-1.5 bg-emerald-400 rounded-full animate-pulse shrink-0" />
            <span>{message.statusText}</span>
          </div>
        )}

        {/* Streaming status overlay */}
        {!isUser && isStreaming && message.statusText && hasContent && (
          <div className="flex items-center gap-1.5 text-xs text-emerald-500 px-1 animate-fade-in">
            <span className="w-1 h-1 bg-emerald-400 rounded-full animate-pulse" />
            {message.statusText}
          </div>
        )}

        {/* Main content bubble */}
        {(hasContent || !isStreaming) && (
          <div className={`relative rounded-2xl px-4 py-3 text-sm leading-relaxed group/bubble
            ${isUser
              ? 'bg-blue-600/80 text-white rounded-tr-none ring-1 ring-blue-500/20'
              : 'glass text-gray-100 rounded-tl-none'
            }`}>

            {isUser ? (
              <p className="whitespace-pre-wrap">{message.content}</p>
            ) : (
              <>
                <div className="prose prose-invert prose-sm max-w-none">
                  <ReactMarkdown>{message.content || '\u00a0'}</ReactMarkdown>
                  {isStreaming && (
                    <span className="inline-block w-0.5 h-4 bg-emerald-400 cursor-blink ml-0.5 align-text-bottom" />
                  )}
                </div>
                {/* Copy button — appears on hover */}
                {!isStreaming && message.content && (
                  <div className="absolute top-2 right-2">
                    <CopyButton text={message.content} />
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {/* Metadata row */}
        {!isUser && !isStreaming && (
          <div className="flex items-center gap-2 px-1 flex-wrap">

            {/* Confidence pill */}
            {message.confidence !== undefined && (
              <button
                type="button"
                onClick={() => setShowConfidence(s => !s)}
                title="Confidence breakdown"
                className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium transition-all
                  ${message.confidence > 0.7 ? 'bg-emerald-900/30 text-emerald-400 hover:bg-emerald-900/50' :
                    message.confidence > 0.4 ? 'bg-yellow-900/30 text-yellow-400 hover:bg-yellow-900/50' :
                    'bg-red-900/30 text-red-400 hover:bg-red-900/50'}`}
              >
                <span>{message.confidence > 0.7 ? '●' : message.confidence > 0.4 ? '◐' : '○'}</span>
                <span>{(message.confidence * 100).toFixed(0)}%</span>
                {message.confidenceBreakdown && <span className="text-current opacity-50">{showConfidence ? '▲' : '▼'}</span>}
              </button>
            )}

            {/* Sources */}
            {message.sources && message.sources.length > 0 && (
              <button
                type="button"
                onClick={() => setShowSources(s => !s)}
                className="flex items-center gap-1 text-xs text-emerald-500 hover:text-emerald-400 transition-colors"
              >
                <span>📄</span>
                <span>{message.sources.length} source{message.sources.length !== 1 ? 's' : ''}</span>
                <span className="opacity-50">{showSources ? '▲' : '▼'}</span>
              </button>
            )}

            {/* Reasoning */}
            {message.reasoning && message.reasoning.length > 0 && (
              <button
                type="button"
                onClick={() => setShowReasoning(s => !s)}
                className="flex items-center gap-1 text-xs text-purple-400 hover:text-purple-300 transition-colors"
              >
                <span>🧠</span>
                <span>Reasoning</span>
                <span className="opacity-50">{showReasoning ? '▲' : '▼'}</span>
              </button>
            )}

            {/* Model badge */}
            {message.modelUsed && (
              <span className="badge-gray hidden sm:inline-flex">{message.modelUsed}</span>
            )}

            <span className="text-xs text-gray-700 ml-auto tabular-nums">
              {message.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </span>
          </div>
        )}

        {/* Confidence breakdown */}
        {showConfidence && message.confidenceBreakdown && (
          <div className="card w-full max-w-xs space-y-2 animate-fade-slide-up">
            <div className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">Confidence Breakdown</div>
            <ConfidenceBar label="Source quality" value={message.confidenceBreakdown.source_quality} colorClass="bg-blue-500" />
            <ConfidenceBar label="Recency"        value={message.confidenceBreakdown.recency}        colorClass="bg-yellow-500" />
            <ConfidenceBar label="Coverage"       value={message.confidenceBreakdown.coverage}       colorClass="bg-emerald-500" />
          </div>
        )}

        {/* Sources */}
        {showSources && message.sources && (
          <div className="card w-full max-w-2xl space-y-2 animate-fade-slide-up">
            <div className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Sources</div>
            {message.sources.map((src, i) => (
              <div key={i} className="bg-white/3 rounded-xl p-3 border border-white/5 hover:border-white/10 transition-colors">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-xs font-medium text-emerald-400 truncate max-w-[70%]">[{src.index}] {src.source}</span>
                  <div className="flex items-center gap-2 shrink-0">
                    {src.compressed && <span className="badge-yellow">compressed</span>}
                    <span className="text-xs text-gray-600 tabular-nums">{(src.relevance_score * 100).toFixed(0)}%</span>
                  </div>
                </div>
                <p className="text-xs text-gray-500 line-clamp-2">{src.excerpt}</p>
              </div>
            ))}
          </div>
        )}

        {/* Reasoning chain */}
        {showReasoning && message.reasoning && (
          <div className="card w-full max-w-2xl animate-fade-slide-up">
            <div className="text-xs font-semibold text-purple-400 uppercase tracking-wider mb-3">Reasoning Chain</div>
            <ol className="space-y-1.5">
              {message.reasoning.map((step, i) => (
                <li key={i} className="text-xs text-gray-400 flex gap-2.5">
                  <span className="text-purple-600 font-mono shrink-0 w-4">{i + 1}.</span>
                  <span>{step}</span>
                </li>
              ))}
            </ol>
          </div>
        )}

        {/* Related questions */}
        {!isUser && !isStreaming && message.relatedQuestions && message.relatedQuestions.length > 0 && (
          <div className="w-full max-w-2xl animate-fade-slide-up">
            <div className="text-xs text-gray-600 mb-2 px-0.5">You might also ask:</div>
            <div className="flex flex-col gap-1.5">
              {message.relatedQuestions.map((q, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => onRelatedQuestion?.(q)}
                  className="text-left text-xs bg-white/3 hover:bg-white/6 border border-white/6 hover:border-emerald-500/30 text-gray-400 hover:text-emerald-400 rounded-xl px-3 py-2 transition-all duration-150 group/rq flex items-center justify-between"
                >
                  <span>{q}</span>
                  <span className="text-gray-700 group-hover/rq:text-emerald-500 transition-colors shrink-0 ml-2">→</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
