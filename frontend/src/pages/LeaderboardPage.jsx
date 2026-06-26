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

  const medal = (rank) => (rank === 1 ? '🥇' : rank === 2 ? '🥈' : rank === 3 ? '🥉' : rank);

  return (
    <div className="page">
      <div className="card">
        <h2>🏆 {t('leaderboard')}</h2>
        <div className="tabs">
          <button className={`tab ${tab === 'citizens' ? 'active' : ''}`} onClick={() => setTab('citizens')}>{t('citizens')}</button>
          <button className={`tab ${tab === 'districts' ? 'active' : ''}`} onClick={() => setTab('districts')}>{t('districts')}</button>
        </div>

        {tab === 'citizens' ? (
          <>
            <input placeholder={`${t('district')}...`} value={district} onChange={(e) => setDistrict(e.target.value)} />
            <table className="data-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>{t('name')}</th>
                  <th>{t('district')}</th>
                  <th style={{ textAlign: 'right' }}>{t('points')}</th>
                </tr>
              </thead>
              <tbody>
                {entries.length === 0 && <tr><td colSpan={4} className="empty">{t('no_data')}</td></tr>}
                {entries.map((e) => (
                  <tr key={e.rank}>
                    <td className="rank-medal">{medal(e.rank)}</td>
                    <td>{e.display_name || 'Anonymous'}</td>
                    <td>{e.district}</td>
                    <td style={{ textAlign: 'right', fontWeight: 700 }}>{e.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>{t('district')}</th>
                <th style={{ textAlign: 'right' }}>{t('points')}</th>
                <th style={{ textAlign: 'right' }}>{t('reports')}</th>
              </tr>
            </thead>
            <tbody>
              {districtEntries.length === 0 && <tr><td colSpan={3} className="empty">{t('no_data')}</td></tr>}
              {districtEntries.map((e) => (
                <tr key={e.district}>
                  <td>{e.district}</td>
                  <td style={{ textAlign: 'right', fontWeight: 700 }}>{e.total_points}</td>
                  <td style={{ textAlign: 'right' }}>{e.report_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
