import { useCallback, useRef } from 'react';
import { useApp } from '../contexts/AppContext';
import { clearChatHistory } from '../api/client';
import type { SSEChatEvent, ChatMessage } from '../types';

export function useChat() {
  const { state, dispatch } = useApp();
  const abortRef = useRef<AbortController | null>(null);

  // ── conversation management ──────────────────────────────────

  const createConversation = useCallback(() => {
    if (state.isStreaming) {
      abortRef.current?.abort();
      dispatch({ type: 'SET_STREAMING', payload: false });
    }
    dispatch({ type: 'CREATE_CONVERSATION' });
    dispatch({ type: 'SET_TAB', payload: 'chat' });
  }, [state.isStreaming, dispatch]);

  const switchConversation = useCallback(
    (id: string) => {
      if (id === state.activeConversationId) return;
      if (state.isStreaming) {
        abortRef.current?.abort();
        dispatch({ type: 'SET_STREAMING', payload: false });
      }
      dispatch({ type: 'SWITCH_CONVERSATION', payload: id });
    },
    [state.activeConversationId, state.isStreaming, dispatch],
  );

  const deleteConversation = useCallback(
    async (id: string) => {
      await clearChatHistory(id);
      dispatch({ type: 'DELETE_CONVERSATION', payload: id });
    },
    [dispatch],
  );

  // ── send message ─────────────────────────────────────────────

  const sendMessage = useCallback(
    async (message: string) => {
      if (!message.trim() || state.isStreaming) return;

      const conversationId = state.activeConversationId;
      if (!conversationId) return;

      // Add user message
      const userMsg = {
        id: crypto.randomUUID(),
        role: 'user' as const,
        content: message,
        timestamp: new Date().toISOString(),
      };
      dispatch({ type: 'ADD_MESSAGE', payload: userMsg });

      // Add placeholder assistant message
      const assistantId = crypto.randomUUID();
      const assistantMsg = {
        id: assistantId,
        role: 'assistant' as const,
        content: '',
        sources: [],
        tool_calls: [],
        timestamp: new Date().toISOString(),
      };
      dispatch({ type: 'ADD_MESSAGE', payload: assistantMsg });
      dispatch({ type: 'SET_STREAMING', payload: true });

      // Create abort controller
      abortRef.current = new AbortController();

      try {
        const response = await fetch('/api/chat/send', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message, conversation_id: conversationId }),
          signal: abortRef.current.signal,
        });

        if (!response.ok) {
          throw new Error(`服务器错误: ${response.status}`);
        }

        const reader = response.body?.getReader();
        if (!reader) throw new Error('无响应内容');

        const decoder = new TextDecoder();
        let buffer = '';
        let content = '';
        let sources: ChatMessage['sources'] = [];
        let toolCalls: ChatMessage['tool_calls'] = [];

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop() || '';

          for (const line of lines) {
            if (line.startsWith('data: ')) {
              try {
                const event: SSEChatEvent = JSON.parse(line.slice(6));

                switch (event.type) {
                  case 'sources':
                    sources = event.data as NonNullable<ChatMessage['sources']>;
                    dispatch({
                      type: 'UPDATE_LAST_MESSAGE',
                      payload: { sources: sources || undefined },
                    });
                    break;

                  case 'token':
                    content += event.data as string;
                    dispatch({
                      type: 'UPDATE_LAST_MESSAGE',
                      payload: { content },
                    });
                    break;

                  case 'tool_start': {
                    const newTc = {
                      name: (event.data as { name: string }).name,
                      input: (event.data as { input: unknown }).input,
                    };
                    toolCalls = toolCalls ? [...toolCalls, newTc] : [newTc];
                    dispatch({
                      type: 'UPDATE_LAST_MESSAGE',
                      payload: { tool_calls: toolCalls },
                    });
                    break;
                  }

                  case 'tool_end':
                    if (toolCalls && toolCalls.length > 0) {
                      const idx = toolCalls.length - 1;
                      const prev = toolCalls[idx];
                      toolCalls = [
                        ...toolCalls.slice(0, idx),
                        {
                          ...prev,
                          output: (event.data as { output: string }).output,
                        },
                      ] as typeof toolCalls;
                      dispatch({
                        type: 'UPDATE_LAST_MESSAGE',
                        payload: { tool_calls: toolCalls },
                      });
                    }
                    break;

                  case 'done':
                    dispatch({ type: 'SET_STREAMING', payload: false });
                    break;

                  case 'error':
                    dispatch({
                      type: 'UPDATE_LAST_MESSAGE',
                      payload: {
                        content: `错误: ${(event.data as { message: string }).message}`,
                      },
                    });
                    dispatch({ type: 'SET_STREAMING', payload: false });
                    break;
                }
              } catch {
                // Skip parse errors for incomplete SSE lines
              }
            }
          }
        }
      } catch (err: unknown) {
        if (err instanceof Error && err.name === 'AbortError') return;
        dispatch({
          type: 'UPDATE_LAST_MESSAGE',
          payload: {
            content: `错误: ${err instanceof Error ? err.message : '未知错误'}`,
          },
        });
      } finally {
        dispatch({ type: 'SET_STREAMING', payload: false });
      }
    },
    [state.isStreaming, state.activeConversationId, dispatch],
  );

  const stopStreaming = useCallback(() => {
    abortRef.current?.abort();
    dispatch({ type: 'SET_STREAMING', payload: false });
  }, [dispatch]);

  const clearMessages = useCallback(async () => {
    if (state.activeConversationId) {
      await clearChatHistory(state.activeConversationId);
    }
    dispatch({ type: 'CLEAR_MESSAGES' });
  }, [state.activeConversationId, dispatch]);

  return {
    messages: state.messages,
    isStreaming: state.isStreaming,
    conversations: state.conversations,
    activeConversationId: state.activeConversationId,
    sendMessage,
    stopStreaming,
    clearMessages,
    createConversation,
    switchConversation,
    deleteConversation,
  };
}
