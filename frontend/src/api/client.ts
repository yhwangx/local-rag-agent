const API_BASE = '/api';

export async function uploadDocument(file: File): Promise<{
  success: boolean;
  task_id?: string;
  message: string;
  document?: import('../types').DocumentInfo;
}> {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetch(`${API_BASE}/documents/upload`, {
    method: 'POST',
    body: formData,
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || 'Upload failed');
  }
  return res.json();
}

export async function listDocuments(): Promise<{
  documents: import('../types').DocumentInfo[];
}> {
  const res = await fetch(`${API_BASE}/documents`);
  if (!res.ok) throw new Error('Failed to list documents');
  return res.json();
}

export async function deleteDocument(docId: string): Promise<{
  success: boolean;
  message: string;
}> {
  const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(docId)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || 'Failed to delete document');
  }
  return res.json();
}

export async function listTools(): Promise<{
  tools: import('../types').ToolInfo[];
}> {
  const res = await fetch(`${API_BASE}/tools`);
  if (!res.ok) throw new Error('Failed to list tools');
  return res.json();
}

export async function getSettings(): Promise<import('../types').AppSettings> {
  const res = await fetch(`${API_BASE}/settings`);
  if (!res.ok) throw new Error('Failed to get settings');
  return res.json();
}

export async function updateSettings(
  settings: Partial<import('../types').AppSettings>
): Promise<import('../types').AppSettings> {
  const res = await fetch(`${API_BASE}/settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(settings),
  });
  if (!res.ok) throw new Error('Failed to update settings');
  return res.json();
}

export async function importFromDirectory(path: string): Promise<{
  task_id: string;
  message: string;
  files_found: number;
}> {
  const res = await fetch(`${API_BASE}/documents/import-dir`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || 'Import failed');
  }
  return res.json();
}

export async function getImportTaskStatus(taskId: string): Promise<{
  task_id: string;
  status: string;
  progress: number;
  filename: string;
  chunk_count?: number;
  error?: string;
}> {
  const res = await fetch(`${API_BASE}/documents/status/${taskId}`);
  if (!res.ok) throw new Error('Failed to get task status');
  return res.json();
}

export async function clearChatHistory(conversationId = 'default'): Promise<void> {
  await fetch(`${API_BASE}/chat/history?conversation_id=${conversationId}`, {
    method: 'DELETE',
  });
}

export async function getChatHistory(conversationId = 'default'): Promise<{
  conversation_id: string;
  messages: Array<{ role: string; content: string }>;
}> {
  const res = await fetch(`${API_BASE}/chat/history?conversation_id=${conversationId}`);
  if (!res.ok) throw new Error('Failed to get chat history');
  return res.json();
}
