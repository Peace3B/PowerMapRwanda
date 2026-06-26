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
  const [myReports, setMyReports] = useState([]);

  const loadReports = async () => {
    try {
      const { data } = await reports.list();
      setMyReports(data);
    } catch {
      /* not critical */
    }
  };

  useEffect(() => {
    getLocation();
    loadReports();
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
        loadReports();
      }
    } catch {
      enqueue(payload);
      setStatus(t('report_queued'));
    }
    setLoading(false);
  };

  return (
    <div className="page-narrow">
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

      <div className="card" style={{ marginTop: 16 }}>
        <h3>{t('my_reports')}</h3>
        {myReports.length === 0 ? (
          <p style={{ color: '#888', fontSize: 13 }}>{t('no_reports_yet')}</p>
        ) : (
          myReports.map((r) => (
            <div key={r.id} style={{ borderTop: '1px solid #eee', padding: '8px 0', fontSize: 13 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                <span>{new Date(r.reported_at).toLocaleString()}</span>
                <span className={`status-badge status-${r.status}`}>{t(`status_${r.status}`)}</span>
              </div>
              {r.description && <div style={{ color: '#555', marginTop: 4 }}>{r.description}</div>}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
