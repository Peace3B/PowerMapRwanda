import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { auth } from '../services/api';
import { useGeolocation } from '../hooks/useGeolocation';

export default function AuthPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { role, mode } = useParams();
  const isCitizen = role === 'citizen';
  const isAdmin = role === 'admin';
  const isSignup = mode === 'signup';

  const [phone, setPhone] = useState('+250');
  const [displayName, setDisplayName] = useState('');
  const [nationalId, setNationalId] = useState('');
  const [profilePicture, setProfilePicture] = useState('');
  const [registrationCode, setRegistrationCode] = useState('');
  const [resolvedLocation, setResolvedLocation] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const { location, error: geoError, loading: geoLoading, getLocation } = useGeolocation();

  const roleLabel = t(role);
  const authHint = isCitizen ? t('citizen_auth_hint') : isAdmin ? t('admin_auth_hint') : t('technician_auth_hint');
  const modeLabel = isSignup ? t('create_account') : t('sign_in');

  const resolveLocation = async () => {
    if (!location) return;
    try {
      const { data } = await auth.resolveLocation(location.latitude, location.longitude);
      setResolvedLocation(data);
    } catch {
      setResolvedLocation({
        latitude: location.latitude,
        longitude: location.longitude,
        district: null,
        sector_name: null,
      });
    }
  };

  const handlePicture = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setProfilePicture(reader.result);
    reader.readAsDataURL(file);
  };

  const handleSubmit = async () => {
    setLoading(true);
    setError('');

    try {
      const normalized = phone.trim();
      const { data: check } = await auth.checkPhone(normalized);
      if (isSignup && check.exists) {
        setError(t('account_exists'));
        setLoading(false);
        return;
      }
      if (!isSignup && !check.exists) {
        setError(t('account_not_found'));
        setLoading(false);
        return;
      }
      if (!isSignup && check.exists && check.role !== role) {
        setError(t('wrong_account_type', { role: check.role }));
        setLoading(false);
        return;
      }

      if (isSignup && !displayName.trim()) {
        setError(t('name_required'));
        setLoading(false);
        return;
      }
      if (isSignup && isCitizen && !location) {
        setError(t('location_required'));
        setLoading(false);
        return;
      }

      const payload = { phone: normalized };
      if (isSignup) {
        payload.display_name = displayName.trim();
        payload.role = role;
        if (nationalId.trim()) payload.national_id = nationalId.trim();
        if (profilePicture) payload.profile_picture = profilePicture;
        if (isCitizen && location) {
          let loc = resolvedLocation;
          if (!loc) {
            const { data } = await auth.resolveLocation(location.latitude, location.longitude);
            loc = data;
            setResolvedLocation(data);
          }
          payload.latitude = location.latitude;
          payload.longitude = location.longitude;
          if (loc?.district) payload.district = loc.district;
        }
        if (!isCitizen && registrationCode) {
          payload.registration_code = registrationCode;
        }
      }

      const { data } = await auth.verifyOtp(payload);
      localStorage.setItem('token', data.access_token);
      localStorage.setItem('role', data.role);
      localStorage.setItem('userId', data.user_id);
      if (data.display_name) localStorage.setItem('displayName', data.display_name);
      if (isCitizen && location) {
        localStorage.setItem('homeLat', String(location.latitude));
        localStorage.setItem('homeLon', String(location.longitude));
      }
      navigate((data.role === 'technician' || data.role === 'admin') ? '/technician' : '/');
    } catch (e) {
      let msg = e.response?.data?.detail || e.message || t('login_failed');
      if (e.message === 'Network Error') msg = t('network_error');
      setError(typeof msg === 'string' ? msg : t('login_failed'));
    }
    setLoading(false);
  };

  return (
    <div className="auth-page">
      <div className="card auth-form-card">
        <Link to="/welcome" className="auth-back">{t('back')}</Link>
        <h1>{modeLabel}</h1>
        <p className="auth-subtitle">
          {authHint}
          {' — '}
          <strong>{roleLabel}</strong>
        </p>

        <label>{t('phone')}</label>
        <input
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          placeholder="+250788123456"
        />

        {isSignup && (
          <>
            <label>{t('your_name')}</label>
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder={isCitizen ? 'Jean Mukamana' : 'REG Technician'}
            />

            <label>{t('national_id')}</label>
            <input
              value={nationalId}
              onChange={(e) => setNationalId(e.target.value)}
              placeholder="1 1990 8 0123456 0 12"
            />

            <label>{t('profile_picture')}</label>
            <input type="file" accept="image/*" onChange={handlePicture} />
            {profilePicture && (
              <img
                src={profilePicture}
                alt="preview"
                style={{ width: 72, height: 72, borderRadius: '50%', objectFit: 'cover', marginTop: 8 }}
              />
            )}

            {isCitizen && (
              <div className="location-box">
                <label>{t('your_location')}</label>
                <button
                  type="button"
                  className="btn-secondary auth-full-btn"
                  onClick={getLocation}
                  disabled={geoLoading}
                >
                  {geoLoading ? t('getting_location') : `📍 ${t('get_gps')}`}
                </button>
                {geoError && <p className="auth-error">{geoError}</p>}
                {location && (
                  <div className="location-details">
                    <p>
                      <strong>{t('coordinates')}:</strong>{' '}
                      {location.latitude.toFixed(5)}, {location.longitude.toFixed(5)}
                    </p>
                    <button
                      type="button"
                      className="btn-secondary"
                      style={{ width: '100%', marginTop: 8 }}
                      onClick={resolveLocation}
                    >
                      {t('detect_area')}
                    </button>
                    {resolvedLocation && (
                      <p style={{ marginTop: 8 }}>
                        {resolvedLocation.district && (
                          <><strong>{t('district')}:</strong> {resolvedLocation.district}<br /></>
                        )}
                        {resolvedLocation.sector_name && (
                          <><strong>{t('sector')}:</strong> {resolvedLocation.sector_name}</>
                        )}
                        {!resolvedLocation.district && !resolvedLocation.sector_name && (
                          <span>{t('location_outside_rwanda')}</span>
                        )}
                      </p>
                    )}
                  </div>
                )}
              </div>
            )}

            {!isCitizen && (
              <>
                <label>{isAdmin ? t('admin_code_required') : t('reg_code_optional')}</label>
                <input
                  value={registrationCode}
                  onChange={(e) => setRegistrationCode(e.target.value)}
                  placeholder={isAdmin ? t('admin_code_placeholder') : t('reg_code_placeholder')}
                />
              </>
            )}
          </>
        )}

        <button className="btn-primary auth-full-btn" onClick={handleSubmit} disabled={loading}>
          {isSignup ? t('create_account') : t('sign_in')}
        </button>

        {error && <p className="auth-error">{error}</p>}

        <p className="auth-switch">
          {isSignup ? (
            <>
              {t('already_have_account')}{' '}
              <Link to={`/auth/${role}/login`}>{t('sign_in')}</Link>
            </>
          ) : (
            <>
              {t('no_account_yet')}{' '}
              <Link to={`/auth/${role}/signup`}>{t('create_account')}</Link>
            </>
          )}
        </p>
      </div>
    </div>
  );
}
