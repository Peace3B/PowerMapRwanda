import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { reports } from '../services/api';
import { useOfflineQueue } from '../hooks/useOfflineQueue';
import { useGeolocation } from '../hooks/useGeolocation';

export default function ReportPage() {
  const { t } = useTranslation();
  const { isOnline, queueSize, enqueue } = useOfflineQueue();
  const { location, error: geoError, loading: geoLoading, getLocation } = useGeolocation();
  const [description, setDescription] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    getLocation();
  }, []);

  const handleSubmit = async () => {
    if (!location) { setStatus(t('location_required')); return; }
    setLoading(true);
    const payload = {
      ...location,
      description: description.trim() || null,
      reported_at: new Date().toISOString(),
    };

    try {
      if (!isOnline) {
        enqueue(payload);
        setStatus(t('report_queued'));
      } else {
        const { data } = await reports.submit(payload);
        setStatus(t('report_success', { points: data.points_earned || 10 }));
        if (data.badges_awarded?.length) {
          setStatus((s) => `${s} — Badge: ${data.badges_awarded.join(', ')}`);
        }
        window.dispatchEvent(new CustomEvent('powermap:map-refresh'));
        setDescription('');
      }
    } catch {
      enqueue(payload);
      setStatus(t('report_queued'));
    }
    setLoading(false);
  };

  return (
    <div style={{ maxWidth: 480, margin: '20px auto', padding: 16 }}>
      {!isOnline && <div className="offline-banner">{t('offline_mode')} ({queueSize})</div>}
      <div className="card">
        <h2>{t('report_outage')}</h2>

        <button className="btn-secondary" style={{ width: '100%', marginBottom: 16 }} onClick={getLocation} disabled={geoLoading}>
          {geoLoading ? t('getting_location') : `📍 ${t('get_gps')}`}
        </button>
        {geoError && <p className="auth-error">{geoError}</p>}
        {location && (
          <p style={{ fontSize: 13, marginBottom: 12 }}>
            {location.latitude.toFixed(5)}, {location.longitude.toFixed(5)}
          </p>
        )}

        <label>{t('description')}</label>
        <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} placeholder={t('description_hint')} />

        <button className="btn-primary" style={{ width: '100%' }} onClick={handleSubmit} disabled={loading || !location}>
          {t('submit')}
        </button>
        {status && <p style={{ marginTop: 12, color: '#1a5f2a' }}>{status}</p>}
      </div>
    </div>
  );
}
