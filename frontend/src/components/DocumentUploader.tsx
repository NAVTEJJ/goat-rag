import { useState, useCallback, useRef, useEffect } from 'react';
import { useDropzone } from 'react-dropzone';
import { uploadFile, uploadUrl, uploadText } from '../utils/api';

type UploadMode = 'file' | 'url' | 'text';

interface UploadResult {
  file: string;
  docId: string;
  status: 'success' | 'error';
  error?: string;
  tags?: string[];
  summary?: string;
}

interface Props {
  onSourceAdded?: () => void;
}

const ACCEPTED_TYPES = {
  'application/pdf': ['.pdf'],
  'text/plain': ['.txt', '.md'],
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
  'image/*': ['.png', '.jpg', '.jpeg', '.webp'],
  'audio/*': ['.mp3', '.wav', '.m4a'],
};

function ProgressBar({ pct }: { pct: number }) {
  const barRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (barRef.current) barRef.current.style.width = `${pct}%`;
  }, [pct]);
  return (
    <div className="w-full bg-gray-800 rounded-full h-1">
      <div ref={barRef} className="bg-emerald-500 h-1 rounded-full transition-all duration-300" />
    </div>
  );
}

const FILE_ICONS: Record<string, string> = {
  pdf: '📄', txt: '📝', md: '📝', docx: '📋',
  png: '🖼️', jpg: '🖼️', jpeg: '🖼️', webp: '🖼️',
  mp3: '🎵', wav: '🎵', m4a: '🎵',
};

function getExt(name: string) { return name.split('.').pop()?.toLowerCase() ?? 'file'; }

