import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { engagement } from '../services/api';

export default function LeaderboardPage() {
  const { t } = useTranslation();
  const [entries, setEntries] = useState([]);
  const [districtEntries, setDistrictEntries] = useState([]);
  const [district, setDistrict] = useState('');
  const [tab, setTab] = useState('citizens');

  useEffect(() => {
    engagement.leaderboard(district || undefined).then((r) => setEntries(r.data)).catch(console.error);
    engagement.districtLeaderboard().then((r) => setDistrictEntries(r.data)).catch(console.error);
  }, [district]);

  return (
    <div style={{ maxWidth: 600, margin: '20px auto', padding: 16 }}>
      <div className="card">
        <h2>{t('leaderboard')}</h2>
        <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
          <button className={tab === 'citizens' ? 'btn-primary' : 'btn-secondary'} onClick={() => setTab('citizens')}>
            {t('citizens')}
          </button>
          <button className={tab === 'districts' ? 'btn-primary' : 'btn-secondary'} onClick={() => setTab('districts')}>
            {t('districts')}
          </button>
        </div>

        {tab === 'citizens' ? (
          <>
            <input
              placeholder={`${t('district')}...`}
              value={district}
              onChange={(e) => setDistrict(e.target.value)}
              style={{ marginTop: 12 }}
            />
            <table style={{ width: '100%', marginTop: 16, borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ borderBottom: '2px solid #e0e0e0' }}>
                  <th style={{ textAlign: 'left', padding: 8 }}>#</th>
                  <th style={{ textAlign: 'left', padding: 8 }}>{t('name')}</th>
                  <th style={{ textAlign: 'left', padding: 8 }}>{t('district')}</th>
                  <th style={{ textAlign: 'right', padding: 8 }}>{t('points')}</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((e) => (
                  <tr key={e.rank} style={{ borderBottom: '1px solid #eee' }}>
                    <td style={{ padding: 8 }}>{e.rank}</td>
                    <td style={{ padding: 8 }}>{e.display_name || 'Anonymous'}</td>
                    <td style={{ padding: 8 }}>{e.district}</td>
                    <td style={{ padding: 8, textAlign: 'right' }}>{e.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        ) : (
          <table style={{ width: '100%', marginTop: 16, borderCollapse: 'collapse' }}>
            <thead>
              <tr style={{ borderBottom: '2px solid #e0e0e0' }}>
                <th style={{ textAlign: 'left', padding: 8 }}>{t('district')}</th>
                <th style={{ textAlign: 'right', padding: 8 }}>{t('points')}</th>
                <th style={{ textAlign: 'right', padding: 8 }}>{t('reports')}</th>
              </tr>
            </thead>
            <tbody>
              {districtEntries.map((e) => (
                <tr key={e.district} style={{ borderBottom: '1px solid #eee' }}>
                  <td style={{ padding: 8 }}>{e.district}</td>
                  <td style={{ padding: 8, textAlign: 'right' }}>{e.total_points}</td>
                  <td style={{ padding: 8, textAlign: 'right' }}>{e.report_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
