import type { ChatMessage } from '../types';
import { User, Bot, Wrench } from 'lucide-react';
import { ToolCallCard } from './ToolCallCard';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface Props {
  message: ChatMessage;
  isStreaming: boolean;
}

export function MessageBubble({ message, isStreaming }: Props) {
  const isUser = message.role === 'user';
  const isAssistant = message.role === 'assistant';

  return (
    <div className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}>
      {/* Avatar */}
      {!isUser && (
        <div
          className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${
            message.role === 'tool'
              ? 'bg-amber-100 text-amber-700'
              : 'bg-indigo-100 text-indigo-700'
          }`}
        >
          {message.role === 'tool' ? (
            <Wrench size={16} />
          ) : (
            <Bot size={16} />
          )}
        </div>
      )}

      {/* Content */}
      <div className={`max-w-[80%] ${isUser ? 'order-first' : ''}`}>
        {/* Sources */}
        {message.sources && message.sources.length > 0 && (
          <details className="mb-2">
            <summary className="text-xs text-gray-400 cursor-pointer hover:text-gray-600">
              📚 {message.sources.length} 个来源
            </summary>
            <div className="mt-1 space-y-1">
              {message.sources.map((s, i) => (
                <div
                  key={i}
                  className="text-xs bg-gray-100 rounded p-2 text-gray-600"
                >
                  <span className="font-medium">{s.source}</span> — Chunk #{s.chunk_index}
                  <p className="mt-0.5 text-gray-400 line-clamp-2">
                    {s.content_preview}
                  </p>
                </div>
              ))}
            </div>
          </details>
        )}

        {/* Tool calls */}
        {message.tool_calls?.map((tc, i) => (
          <ToolCallCard key={i} toolCall={tc} />
        ))}

        {/* Message bubble */}
        <div
          className={`rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
            isUser
              ? 'bg-indigo-600 text-white whitespace-pre-wrap'
              : isAssistant
                ? 'bg-white border border-gray-200 text-gray-800 shadow-sm markdown-body'
                : 'bg-amber-50 border border-amber-200 text-amber-900 whitespace-pre-wrap'
          } ${isStreaming ? 'streaming-cursor' : ''}`}
        >
          {isAssistant ? (
            <Markdown remarkPlugins={[remarkGfm]}>
              {message.content || (isStreaming ? '' : '...')}
            </Markdown>
          ) : (
            message.content || (isStreaming ? '' : '...')
          )}
        </div>

        {/* Timestamp */}
        <p
          className={`text-xs text-gray-400 mt-1 ${
            isUser ? 'text-right' : 'text-left'
          }`}
        >
          {new Date(message.timestamp).toLocaleTimeString()}
        </p>
      </div>

      {/* User avatar */}
      {isUser && (
        <div className="w-8 h-8 rounded-full bg-gray-200 flex items-center justify-center shrink-0">
          <User size={16} className="text-gray-600" />
        </div>
      )}
    </div>
  );
}
