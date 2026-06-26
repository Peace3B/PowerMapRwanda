import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { engagement } from '../services/api';

export default function ProfilePage() {
  const { t } = useTranslation();
  const [profile, setProfile] = useState(null);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ display_name: '', national_id: '', profile_picture: '' });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    engagement.profile().then((r) => {
      setProfile(r.data);
      setForm({
        display_name: r.data.display_name || '',
        national_id: r.data.national_id || '',
        profile_picture: r.data.profile_picture || '',
      });
      if (r.data.display_name) localStorage.setItem('displayName', r.data.display_name);
    }).catch(console.error);
  }, []);

  const handlePicture = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setForm((f) => ({ ...f, profile_picture: reader.result }));
    reader.readAsDataURL(file);
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const { data } = await engagement.updateProfile(form);
      setProfile((p) => ({ ...p, ...data }));
      if (data.display_name) localStorage.setItem('displayName', data.display_name);
      setEditing(false);
    } catch (e) {
      console.error(e);
    }
    setSaving(false);
  };

  if (!profile) return <p style={{ padding: 20 }}>{t('loading')}</p>;

  return (
    <div className="page-narrow">
      <div className="card">
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          {profile.profile_picture ? (
            <img src={profile.profile_picture} alt={profile.display_name} className="avatar" />
          ) : (
            <div className="avatar-fallback">{(profile.display_name || '?').charAt(0).toUpperCase()}</div>
          )}
          <div>
            <h2 style={{ margin: 0 }}>{profile.display_name}</h2>
            <p style={{ margin: '4px 0 0' }}><strong>{t('account_type')}:</strong> {t(profile.role)}</p>
          </div>
        </div>

        {profile.national_id && (
          <p style={{ marginTop: 12 }}><strong>{t('national_id')}:</strong> {profile.national_id}</p>
        )}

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

        {!editing ? (
          <button className="btn-secondary auth-full-btn" style={{ marginTop: 16 }} onClick={() => setEditing(true)}>
            {t('edit_profile')}
          </button>
        ) : (
          <div style={{ marginTop: 16 }}>
            <label>{t('your_name')}</label>
            <input
              value={form.display_name}
              onChange={(e) => setForm((f) => ({ ...f, display_name: e.target.value }))}
            />
            <label>{t('national_id')}</label>
            <input
              value={form.national_id}
              onChange={(e) => setForm((f) => ({ ...f, national_id: e.target.value }))}
            />
            <label>{t('profile_picture')}</label>
            <input type="file" accept="image/*" onChange={handlePicture} />
            {form.profile_picture && (
              <img
                src={form.profile_picture}
                alt="preview"
                style={{ width: 72, height: 72, borderRadius: '50%', objectFit: 'cover', marginTop: 8, display: 'block' }}
              />
            )}
            <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
              <button className="btn-primary" onClick={handleSave} disabled={saving}>{t('save')}</button>
              <button className="btn-secondary" onClick={() => setEditing(false)}>{t('cancel')}</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