export default function DocumentUploader({ onSourceAdded }: Props) {
  const [mode,     setMode]     = useState<UploadMode>('file');
  const [url,      setUrl]      = useState('');
  const [text,     setText]     = useState('');
  const [loading,  setLoading]  = useState(false);
  const [progress, setProgress] = useState<Record<string, number>>({});
  const [results,  setResults]  = useState<UploadResult[]>([]);

  const extractError = (err: any): string =>
    err?.response?.data?.detail ?? err?.response?.data?.error ?? err?.message ?? 'Upload failed';

  const onDrop = useCallback(async (files: File[]) => {
    setLoading(true);
    for (const file of files) {
      setProgress(p => ({ ...p, [file.name]: 0 }));
      try {
        const result = await uploadFile(file, pct => setProgress(p => ({ ...p, [file.name]: pct })));
        setResults(prev => [...prev, { file: file.name, docId: result.document_id, status: 'success' }]);
        onSourceAdded?.();
      } catch (err: any) {
        setResults(prev => [...prev, { file: file.name, docId: '', status: 'error', error: extractError(err) }]);
      } finally {
        setProgress(p => { const n = { ...p }; delete n[file.name]; return n; });
      }
    }
    setLoading(false);
  }, [onSourceAdded]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({ onDrop, accept: ACCEPTED_TYPES });

  const handleUrl = async () => {
    if (!url.trim()) return;
    setLoading(true);
    try {
      const result = await uploadUrl(url.trim());
      setResults(prev => [...prev, { file: url, docId: result.document_id, status: 'success' }]);
      setUrl('');
      onSourceAdded?.();
    } catch (err: any) {
      setResults(prev => [...prev, { file: url, docId: '', status: 'error', error: extractError(err) }]);
    }
    setLoading(false);
  };

  const handleText = async () => {
    if (!text.trim()) return;
    setLoading(true);
    try {
      const result = await uploadText(text.trim());
      setResults(prev => [...prev, { file: 'Manual text', docId: result.document_id, status: 'success' }]);
      setText('');
      onSourceAdded?.();
    } catch (err: any) {
      setResults(prev => [...prev, { file: 'Manual text', docId: '', status: 'error', error: extractError(err) }]);
    }
    setLoading(false);
  };

  const activeUploads = Object.entries(progress);

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-2xl mx-auto space-y-5">

        {/* Header */}
        <div className="animate-fade-slide-up">
          <h2 className="text-xl font-bold text-white mb-0.5">📤 Document Ingestion</h2>
          <p className="text-sm text-gray-500">Add PDFs, web pages, YouTube, audio, images or raw text to your knowledge base</p>
        </div>

        {/* Mode tabs */}
        <div className="flex gap-1 bg-white/4 p-1 rounded-2xl border border-white/5 animate-fade-slide-up">
          {(['file', 'url', 'text'] as UploadMode[]).map(m => (
            <button key={m} type="button" onClick={() => setMode(m)}
              className={`flex-1 py-2 px-3 rounded-xl text-sm font-medium transition-all
                ${mode === m ? 'bg-emerald-600 text-white shadow-lg' : 'text-gray-500 hover:text-gray-200'}`}>
              {m === 'file' ? '📁 File' : m === 'url' ? '🌐 URL' : '📝 Text'}
            </button>
          ))}
        </div>

        {/* File drop zone */}
        {mode === 'file' && (
          <div {...getRootProps()}
            className={`border-2 border-dashed rounded-2xl p-12 text-center cursor-pointer transition-all duration-300 animate-fade-slide-up
              ${isDragActive ? 'drag-active' : 'border-white/10 hover:border-white/20 hover:bg-white/2'}`}>
            <input {...getInputProps()} />
            <div className={`text-5xl mb-4 transition-transform duration-300 ${isDragActive ? 'scale-125' : ''}`}>
              {isDragActive ? '⬇️' : '📂'}
            </div>
            <p className="text-gray-300 font-semibold text-base mb-1">
              {isDragActive ? 'Release to upload' : 'Drag & drop files here'}
            </p>
            <p className="text-gray-600 text-sm">PDF · TXT · DOCX · PNG · JPG · MP3 · WAV</p>
            <button type="button" className="btn-secondary mt-5 text-sm">Browse files</button>
          </div>
        )}

        {/* URL input */}
        {mode === 'url' && (
          <div className="space-y-3 animate-fade-slide-up">
            <input type="url" value={url} onChange={e => setUrl(e.target.value)}
              placeholder="https://example.com or YouTube URL…"
              className="input-base w-full"
              onKeyDown={e => e.key === 'Enter' && handleUrl()} />
            <button type="button" onClick={handleUrl} disabled={!url.trim() || loading} className="btn-primary w-full py-2.5">
              {loading ? 'Fetching & ingesting…' : '🌐 Ingest URL'}
            </button>
            <p className="text-xs text-gray-600 text-center">Websites, Wikipedia, YouTube (auto-transcribed)</p>
          </div>
        )}

        {/* Text input */}
        {mode === 'text' && (
          <div className="space-y-3 animate-fade-slide-up">
            <textarea value={text} onChange={e => setText(e.target.value)}
              placeholder="Paste text content here…"
              rows={8}
              className="input-base w-full resize-none" />
            <button type="button" onClick={handleText} disabled={!text.trim() || loading} className="btn-primary w-full py-2.5">
              {loading ? 'Ingesting…' : '📝 Ingest Text'}
            </button>
          </div>
        )}

        {/* Active upload progress */}
        {activeUploads.length > 0 && (
          <div className="space-y-2">
            {activeUploads.map(([name, pct]) => (
              <div key={name} className="card flex items-center gap-3">
                <span className="text-xl shrink-0">{FILE_ICONS[getExt(name)] ?? '📎'}</span>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs text-gray-300 truncate">{name}</span>
                    <span className="text-xs text-emerald-400 font-mono shrink-0 ml-2">{pct}%</span>
                  </div>
                  <ProgressBar pct={pct} />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Processing spinner (URL/text) */}
        {loading && activeUploads.length === 0 && (
          <div className="flex items-center justify-center gap-3 py-6 text-emerald-400 text-sm">
            <svg className="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
            Processing…
          </div>
        )}

        {/* Results */}
        {results.length > 0 && (
          <div className="card space-y-2 animate-fade-slide-up">
            <div className="flex items-center justify-between mb-1">
              <span className="text-sm font-semibold text-gray-300">Ingestion Results</span>
              <button type="button" onClick={() => setResults([])} className="btn-ghost text-xs">Clear</button>
            </div>
            {results.map((r, i) => (
              <div key={i} className={`rounded-xl p-3 border text-sm transition-all
                ${r.status === 'success' ? 'bg-emerald-900/10 border-emerald-800/20' : 'bg-red-900/10 border-red-800/20'}`}>
                <div className="flex items-center gap-2.5">
                  <span className="shrink-0">{r.status === 'success' ? '✅' : '❌'}</span>
                  <span className="text-gray-200 truncate flex-1 text-xs">{r.file}</span>
                  {r.docId && <span className="text-xs text-gray-600 font-mono shrink-0">{r.docId.slice(0, 8)}…</span>}
                </div>
                {r.error && <p className="mt-1.5 text-xs text-red-400 pl-7">{r.error}</p>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
