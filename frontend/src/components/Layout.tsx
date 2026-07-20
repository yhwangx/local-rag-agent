import { Sidebar } from './Sidebar';
import { ChatWindow } from './ChatWindow';
import { DocumentPanel } from './DocumentPanel';
import { SettingsPanel } from './SettingsPanel';
import { useApp } from '../contexts/AppContext';

export function Layout() {
  const { state } = useApp();

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />

      <main className="flex-1 flex flex-col min-w-0">
        {state.activeTab === 'chat' && <ChatWindow />}
        {state.activeTab === 'documents' && <DocumentPanel />}
        {state.activeTab === 'settings' && <SettingsPanel />}
      </main>
    </div>
  );
}
