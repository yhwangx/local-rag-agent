import { useState, useCallback, useEffect, useRef } from 'react';
import type { DocumentInfo } from '../types';
import { listDocuments, deleteDocument as apiDelete, uploadDocument, getImportTaskStatus } from '../api/client';

const POLL_INTERVAL_MS = 5000; // Auto-refresh every 5 seconds

export function useDocuments() {
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const loadingRef = useRef(false);
  const mountedRef = useRef(true);

  const refresh = useCallback(async () => {
    // Avoid overlapping requests
    if (loadingRef.current) return;
    loadingRef.current = true;
    setLoading(true);
    setError(null);
    try {
      const data = await listDocuments();
      if (mountedRef.current) {
        setDocuments(data.documents);
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : '加载文档失败');
      }
    } finally {
      if (mountedRef.current) {
        setLoading(false);
      }
      loadingRef.current = false;
    }
  }, []);

  // Initial load + periodic auto-refresh
  useEffect(() => {
    mountedRef.current = true;
    refresh();

    const interval = setInterval(() => {
      refresh();
    }, POLL_INTERVAL_MS);

    return () => {
      mountedRef.current = false;
      clearInterval(interval);
    };
  }, [refresh]);

  const upload = useCallback(
    async (file: File) => {
      setLoading(true);
      setError(null);
      try {
        const result = await uploadDocument(file);
        // Async mode: backend returns a task_id, poll until complete then refresh
        if (result.task_id) {
          let done = false;
          while (!done) {
            await new Promise(resolve => setTimeout(resolve, 800));
            try {
              const status = await getImportTaskStatus(result.task_id);
              if (status.status === 'completed' || status.status === 'error') {
                done = true;
              }
            } catch {
              // If status endpoint fails, stop polling
              done = true;
            }
          }
          await refresh();
        } else if (result.success) {
          // Sync mode: refresh immediately
          await refresh();
        }
        return result;
      } catch (err) {
        const msg = err instanceof Error ? err.message : '上传失败';
        setError(msg);
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [refresh]
  );

  const remove = useCallback(
    async (docId: string) => {
      setLoading(true);
      setError(null);
      try {
        await apiDelete(docId);
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : '删除失败');
      } finally {
        setLoading(false);
      }
    },
    [refresh]
  );

  return { documents, loading, error, upload, remove, refresh };
}
