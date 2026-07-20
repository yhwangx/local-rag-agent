import { useApp } from '../contexts/AppContext';
import { useChat } from '../hooks/useChat';
import { formatRelativeTime } from '../utils/time';
import {
  MessageSquare,
  FileText,
  Settings,
  Plus,
  Trash2,
} from 'lucide-react';

const tabs = [
  { id: 'chat' as const, label: '对话', icon: MessageSquare },
  { id: 'documents' as const, label: '文档', icon: FileText },
  { id: 'settings' as const, label: '设置', icon: Settings },
];

export function Sidebar() {
  const { state, dispatch } = useApp();
  const {
    conversations,
    activeConversationId,
    createConversation,
    switchConversation,
    deleteConversation,
  } = useChat();

  const showConvList = state.activeTab === 'chat';

  const handleDelete = (e: React.MouseEvent, id: string, title: string) => {
    e.stopPropagation();
    if (window.confirm(`确定要删除「${title}」吗？`)) {
      deleteConversation(id);
    }
  };

  return (
    <aside className="w-16 md:w-56 bg-white border-r border-gray-200 flex flex-col shrink-0">
      {/* Logo */}
      <div className="h-14 flex items-center justify-center md:justify-start px-3 border-b border-gray-200">
        <span className="text-indigo-600 font-bold text-lg hidden md:block">
          📄 RAG Agent
        </span>
        <span className="text-indigo-600 font-bold text-lg md:hidden">📄</span>
      </div>

      {/* Navigation */}
      <nav className="py-4 space-y-1 px-2">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = state.activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => dispatch({ type: 'SET_TAB', payload: tab.id })}
              className={`
                w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium
                transition-colors duration-150
                ${isActive
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'
                }
              `}
            >
              <Icon size={20} />
              <span className="hidden md:block">{tab.label}</span>
            </button>
          );
        })}
      </nav>

      {/* Conversation list — only visible on chat tab, hidden on mobile */}
      {showConvList && (
        <div className="hidden md:flex flex-col flex-1 min-h-0 border-t border-gray-100">
          {/* New conversation button */}
          <div className="px-3 pt-3 pb-2">
            <button
              onClick={createConversation}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm font-medium text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors"
            >
              <Plus size={18} />
              <span>新对话</span>
            </button>
          </div>

          {/* Conversation list */}
          <div className="overflow-y-auto flex-1 px-2 pb-2 space-y-0.5">
            {conversations
              .slice()
              .sort(
                (a, b) =>
                  new Date(b.updatedAt).getTime() -
                  new Date(a.updatedAt).getTime(),
              )
              .map((conv) => {
                const isActive = conv.id === activeConversationId;
                return (
                  <button
                    key={conv.id}
                    onClick={() => switchConversation(conv.id)}
                    className={`
                      group w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm
                      transition-colors duration-150 text-left
                      ${isActive
                        ? 'bg-indigo-50 text-indigo-700'
                        : 'text-gray-700 hover:bg-gray-100'
                      }
                    `}
                  >
                    <MessageSquare
                      size={16}
                      className="shrink-0 text-gray-400"
                    />
                    <div className="flex-1 min-w-0">
                      <div
                        className="truncate font-medium text-xs leading-tight"
                        title={conv.title}
                      >
                        {conv.title}
                      </div>
                      <div className="text-[10px] text-gray-400 mt-0.5">
                        {formatRelativeTime(conv.updatedAt)}
                      </div>
                    </div>
                    <button
                      onClick={(e) => handleDelete(e, conv.id, conv.title)}
                      className={`
                        p-0.5 rounded opacity-0 group-hover:opacity-100
                        hover:bg-red-100 hover:text-red-600 text-gray-400
                        transition-all shrink-0
                        ${isActive ? 'opacity-100' : ''}
                      `}
                      title="删除对话"
                    >
                      <Trash2 size={14} />
                    </button>
                  </button>
                );
              })}
          </div>
        </div>
      )}

      {/* Footer version */}
      <div className="p-3 border-t border-gray-200 text-xs text-gray-400 text-center hidden md:block">
        v0.1.0
      </div>
    </aside>
  );
}
