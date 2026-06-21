import { useCallback, useEffect, useState } from 'react';
import { reports } from '../services/api';

const QUEUE_KEY = 'powermap_offline_queue';

export function useOfflineQueue() {
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [queueSize, setQueueSize] = useState(0);

  const getQueue = () => JSON.parse(localStorage.getItem(QUEUE_KEY) || '[]');

  const syncQueue = useCallback(async () => {
    const queue = getQueue();
    if (!queue.length || !navigator.onLine) return;
    try {
      await reports.submitBatch(queue.map((r) => ({ ...r, offline_queued: true })));
      localStorage.removeItem(QUEUE_KEY);
      setQueueSize(0);
    } catch (e) {
      console.error('Sync failed', e);
    }
  }, []);

  const enqueue = useCallback((report) => {
    const queue = getQueue();
    queue.push({ ...report, reported_at: new Date().toISOString(), offline_queued: true });
    localStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
    setQueueSize(queue.length);
  }, []);

  useEffect(() => {
    const onOnline = () => { setIsOnline(true); syncQueue(); };
    const onOffline = () => setIsOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    setQueueSize(getQueue().length);
    if (navigator.onLine) syncQueue();
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, [syncQueue]);

  return { isOnline, queueSize, enqueue, syncQueue };
}
