import { useState, useRef, useEffect, useCallback } from 'react';
import Head from 'next/head';
import { v4 as uuidv4 } from 'uuid';
import { sendQueryStream, getModels, checkHealth, getSources, LLMModel, ConfidenceBreakdown, IngestedSource } from '../utils/api';
import KnowledgeGraphViewer from '../components/KnowledgeGraphViewer';
import DocumentUploader from '../components/DocumentUploader';
import ResearchPanel from '../components/ResearchPanel';
import MessageBubble from '../components/MessageBubble';
import Sidebar from '../components/Sidebar';
import SourcesPanel from '../components/SourcesPanel';

type View = 'chat' | 'upload' | 'sources' | 'research' | 'graph';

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

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content: "👋 Welcome to **GOAT-RAG** — Autonomous Knowledge Intelligence Platform.\n\nUpload documents, ask questions, run research, or explore the knowledge graph. Select a model from the top bar to switch LLMs.",
      timestamp: new Date(),
    }
  ]);
  const [input,       setInput]       = useState('');
  const [loading,     setLoading]     = useState(false);
  const [sessionId]                   = useState(() => uuidv4());
  const [useAgents,   setUseAgents]   = useState(false);
  const [fastMode,    setFastMode]    = useState(false);
  const [activeView,  setActiveView]  = useState<View>('chat');
  const [healthy,     setHealthy]     = useState<boolean | null>(null);
  const [models,      setModels]      = useState<LLMModel[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [modelOpen,   setModelOpen]   = useState(false);
  const [sourcesCount, setSourcesCount] = useState(0);
  const [sourcesRefresh, setSourcesRefresh] = useState(0);
  const [allSources, setAllSources] = useState<IngestedSource[]>([]);
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [sourcePickerOpen, setSourcePickerOpen] = useState(false);
  const messagesEnd = useRef<HTMLDivElement>(null);
  const inputRef    = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    messagesEnd.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    checkHealth().then(setHealthy);
    const interval = setInterval(() => checkHealth().then(setHealthy), 30000);
    return () => clearInterval(interval);
  }, []);

  // Load available models on mount
  useEffect(() => {
    getModels().then(list => {
      setModels(list);
      if (list.length > 0) setSelectedModel(list[0].id);
    }).catch(() => {});
  }, []);

  // Load sources count + full list for source picker
  useEffect(() => {
    getSources().then(r => {
      setSourcesCount(r.total);
      setAllSources(r.sources);
    }).catch(() => {});
  }, [sourcesRefresh]);

  const handleSourceAdded = () => {
    setSourcesRefresh(n => n + 1);
  };

  const currentModel = models.find(m => m.id === selectedModel);

  const sendMessage = useCallback(async () => {
    const query = input.trim();
    if (!query || loading) return;

    const userMsg: Message = {
      id: uuidv4(), role: 'user', content: query, timestamp: new Date()
    };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    const assistantId = uuidv4();
    // Add placeholder streaming message
    setMessages(prev => [...prev, {
      id: assistantId,
      role: 'assistant',
      content: '',
      streaming: true,
      statusText: '🔍 Starting...',
      timestamp: new Date(),
    }]);

    try {
      const stream = sendQueryStream(query, sessionId, useAgents, selectedModel || undefined, 5,
        selectedSources.length > 0 ? selectedSources : undefined, fastMode);
      let fullContent = '';

      for await (const event of stream) {
        if (event.type === 'status') {
          setMessages(prev => prev.map(m =>
            m.id === assistantId ? { ...m, statusText: event.text } : m
          ));
        } else if (event.type === 'token') {
          fullContent += event.text;
          const captured = fullContent;
          setMessages(prev => prev.map(m =>
            m.id === assistantId ? { ...m, content: captured, statusText: undefined } : m
          ));
        } else if (event.type === 'done') {
          setMessages(prev => prev.map(m =>
            m.id === assistantId ? {
              ...m,
              content: fullContent,
              sources: event.sources,
              confidence: event.confidence,
              confidenceBreakdown: event.confidence_breakdown,
              reasoning: event.reasoning_chain,
              modelUsed: event.model_used,
              relatedQuestions: event.related_questions,
              subQueries: event.sub_queries,
              streaming: false,
              statusText: undefined,
            } : m
          ));
        } else if (event.type === 'error') {
          setMessages(prev => prev.map(m =>
            m.id === assistantId ? {
              ...m,
              content: `❌ **Error:** ${event.text}`,
              streaming: false,
              statusText: undefined,
            } : m
          ));
        }
      }
    } catch (err: any) {
      const detail = err?.message || 'Request failed. Is the backend running?';
      setMessages(prev => prev.map(m =>
        m.id === assistantId ? {
          ...m,
          content: `❌ **Error:** ${detail}`,
          streaming: false,
          statusText: undefined,
        } : m
      ));
    } finally {
      setLoading(false);
      setTimeout(() => inputRef.current?.focus(), 100);
    }
  }, [input, loading, sessionId, useAgents, selectedModel]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <>
      <Head>
        <title>GOAT-RAG — Knowledge Intelligence Platform</title>
        <meta name="description" content="Autonomous Knowledge Intelligence Platform" />
        <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🐐</text></svg>" />
      </Head>

      <div className="flex h-screen overflow-hidden bg-gray-950">
        <Sidebar activeView={activeView} onViewChange={setActiveView} healthy={healthy} sourcesCount={sourcesCount} />

        <div className="flex-1 flex flex-col min-w-0">

          {/* ── Header ── */}
          <header className="glass-strong border-b border-white/5 px-4 py-2 flex items-center justify-between shrink-0 gap-2">
            {/* Left: page title */}
            <div className="flex items-center gap-2 shrink-0">
              <div className="hidden sm:flex flex-col">
                <span className="text-sm font-semibold text-white capitalize">{activeView}</span>
                <span className="text-xs text-gray-600 leading-none">
                  {{ chat: 'Ask anything', upload: 'Ingest documents', sources: 'Knowledge base', research: 'Deep research', graph: 'Entity map' }[activeView]}
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2 flex-1 justify-end">

              {/* Model selector */}
              {models.length > 0 && (
                <div className="relative">
                  <button type="button" onClick={() => setModelOpen(o => !o)}
                    className="flex items-center gap-1.5 bg-white/5 hover:bg-white/8 border border-white/8 rounded-xl px-3 py-1.5 text-xs text-gray-300 transition-all">
                    <span className="text-emerald-400">🤖</span>
                    <span className="truncate max-w-28 hidden sm:block">{currentModel?.name ?? 'Model'}</span>
                    <svg className={`w-3 h-3 text-gray-600 shrink-0 transition-transform ${modelOpen ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                    </svg>
                  </button>
                  {modelOpen && (
                    <div className="absolute right-0 top-full mt-1.5 w-80 glass-strong border border-white/8 rounded-2xl shadow-2xl z-50 overflow-hidden animate-fade-slide-up">
                      <div className="px-4 py-2.5 border-b border-white/5">
                        <p className="text-xs text-gray-500 font-medium uppercase tracking-widest">Free Models via Groq</p>
                      </div>
                      {models.map((m: any) => (
                        <button key={m.id} type="button"
                          onClick={() => { setSelectedModel(m.id); setModelOpen(false); }}
                          className={`w-full text-left px-4 py-3 hover:bg-white/4 transition-colors flex items-start gap-3 ${selectedModel === m.id ? 'bg-emerald-900/15' : ''}`}>
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="text-sm font-medium text-gray-100">{m.name}</span>
                              {m.recommended && (
                                <span className="text-xs px-1.5 py-0.5 rounded-full bg-emerald-900/50 border border-emerald-700/40 text-emerald-400 font-medium">
                                  Recommended
                                </span>
                              )}
                              {selectedModel === m.id && <span className="text-emerald-400 text-xs ml-auto">Active</span>}
                            </div>
                            <p className="text-xs text-gray-500 mt-0.5">{m.description}</p>
                          </div>
                          <span className="badge-gray shrink-0 mt-0.5">{m.context}</span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Fast mode toggle */}
              {activeView === 'chat' && (
                <button type="button" title="Fast mode: 1 LLM call instead of 9"
                  onClick={() => setFastMode(f => !f)}
                  className={`flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium transition-all border
                    ${fastMode ? 'bg-yellow-900/30 border-yellow-700/50 text-yellow-400' : 'bg-white/4 border-white/8 text-gray-500 hover:text-gray-300'}`}>
                  ⚡ <span className="hidden sm:block">Fast</span>
                </button>
              )}

              {/* Multi-agent toggle */}
              {activeView === 'chat' && (
                <button type="button" title="Multi-agent reasoning mode"
                  onClick={() => setUseAgents(a => !a)}
                  className={`flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium transition-all border
                    ${useAgents ? 'bg-emerald-900/30 border-emerald-700/50 text-emerald-400' : 'bg-white/4 border-white/8 text-gray-500 hover:text-gray-300'}`}>
                  🤖 <span className="hidden sm:block">Agents</span>
                </button>
              )}

              {/* Backend status */}
              <div className={`flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-xl border shrink-0 transition-all
                ${healthy === true ? 'bg-emerald-900/20 border-emerald-800/30 text-emerald-400' :
                  healthy === false ? 'bg-red-900/20 border-red-800/30 text-red-400' :
                  'bg-white/4 border-white/5 text-gray-600'}`}>
                <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${healthy === true ? 'bg-emerald-400 status-dot-online' : healthy === false ? 'bg-red-500' : 'bg-gray-600'}`} />
                <span className="hidden sm:block">{healthy === true ? 'Online' : healthy === false ? 'Offline' : '…'}</span>
              </div>
            </div>
          </header>

          {/* Dropdown close overlays */}
          {modelOpen      && <div className="fixed inset-0 z-40" onClick={() => setModelOpen(false)} />}
          {sourcePickerOpen && <div className="fixed inset-0 z-40" onClick={() => setSourcePickerOpen(false)} />}

          {/* ── Views ── */}
          <div className="flex-1 overflow-hidden">
            {activeView === 'chat' && (
              <div className="flex flex-col h-full">

                {/* Messages */}
                <div className="flex-1 overflow-y-auto px-4 py-6 space-y-5">

                  {/* Empty state */}
                  {messages.length === 1 && messages[0].id === 'welcome' && (
                    <div className="flex flex-col items-center justify-center h-full pb-20 space-y-6 animate-fade-slide-up">
                      <div className="text-6xl animate-float">🐐</div>
                      <div className="text-center space-y-1.5">
                        <h2 className="text-2xl font-bold text-white">GOAT-RAG</h2>
                        <p className="text-gray-500 text-sm max-w-sm">
                          Upload documents, then ask anything. I search your knowledge base with HyDE + multi-query retrieval and stream answers in real-time.
                        </p>
                      </div>
                      <div className="flex flex-wrap justify-center gap-2 max-w-lg">
                        {['What are the key findings in my documents?', 'Summarize everything you know', 'What topics are covered?'].map(q => (
                          <button key={q} type="button"
                            onClick={() => { setInput(q); setTimeout(() => inputRef.current?.focus(), 50); }}
                            className="text-xs bg-white/4 hover:bg-white/8 border border-white/8 hover:border-emerald-500/30 text-gray-400 hover:text-emerald-400 rounded-xl px-3 py-2 transition-all">
                            {q}
                          </button>
                        ))}
                      </div>
                      {sourcesCount === 0 && (
                        <button type="button" onClick={() => setActiveView('upload')}
                          className="btn-primary text-sm flex items-center gap-2 px-5 py-2.5">
                          <span>📤</span> Upload your first document
                        </button>
                      )}
                    </div>
                  )}

                  {/* Message list (skip welcome if showing empty state above) */}
                  {(messages.length > 1 || messages[0]?.id !== 'welcome') && messages.map((msg, i) => (
                    <div key={msg.id} className={`msg-stagger-${Math.min(i, 12)}`}>
                      <MessageBubble
                        message={msg}
                        onRelatedQuestion={(q) => { setInput(q); setTimeout(() => inputRef.current?.focus(), 50); }}
                      />
                    </div>
                  ))}
                  <div ref={messagesEnd} />
                </div>

                {/* ── Input area ── */}
                <div className="glass-strong border-t border-white/5 px-4 pt-3 pb-4">

                  {/* Source scope chips */}
                  {selectedSources.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 max-w-4xl mx-auto mb-2.5">
                      <span className="badge-yellow">🔒 Scoped</span>
                      {selectedSources.map(s => (
                        <span key={s} className="flex items-center gap-1 badge-yellow">
                          <span className="truncate max-w-[180px]">{s}</span>
                          <button type="button" onClick={() => setSelectedSources(prev => prev.filter(x => x !== s))} className="hover:text-white leading-none ml-0.5">×</button>
                        </span>
                      ))}
                      <button type="button" onClick={() => setSelectedSources([])} className="text-xs text-gray-600 hover:text-gray-400 ml-1">clear</button>
                    </div>
                  )}

                  <div className="flex gap-2 items-end max-w-4xl mx-auto">

                    {/* Source scope picker */}
                    {allSources.length > 0 && (
                      <div className="relative shrink-0">
                        <button type="button" title="Scope to specific sources" onClick={() => setSourcePickerOpen(o => !o)}
                          className={`h-11 w-11 rounded-xl border flex items-center justify-center text-base transition-all
                            ${selectedSources.length > 0 ? 'bg-yellow-900/30 border-yellow-700/50 text-yellow-400' : 'bg-white/4 border-white/8 text-gray-600 hover:text-gray-300 hover:border-white/15'}`}>
                          🔒
                        </button>
                        {sourcePickerOpen && (
                          <div className="absolute bottom-full mb-2 left-0 w-80 glass-strong border border-white/8 rounded-2xl shadow-2xl z-50 overflow-hidden animate-fade-slide-up">
                            <div className="px-4 py-2.5 border-b border-white/5 flex items-center justify-between">
                              <p className="text-xs text-gray-400 font-medium">Scope to sources</p>
                              {selectedSources.length > 0 && (
                                <button type="button" onClick={() => setSelectedSources([])} className="text-xs text-gray-600 hover:text-gray-400">clear all</button>
                              )}
                            </div>
                            <div className="max-h-60 overflow-y-auto">
                              {allSources.map(src => {
                                const isSel = selectedSources.includes(src.name);
                                return (
                                  <button key={src.doc_id} type="button"
                                    onClick={() => setSelectedSources(prev => isSel ? prev.filter(x => x !== src.name) : [...prev, src.name])}
                                    className={`w-full text-left px-4 py-2.5 hover:bg-white/4 transition-colors flex items-center gap-3 ${isSel ? 'bg-yellow-900/15' : ''}`}>
                                    <span className="text-base shrink-0">{src.icon}</span>
                                    <span className="flex-1 text-xs text-gray-300 truncate">{src.name}</span>
                                    {isSel && <span className="text-yellow-400 text-xs shrink-0">✓</span>}
                                  </button>
                                );
                              })}
                            </div>
                            <div className="px-4 py-2.5 border-t border-white/5">
                              <p className="text-xs text-gray-600">Only selected sources will be searched.</p>
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Textarea */}
                    <textarea ref={inputRef} value={input}
                      onChange={e => setInput(e.target.value)}
                      onKeyDown={handleKeyDown}
                      placeholder={
                        selectedSources.length > 0 ? `Ask about ${selectedSources.length} source(s)…` :
                        useAgents ? 'Ask with multi-agent reasoning…' : 'Ask anything…'
                      }
                      rows={1}
                      className="flex-1 input-base resize-none chat-textarea"
                    />

                    {/* Send button */}
                    <button type="button" onClick={sendMessage} disabled={!input.trim() || loading}
                      className="btn-primary h-11 px-5 rounded-xl flex items-center gap-2 shrink-0">
                      {loading ? (
                        <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                        </svg>
                      ) : (
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                        </svg>
                      )}
                      <span className="hidden sm:block">{loading ? 'Thinking' : 'Send'}</span>
                    </button>
                  </div>

                  {/* Status bar */}
                  <p className="text-center text-xs text-gray-700 mt-2 tabular-nums">
                    {selectedSources.length > 0 ? `🔒 Scoped to ${selectedSources.length} source(s) · Enter to send` :
                     useAgents ? '🤖 Multi-agent: Plan → Retrieve → Analyze → Write → Judge' :
                     fastMode ? `⚡ Fast mode · ${currentModel?.name ?? ''}` :
                     `Advanced retrieval · ${currentModel?.name ?? ''} · Enter to send`}
                  </p>
                </div>
              </div>
            )}

            {activeView === 'upload'   && <DocumentUploader onSourceAdded={handleSourceAdded} />}
            {activeView === 'sources'  && <SourcesPanel refreshTrigger={sourcesRefresh} onSourceDeleted={() => setSourcesRefresh(r => r + 1)} />}
            {activeView === 'research' && <ResearchPanel sessionId={sessionId} />}
            {activeView === 'graph'    && <KnowledgeGraphViewer />}
          </div>
        </div>
      </div>
    </>
  );
}
