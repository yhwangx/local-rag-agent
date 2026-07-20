export interface ConversationMeta {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
}

export interface DocumentInfo {
  id: string;
  filename: string;
  file_type: string;
  size_bytes: number;
  chunk_count: number;
  uploaded_at: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'tool';
  content: string;
  tool_calls?: Array<{
    name: string;
    input: unknown;
    output?: string;
  }>;
  sources?: Array<{
    source: string;
    chunk_index: number;
    content_preview: string;
  }>;
  timestamp: string;
}

export interface SSEChatEvent {
  type: 'token' | 'sources' | 'tool_start' | 'tool_end' | 'done' | 'error';
  data: unknown;
}

export interface AppSettings {
  ollama_base_url: string;
  llm_model: string;
  embedding_model: string;
  chunk_size: number;
  chunk_overlap: number;
  temperature: number;
  max_tokens: number;
  agent_search_mode: string;
}

export interface ToolInfo {
  name: string;
  description: string;
}
