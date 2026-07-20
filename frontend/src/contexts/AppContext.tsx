import { createContext, useContext, useReducer, type ReactNode } from 'react';
import type { ChatMessage, AppSettings, ConversationMeta } from '../types';

// ── localStorage keys ─────────────────────────────────────────────
const CONVERSATIONS_KEY = 'rag_agent_conversations';
const OLD_MESSAGES_KEY = 'rag_agent_messages'; // legacy key for migration
const MESSAGES_KEY_PREFIX = 'rag_agent_messages_';

// ── localStorage helpers ──────────────────────────────────────────

function loadConversations(): ConversationMeta[] {
  try {
    const raw = localStorage.getItem(CONVERSATIONS_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch { /* corrupted — ignore */ }
  return [];
}

function saveConversations(convs: ConversationMeta[]): void {
  try {
    localStorage.setItem(CONVERSATIONS_KEY, JSON.stringify(convs));
  } catch { /* storage full */ }
}

function loadMessagesForConversation(id: string): ChatMessage[] {
  try {
    const raw = localStorage.getItem(MESSAGES_KEY_PREFIX + id);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch { /* corrupted */ }
  return [];
}

function saveMessagesForConversation(id: string, msgs: ChatMessage[]): void {
  try {
    localStorage.setItem(MESSAGES_KEY_PREFIX + id, JSON.stringify(msgs));
  } catch { /* storage full */ }
}

function removeConversationData(id: string): void {
  try {
    localStorage.removeItem(MESSAGES_KEY_PREFIX + id);
  } catch { /* ignore */ }
}

// ── migration: old single-message key → new multi-conversation ────

function tryMigrate(): ConversationMeta[] | null {
  try {
    const oldRaw = localStorage.getItem(OLD_MESSAGES_KEY);
    if (!oldRaw) return null;
    const oldMessages = JSON.parse(oldRaw);
    if (!Array.isArray(oldMessages) || oldMessages.length === 0) {
      localStorage.removeItem(OLD_MESSAGES_KEY);
      return null;
    }
    // create a conversation from the old messages
    const now = new Date().toISOString();
    const firstUserMsg = oldMessages.find(
      (m: { role: string }) => m.role === 'user',
    ) as { content: string } | undefined;
    const title = firstUserMsg
      ? firstUserMsg.content.slice(0, 30) + (firstUserMsg.content.length > 30 ? '...' : '')
      : '迁移的对话';
    const conv: ConversationMeta = { id: crypto.randomUUID(), title, createdAt: now, updatedAt: now };
    saveConversations([conv]);
    saveMessagesForConversation(conv.id, oldMessages);
    localStorage.removeItem(OLD_MESSAGES_KEY);
    return [conv];
  } catch {
    localStorage.removeItem(OLD_MESSAGES_KEY);
    return null;
  }
}

function createDefaultConversation(): ConversationMeta {
  const now = new Date().toISOString();
  const conv: ConversationMeta = { id: crypto.randomUUID(), title: '新对话', createdAt: now, updatedAt: now };
  saveConversations([conv]);
  saveMessagesForConversation(conv.id, []);
  return conv;
}

// ── State & Actions ───────────────────────────────────────────────

export interface AppState {
  conversations: ConversationMeta[];
  activeConversationId: string | null;
  messages: ChatMessage[];
  isStreaming: boolean;
  settings: AppSettings | null;
  activeTab: 'chat' | 'documents' | 'settings';
}

export type Action =
  | { type: 'CREATE_CONVERSATION' }
  | { type: 'SWITCH_CONVERSATION'; payload: string }
  | { type: 'DELETE_CONVERSATION'; payload: string }
  | { type: 'RENAME_CONVERSATION'; payload: { id: string; title: string } }
  | { type: 'ADD_MESSAGE'; payload: ChatMessage }
  | { type: 'UPDATE_LAST_MESSAGE'; payload: Partial<ChatMessage> }
  | { type: 'SET_STREAMING'; payload: boolean }
  | { type: 'SET_SETTINGS'; payload: AppSettings }
  | { type: 'SET_TAB'; payload: 'chat' | 'documents' | 'settings' }
  | { type: 'CLEAR_MESSAGES' }
  | { type: 'LOAD_MESSAGES'; payload: ChatMessage[] };

// ── initial state builder ─────────────────────────────────────────

function buildInitialState(): {
  conversations: ConversationMeta[];
  activeConversationId: string | null;
  messages: ChatMessage[];
} {
  // 1) try to load existing conversations
  let convs = loadConversations();

  // 2) try migration from old single-key format
  if (convs.length === 0) {
    const migrated = tryMigrate();
    if (migrated) convs = migrated;
  }

  // 3) if still empty, create a default conversation
  if (convs.length === 0) {
    const defaultConv = createDefaultConversation();
    return {
      conversations: [defaultConv],
      activeConversationId: defaultConv.id,
      messages: [],
    };
  }

  // 4) pick most recently updated conversation as active
  const sorted = [...convs].sort(
    (a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime(),
  );
  const activeId = sorted[0].id;
  const messages = loadMessagesForConversation(activeId);

  return { conversations: convs, activeConversationId: activeId, messages };
}

const initial = buildInitialState();

const initialState: AppState = {
  ...initial,
  isStreaming: false,
  settings: null,
  activeTab: 'chat',
};

// ── reducer ───────────────────────────────────────────────────────

function reducer(state: AppState, action: Action): AppState {
  switch (action.type) {
    // ── conversation-level actions ──────────────────────────────

    case 'CREATE_CONVERSATION': {
      const now = new Date().toISOString();
      const conv: ConversationMeta = { id: crypto.randomUUID(), title: '新对话', createdAt: now, updatedAt: now };
      const newConvs = [conv, ...state.conversations];
      saveConversations(newConvs);
      saveMessagesForConversation(conv.id, []);
      return { ...state, conversations: newConvs, activeConversationId: conv.id, messages: [] };
    }

    case 'SWITCH_CONVERSATION': {
      const msgs = loadMessagesForConversation(action.payload);
      return { ...state, activeConversationId: action.payload, messages: msgs };
    }

    case 'DELETE_CONVERSATION': {
      const targetId = action.payload;
      const remaining = state.conversations.filter((c) => c.id !== targetId);
      removeConversationData(targetId);

      if (remaining.length === 0) {
        // last conversation deleted — create a fresh one
        const now = new Date().toISOString();
        const conv: ConversationMeta = { id: crypto.randomUUID(), title: '新对话', createdAt: now, updatedAt: now };
        saveConversations([conv]);
        saveMessagesForConversation(conv.id, []);
        return { ...state, conversations: [conv], activeConversationId: conv.id, messages: [] };
      }

      saveConversations(remaining);

      if (state.activeConversationId === targetId) {
        // switched to most recently updated remaining
        const sorted = [...remaining].sort(
          (a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime(),
        );
        const newActiveId = sorted[0].id;
        const msgs = loadMessagesForConversation(newActiveId);
        return { ...state, conversations: remaining, activeConversationId: newActiveId, messages: msgs };
      }

      return { ...state, conversations: remaining };
    }

    case 'RENAME_CONVERSATION': {
      const now = new Date().toISOString();
      const newConvs = state.conversations.map((c) =>
        c.id === action.payload.id
          ? { ...c, title: action.payload.title, updatedAt: now }
          : c,
      );
      saveConversations(newConvs);
      return { ...state, conversations: newConvs };
    }

    // ── message-level actions ────────────────────────────────────

    case 'ADD_MESSAGE': {
      const newMessages = [...state.messages, action.payload];
      if (state.activeConversationId) {
        saveMessagesForConversation(state.activeConversationId, newMessages);

        // auto-title: use first user message as conversation title
        const conv = state.conversations.find((c) => c.id === state.activeConversationId);
        if (conv && conv.title === '新对话' && action.payload.role === 'user') {
          const raw = action.payload.content.trim();
          const title = raw.slice(0, 30) + (raw.length > 30 ? '...' : '');
          const now = new Date().toISOString();
          const newConvs = state.conversations.map((c) =>
            c.id === conv.id ? { ...c, title, updatedAt: now } : c,
          );
          saveConversations(newConvs);
          return { ...state, messages: newMessages, conversations: newConvs };
        }

        // bump updatedAt
        const now = new Date().toISOString();
        const newConvs = state.conversations.map((c) =>
          c.id === state.activeConversationId ? { ...c, updatedAt: now } : c,
        );
        saveConversations(newConvs);
        return { ...state, messages: newMessages, conversations: newConvs };
      }
      return { ...state, messages: newMessages };
    }

    case 'UPDATE_LAST_MESSAGE': {
      const msgs = [...state.messages];
      const last = msgs[msgs.length - 1];
      if (last && last.role === 'assistant') {
        msgs[msgs.length - 1] = { ...last, ...action.payload };
        if (state.activeConversationId) {
          saveMessagesForConversation(state.activeConversationId, msgs);
        }
      }
      return { ...state, messages: msgs };
    }

    case 'CLEAR_MESSAGES': {
      if (state.activeConversationId) {
        saveMessagesForConversation(state.activeConversationId, []);
      }
      return { ...state, messages: [] };
    }

    case 'LOAD_MESSAGES':
      return { ...state, messages: action.payload };

    // ── simple setters ───────────────────────────────────────────

    case 'SET_STREAMING':
      return { ...state, isStreaming: action.payload };

    case 'SET_SETTINGS':
      return { ...state, settings: action.payload };

    case 'SET_TAB':
      return { ...state, activeTab: action.payload };

    default:
      return state;
  }
}

// ── context ─────────────────────────────────────────────────────

const AppContext = createContext<{
  state: AppState;
  dispatch: React.Dispatch<Action>;
} | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initialState);

  return (
    <AppContext.Provider value={{ state, dispatch }}>
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
