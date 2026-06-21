import { useEffect } from 'react';
import { engagement } from '../services/api';

export function usePushNotifications() {
  useEffect(() => {
    const token = localStorage.getItem('token');
    if (!token || !('serviceWorker' in navigator)) return;

    const register = async () => {
      try {
        const permission = await Notification.requestPermission();
        if (permission !== 'granted') return;
        const reg = await navigator.serviceWorker.ready;
        const pushToken = `webpush:${reg.scope}:${Date.now()}`;
        await engagement.registerPush(pushToken);
      } catch {
        // Push unavailable — SMS fallback used server-side (FR-11)
      }
    };

    register();
  }, []);
}
