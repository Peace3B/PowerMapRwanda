import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { schedules as schedulesApi } from '../services/api';

function fmt(dt) {
  try {
    return new Date(dt).toLocaleString();
  } catch {
    return dt;
  }
}

function ScheduleCard({ s }) {
  const { t } = useTranslation();
  return (
    <div className="list-card" style={{ fontSize: 14, opacity: s.is_stale ? 0.6 : 1 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, alignItems: 'center' }}>
        <strong>{s.title}</strong>
        <span className={`pill pill-${s.timeframe}`}>{s.reason_category}</span>
      </div>
      {s.description && <p style={{ margin: '6px 0', fontSize: 13 }}>{s.description}</p>}
      <p style={{ margin: '4px 0', fontSize: 13 }}>
        <strong>{t('start')}:</strong> {fmt(s.scheduled_start)}<br />
        <strong>{t('end')}:</strong> {fmt(s.scheduled_end)}
      </p>
      {s.affected_districts?.length > 0 && (
        <p style={{ margin: '4px 0', fontSize: 13 }}>
          <strong>{t('affected_areas')}:</strong> {s.affected_districts.join(', ')}
          {s.affected_sectors?.length > 0 && ` (${s.affected_sectors.join(', ')})`}
        </p>
      )}
    </div>
  );
}

export default function SchedulesPage() {
  const { t } = useTranslation();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    schedulesApi.list()
      .then((r) => setItems(r.data))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p style={{ padding: 20 }}>{t('loading')}</p>;

  const present = items.filter((s) => s.timeframe === 'present');
  const future = items.filter((s) => s.timeframe === 'future');
  const past = items.filter((s) => s.timeframe === 'past');

  const Section = ({ icon, title, list, empty }) => (
    <>
      <div className="section-title">{icon} {title}</div>
      {list.length === 0 ? <p className="empty">{empty}</p> : list.map((s) => <ScheduleCard key={s.id} s={s} />)}
    </>
  );

  return (
    <div className="page">
      <h2>{t('reg_schedules')}</h2>
      <p className="muted" style={{ fontSize: 13, marginTop: 4 }}>{t('schedules_intro')}</p>
      <Section icon="🟢" title={t('ongoing')} list={present} empty={t('no_ongoing')} />
      <Section icon="🔵" title={t('upcoming')} list={future} empty={t('no_upcoming')} />
      <Section icon="⚪" title={t('past')} list={past} empty={t('no_past')} />
    </div>
  );
}
