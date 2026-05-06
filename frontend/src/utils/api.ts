import axios from 'axios';

const BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

export const api = axios.create({
  baseURL: `${BASE}/api/v1`,
  timeout: 120000,
});

export interface ConfidenceBreakdown {
  overall: number;
  source_quality: number;
  recency: number;
  coverage: number;
}

export interface QueryResponse {
  answer: string;
  sources: Source[];
  confidence: number;
  confidence_breakdown?: ConfidenceBreakdown;
  reasoning_chain: string[];
  session_id: string;
  model_used: string;
  related_questions?: string[];
  sub_queries?: string[];
}

export interface Source {
  index: number;
  source: string;
  doc_type: string;
  relevance_score: number;
  excerpt: string;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface GraphNode {
  id: string;
  label: string;
  type: string;
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: string;
}

export interface LLMModel {
  id: string;
  name: string;
  description: string;
  context: string;
  recommended?: boolean;
}

export interface IngestedSource {
  doc_id: string;
  name: string;
  type: string;
  icon: string;
  size_bytes: number;
  timestamp: string;
}

export async function sendQuery(
  query: string,
  sessionId: string,
  useAgents = false,
  model?: string
): Promise<QueryResponse> {
  const { data } = await api.post('/query', {
    query,
    session_id: sessionId,
    use_agents: useAgents,
    top_k: 5,
    model: model || undefined,
  });
  return data;
}

export async function uploadFile(
  file: File,
  onProgress?: (pct: number) => void
): Promise<{ document_id: string }> {
  const form = new FormData();
  form.append('file', file);
  const { data } = await api.post('/upload_document', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (e) => {
      if (onProgress && e.total) {
        onProgress(Math.round((e.loaded / e.total) * 100));
      }
    },
  });
  return data;
}

export async function uploadUrl(url: string): Promise<{ document_id: string }> {
  const form = new FormData();
  form.append('url', url);
  const { data } = await api.post('/upload_document', form);
  return data;
}

export async function uploadText(text: string): Promise<{ document_id: string }> {
  const form = new FormData();
  form.append('text', text);
  const { data } = await api.post('/upload_document', form);
  return data;
}

export async function researchTopic(topic: string, depth = 2, sessionId?: string, model?: string) {
  const { data } = await api.post('/research_task', {
    topic,
    depth,
    session_id: sessionId,
    model: model || undefined,
  });
  return data;
}

export async function getKnowledgeGraph(limit = 150): Promise<GraphData> {
  const { data } = await api.get(`/knowledge_graph?limit=${limit}`);
  return data;
}

export async function getModels(): Promise<LLMModel[]> {
  const { data } = await api.get('/models');
  return data.models;
}

export async function getSources(): Promise<{ sources: IngestedSource[]; total: number }> {
  const { data } = await api.get('/sources');
  return data;
}

export async function deleteSource(docId: string): Promise<{ status: string; doc_id: string }> {
  const { data } = await api.delete(`/sources/${docId}`);
  return data;
}

export async function checkHealth(): Promise<boolean> {
  try {
    const { data } = await axios.get(`${BASE}/health`);
    return data.status === 'healthy';
  } catch {
    return false;
  }
}

export type StreamEvent =
  | { type: 'status'; text: string }
  | { type: 'token'; text: string }
  | { type: 'done'; sources: Source[]; confidence: number; confidence_breakdown: ConfidenceBreakdown; reasoning_chain: string[]; session_id: string; model_used: string; related_questions: string[]; sub_queries: string[] }
  | { type: 'error'; text: string };

export async function* sendQueryStream(
  query: string,
  sessionId: string,
  useAgents = false,
  model?: string,
  topK = 5,
  sourceFilter?: string[],
  fastMode = false,
): AsyncGenerator<StreamEvent> {
  const response = await fetch(`${BASE}/api/v1/query/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      query,
      session_id: sessionId,
      use_agents: useAgents,
      top_k: topK,
      model: model || undefined,
      source_filter: sourceFilter && sourceFilter.length > 0 ? sourceFilter : undefined,
      fast_mode: fastMode,
    }),
  });

  if (!response.ok || !response.body) {
    throw new Error(`Stream request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';
    for (const line of lines) {
      if (line.startsWith('data: ')) {
        try {
          const event = JSON.parse(line.slice(6)) as StreamEvent;
          yield event;
        } catch {
          // skip malformed
        }
      }
    }
  }
}
