import { useRef, useEffect } from 'react';
import { useChat } from '../hooks/useChat';
import { useApp } from '../contexts/AppContext';
import { ChatInput } from './ChatInput';
import { MessageBubble } from './MessageBubble';
import { Trash2 } from 'lucide-react';

export function ChatWindow() {
  const {
    messages,
    isStreaming,
    conversations,
    activeConversationId,
    sendMessage,
    stopStreaming,
    clearMessages,
  } = useChat();
  const { state } = useApp();
  const bottomRef = useRef<HTMLDivElement>(null);

  const activeConv = conversations.find((c) => c.id === activeConversationId);
  const title = activeConv?.title ?? '对话';

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="h-14 flex items-center justify-between px-6 border-b border-gray-200 bg-white shrink-0">
        <div>
          <h2 className="font-semibold text-gray-800" title={title}>
            {title}
          </h2>
          <p className="text-xs text-gray-400">
            向你的文档提问，获取智能回答
          </p>
        </div>
        <button
          onClick={clearMessages}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm text-gray-500 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
          title="清空对话"
        >
          <Trash2 size={16} />
          <span className="hidden sm:inline">清空</span>
        </button>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-6">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-gray-400">
            <div className="text-6xl mb-4">💬</div>
            <p className="text-lg font-medium mb-2">暂无消息</p>
            <p className="text-sm">
              上传文档后开始提问吧！
            </p>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-4">
            {messages.map((msg) => (
              <MessageBubble
                key={msg.id}
                message={msg}
                isStreaming={
                  isStreaming &&
                  msg.role === 'assistant' &&
                  msg === messages[messages.length - 1]
                }
              />
            ))}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="shrink-0">
        <ChatInput
          onSend={sendMessage}
          onStop={stopStreaming}
          isStreaming={isStreaming}
        />
      </div>
    </div>
  );
}
