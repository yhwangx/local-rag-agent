import { useState, useCallback, useEffect } from 'react';
import type { DocumentInfo } from '../types';
import { listDocuments, deleteDocument as apiDelete, uploadDocument } from '../api/client';

export function useDocuments() {
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listDocuments();
      setDocuments(data.documents);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载文档失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const upload = useCallback(
    async (file: File) => {
      setLoading(true);
      setError(null);
      try {
        const result = await uploadDocument(file);
        if (result.success) {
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
