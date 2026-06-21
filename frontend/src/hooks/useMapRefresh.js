import { useEffect } from 'react';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export function useMapRefresh(onRefresh) {
  useEffect(() => {
    const source = new EventSource(`${API_URL}/api/v1/events/map`);
    source.onmessage = () => onRefresh();
    return () => source.close();
  }, [onRefresh]);
}
