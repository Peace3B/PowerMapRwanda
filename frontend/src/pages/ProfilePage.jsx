import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { engagement } from '../services/api';

export default function ProfilePage() {
  const { t } = useTranslation();
  const [profile, setProfile] = useState(null);

  useEffect(() => {
    engagement.profile().then((r) => {
      setProfile(r.data);
      if (r.data.display_name) localStorage.setItem('displayName', r.data.display_name);
    }).catch(console.error);
  }, []);

  if (!profile) return <p style={{ padding: 20 }}>{t('loading')}</p>;

  return (
    <div style={{ maxWidth: 480, margin: '20px auto', padding: 16 }}>
      <div className="card">
        <h2>{t('profile')}</h2>
        <p style={{ marginTop: 12 }}><strong>{profile.display_name}</strong></p>
        <p><strong>{t('account_type')}:</strong> {t(profile.role)}</p>

        {profile.role === 'citizen' && (
          <div className="profile-location" style={{ marginTop: 16, padding: 12, background: '#f0f7f2', borderRadius: 8 }}>
            <h3 style={{ marginBottom: 8 }}>{t('your_location')}</h3>
            {profile.district && <p><strong>{t('district')}:</strong> {profile.district}</p>}
            {profile.sector_name && <p><strong>{t('sector')}:</strong> {profile.sector_name}</p>}
            {profile.home_latitude != null && profile.home_longitude != null ? (
              <p style={{ fontSize: 13, color: '#555' }}>
                {profile.home_latitude.toFixed(5)}, {profile.home_longitude.toFixed(5)}
              </p>
            ) : (
              <p style={{ color: '#888' }}>{t('location_not_set')}</p>
            )}
          </div>
        )}

        {profile.role === 'citizen' && (
          <>
            <p style={{ marginTop: 16 }}>{t('points')}: <strong>{profile.points}</strong></p>
            <p>{t('streak')}: <strong>{profile.streak_days}</strong></p>
            {profile.badges.length > 0 && (
              <>
                <h3 style={{ marginTop: 16 }}>{t('badges')}</h3>
                <ul>{profile.badges.map((b) => <li key={b}>{b}</li>)}</ul>
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
