import { useRef, useState, useCallback } from 'react';
import { useDocuments } from '../hooks/useDocuments';
import { Upload, FileText, Trash2, Loader2, AlertCircle, FolderOpen, CheckCircle2 } from 'lucide-react';
import type { DocumentInfo } from '../types';
import { importFromDirectory, getImportTaskStatus } from '../api/client';

export function DocumentPanel() {
  const { documents, loading, error, upload, remove, refresh } = useDocuments();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);

  // 本地目录导入状态
  const [showDirInput, setShowDirInput] = useState(false);
  const [dirPath, setDirPath] = useState('');
  const [importing, setImporting] = useState(false);
  const [importProgress, setImportProgress] = useState(0);
  const [importStatus, setImportStatus] = useState('');
  const [importResult, setImportResult] = useState<{
    message: string;
    imported: Array<{ filename: string; relative_path: string; chunks: number; status: string }>;
    errors: Array<{ filename: string; relative_path: string; error: string }>;
  } | null>(null);

  const handleFile = useCallback(
    async (file: File) => {
      setUploading(true);
      try {
        await upload(file);
      } catch {
        // Error handled by hook
      } finally {
        setUploading(false);
      }
    },
    [upload]
  );

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      const file = e.dataTransfer.files[0];
      if (file) handleFile(file);
    },
    [handleFile]
  );

  const handleImportDir = useCallback(async () => {
    if (!dirPath.trim()) return;
    setImporting(true);
    setImportResult(null);
    setImportProgress(0);
    setImportStatus('正在提交导入任务...');

    try {
      // Step 1: Submit the import task (returns immediately with task_id)
      const result = await importFromDirectory(dirPath.trim());

      if (!result.task_id) {
        // No task_id means nothing to import or immediate response
        setImportResult({
          message: result.message || '导入完成',
          imported: [],
          errors: [],
        });
        await refresh();
        return;
      }

      // Step 2: Poll for progress
      let done = false;
      while (!done) {
        await new Promise(resolve => setTimeout(resolve, 800)); // Poll every 800ms
        const status = await getImportTaskStatus(result.task_id);

        setImportProgress(status.progress);
        setImportStatus(status.status === 'completed'
          ? '导入完成！'
          : status.status === 'error'
            ? `导入出错: ${status.error || '未知错误'}`
            : `正在处理文档 (${status.progress}%)...`);

        if (status.status === 'completed') {
          setImportResult({
            message: `成功导入 ${status.filename}${status.chunk_count ? ` (${status.chunk_count} 个分块)` : ''}`,
            imported: [{
              filename: status.filename,
              relative_path: '',
              chunks: status.chunk_count || 0,
              status: 'ok',
            }],
            errors: [],
          });
          done = true;
        } else if (status.status === 'error') {
          setImportResult({
            message: status.error || '导入失败',
            imported: [],
            errors: [],
          });
          done = true;
        }
      }

      await refresh();
    } catch (err) {
      setImportResult({
        message: err instanceof Error ? err.message : '导入失败',
        imported: [],
        errors: [],
      });
    } finally {
      setImporting(false);
      setImportProgress(0);
    }
  }, [dirPath, refresh]);

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="h-14 flex items-center px-6 border-b border-gray-200 bg-white shrink-0">
        <h2 className="font-semibold text-gray-800">文档</h2>
        <span className="ml-2 text-sm text-gray-400">
          （共 {documents.length} 个）
        </span>
      </div>

      {/* Upload zone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        className={`
          m-4 p-8 border-2 border-dashed rounded-2xl text-center cursor-pointer
          transition-colors duration-150
          ${dragOver
            ? 'border-indigo-400 bg-indigo-50'
            : 'border-gray-300 hover:border-indigo-300 hover:bg-gray-50'
          }
          ${uploading ? 'opacity-50 pointer-events-none' : ''}
        `}
      >
        <input
          ref={fileInputRef}
          type="file"
          className="hidden"
          accept=".pdf,.txt,.md,.csv,.docx,.pptx,.epub,.html,.htm"
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) handleFile(file);
            e.currentTarget.value = '';
          }}
        />
        {uploading ? (
          <div className="flex flex-col items-center gap-2 text-indigo-600">
            <Loader2 size={32} className="animate-spin" />
            <span className="text-sm font-medium">正在上传并处理中...</span>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2 text-gray-500">
            <Upload size={32} className="text-gray-400" />
            <span className="text-sm font-medium">
              拖放文件到此处或点击上传
            </span>
            <span className="text-xs text-gray-400">
              支持 PDF、TXT、MD、CSV、DOCX、PPTX、EPUB、HTML 格式
            </span>
          </div>
        )}
      </div>

      {/* 本地目录导入 */}
      <div className="mx-4 mb-4">
        <button
          onClick={(e) => { e.stopPropagation(); setShowDirInput(!showDirInput); }}
          className="flex items-center gap-2 px-4 py-2.5 w-full bg-white border border-gray-200 rounded-xl
                     text-sm text-gray-600 hover:border-indigo-300 hover:text-indigo-600
                     transition-colors duration-150"
        >
          <FolderOpen size={18} />
          <span>从本地目录导入</span>
        </button>

        {showDirInput && (
          <div
            onClick={(e) => e.stopPropagation()}
            className="mt-2 p-4 bg-white border border-gray-200 rounded-xl space-y-3"
          >
            <p className="text-xs text-gray-500">
              输入本地文件夹的绝对路径，该文件夹中所有支持的文档文件（包括子文件夹中的）将被导入。
            </p>
            <div className="flex gap-2">
              <input
                type="text"
                value={dirPath}
                onChange={(e) => setDirPath(e.target.value)}
                placeholder="例如 D:\my_documents 或 /home/user/docs"
                className="flex-1 px-3 py-2 text-sm border border-gray-300 rounded-lg
                           focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                onKeyDown={(e) => { if (e.key === 'Enter') handleImportDir(); }}
                disabled={importing}
              />
              <button
                onClick={handleImportDir}
                disabled={importing || !dirPath.trim()}
                className="px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg
                         hover:bg-indigo-700 disabled:bg-gray-300 disabled:cursor-not-allowed
                         transition-colors"
              >
                {importing ? (
                  <Loader2 size={16} className="animate-spin" />
                ) : (
                  '导入'
                )}
              </button>
            </div>

            {/* Import progress */}
            {importing && (
              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm text-indigo-600">
                  <Loader2 size={16} className="animate-spin" />
                  <span>{importStatus}</span>
                </div>
                {importProgress > 0 && (
                  <div className="w-full bg-gray-200 rounded-full h-2">
                    <div
                      className="bg-indigo-600 h-2 rounded-full transition-all duration-300"
                      style={{ width: `${importProgress}%` }}
                    />
                  </div>
                )}
              </div>
            )}

            {/* Import result */}
            {importResult && !importing && (
              <div className="space-y-2 text-xs">
                <p className={`font-medium ${importResult.errors?.length > 0 ? 'text-amber-700' : 'text-green-700'}`}>
                  {importResult.message}
                </p>
                {importResult.imported?.length > 0 && (
                  <div className="max-h-32 overflow-y-auto space-y-1">
                    {importResult.imported.map((item, i) => (
                      <div key={i} className="flex items-center gap-2 text-green-700 bg-green-50 rounded px-2 py-1">
                        <CheckCircle2 size={12} />
                        <span className="flex-1 truncate">{item.filename}</span>
                        <span className="text-gray-400 shrink-0">{item.chunks} 个分块</span>
                      </div>
                    ))}
                  </div>
                )}
                {importResult.errors?.map((err, i) => (
                  <div key={i} className="text-red-600 bg-red-50 rounded px-2 py-1">
                    <span className="font-medium">{err.filename}</span>: {err.error}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="mx-4 mb-4 p-3 bg-red-50 border border-red-200 rounded-xl flex items-center gap-2 text-sm text-red-700">
          <AlertCircle size={16} />
          {error}
        </div>
      )}

      {/* Document list */}
      <div className="flex-1 overflow-y-auto px-4 pb-4">
        {loading ? (
          <div className="flex justify-center py-8">
            <Loader2 size={24} className="animate-spin text-gray-400" />
          </div>
        ) : documents.length === 0 ? (
          <div className="flex flex-col items-center py-12 text-gray-400">
            <FileText size={48} className="mb-3" />
            <p className="text-sm">暂无已上传的文档</p>
            <p className="text-xs mt-1">上传文件或导入本地文件夹</p>
          </div>
        ) : (
          <div className="space-y-2">
            {documents.map((doc: DocumentInfo) => (
              <div
                key={doc.id}
                className="flex items-center gap-3 p-3 bg-white rounded-xl border border-gray-200 hover:border-gray-300 transition-colors"
              >
                <div className="w-10 h-10 rounded-lg bg-indigo-50 flex items-center justify-center shrink-0">
                  <FileText size={20} className="text-indigo-600" />
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800 truncate">
                    {doc.filename}
                  </p>
                  <p className="text-xs text-gray-400">
          {formatSize(doc.size_bytes)} · {doc.chunk_count} 个分块 ·{' '}
                    {new Date(doc.uploaded_at).toLocaleDateString()}
                  </p>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    remove(doc.id);
                  }}
                  className="p-2 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                >
                  <Trash2 size={16} />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
