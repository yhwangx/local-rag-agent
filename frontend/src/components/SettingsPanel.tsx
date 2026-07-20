import { useState, useEffect } from 'react';
import { getSettings, updateSettings as apiUpdateSettings } from '../api/client';
import { Save, Loader2, Check } from 'lucide-react';
import type { AppSettings } from '../types';

export function SettingsPanel() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    getSettings()
      .then(setSettings)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const updated = await apiUpdateSettings(settings);
      setSettings(updated);
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } catch (err) {
      console.error('Failed to save settings:', err);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <Loader2 size={24} className="animate-spin text-gray-400" />
      </div>
    );
  }

  if (!settings) {
    return (
      <div className="flex items-center justify-center h-full text-gray-400">
        设置加载失败
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="h-14 flex items-center justify-between px-6 border-b border-gray-200 bg-white shrink-0">
        <h2 className="font-semibold text-gray-800">Settings</h2>
        <button
          onClick={handleSave}
          disabled={saving}
          className={`
            flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium
            transition-colors duration-150
            ${saved
              ? 'bg-green-500 text-white'
              : 'bg-indigo-600 hover:bg-indigo-700 text-white'
            }
          `}
        >
          {saving ? (
            <Loader2 size={16} className="animate-spin" />
          ) : saved ? (
            <Check size={16} />
          ) : (
            <Save size={16} />
          )}
          {saved ? '已保存!' : '保存'}
        </button>
      </div>

      {/* Form */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-lg space-y-6">
          {/* Ollama settings */}
          <fieldset className="space-y-4">
            <legend className="text-sm font-semibold text-gray-700 uppercase tracking-wide">
              Ollama 连接
            </legend>

            <div>
              <label className="block text-sm font-medium text-gray-600 mb-1">
                基础地址
              </label>
              <input
                type="text"
                value={settings.ollama_base_url}
                onChange={(e) =>
                  setSettings({ ...settings, ollama_base_url: e.target.value })
                }
                className="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm
                           focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-600 mb-1">
                LLM 模型
              </label>
              <input
                type="text"
                value={settings.llm_model}
                onChange={(e) =>
                  setSettings({ ...settings, llm_model: e.target.value })
                }
                className="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm
                           focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
              />
              <p className="mt-1 text-xs text-gray-400">
                例如：qwen3:latest, llama3.2:latest, mistral:latest
              </p>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-600 mb-1">
                嵌入模型
              </label>
              <input
                type="text"
                value={settings.embedding_model}
                onChange={(e) =>
                  setSettings({ ...settings, embedding_model: e.target.value })
                }
                className="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm
                           focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
              />
              <p className="mt-1 text-xs text-gray-400">
                例如：nomic-embed-text:latest
              </p>
            </div>
          </fieldset>

          {/* Agent Search Mode */}
          <fieldset className="space-y-3">
            <legend className="text-sm font-semibold text-gray-700 uppercase tracking-wide">
              Agent 搜索模式
            </legend>

            <div className="space-y-2">
              <label className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer hover:bg-gray-50 transition-colors ${settings.agent_search_mode === 'local_only' ? 'border-indigo-500 bg-indigo-50' : 'border-gray-200'}`}>
                <input
                  type="radio"
                  name="agent_search_mode"
                  value="local_only"
                  checked={settings.agent_search_mode === 'local_only'}
                  onChange={(e) => setSettings({ ...settings, agent_search_mode: e.target.value })}
                  className="mt-0.5 accent-indigo-600"
                />
                <div>
                  <div className="text-sm font-medium text-gray-800">仅本地知识库</div>
                  <div className="text-xs text-gray-500 mt-0.5">
                    严格限定在已上传的文档中查找，不访问互联网。LLM 只做润色和拼接，不会用自己的知识编造答案。
                  </div>
                </div>
              </label>

              <label className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer hover:bg-gray-50 transition-colors ${settings.agent_search_mode === 'local_first' ? 'border-indigo-500 bg-indigo-50' : 'border-gray-200'}`}>
                <input
                  type="radio"
                  name="agent_search_mode"
                  value="local_first"
                  checked={settings.agent_search_mode === 'local_first'}
                  onChange={(e) => setSettings({ ...settings, agent_search_mode: e.target.value })}
                  className="mt-0.5 accent-indigo-600"
                />
                <div>
                  <div className="text-sm font-medium text-gray-800">本地优先 + 网络回退</div>
                  <div className="text-xs text-gray-500 mt-0.5">
                    先搜索本地文档，未找到结果时自动回退到互联网搜索。
                  </div>
                </div>
              </label>
            </div>
          </fieldset>

          {/* Chunking */}
          <fieldset className="space-y-4">
            <legend className="text-sm font-semibold text-gray-700 uppercase tracking-wide">
              文档分块
            </legend>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-600 mb-1">
                  分块大小
                </label>
                <input
                  type="number"
                  value={settings.chunk_size}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      chunk_size: parseInt(e.target.value) || 1000,
                    })
                  }
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm
                             focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-600 mb-1">
                  重叠大小
                </label>
                <input
                  type="number"
                  value={settings.chunk_overlap}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      chunk_overlap: parseInt(e.target.value) || 200,
                    })
                  }
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm
                             focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                />
              </div>
            </div>
          </fieldset>

          {/* Generation */}
          <fieldset className="space-y-4">
            <legend className="text-sm font-semibold text-gray-700 uppercase tracking-wide">
              Generation
            </legend>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-600 mb-1">
                  Temperature
                </label>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  max="2"
                  value={settings.temperature}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      temperature: parseFloat(e.target.value) || 0.7,
                    })
                  }
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm
                             focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-600 mb-1">
                  最大 Token 数
                </label>
                <input
                  type="number"
                  value={settings.max_tokens}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      max_tokens: parseInt(e.target.value) || 4096,
                    })
                  }
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm
                             focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                />
              </div>
            </div>
          </fieldset>
        </div>
      </div>
    </div>
  );
}
