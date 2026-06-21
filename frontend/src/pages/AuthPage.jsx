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
  const isSignup = mode === 'signup';

  const [phone, setPhone] = useState('+250');
  const [otp, setOtp] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [registrationCode, setRegistrationCode] = useState('');
  const [resolvedLocation, setResolvedLocation] = useState(null);
  const [step, setStep] = useState('phone');
  const [mockOtp, setMockOtp] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const { location, error: geoError, loading: geoLoading, getLocation } = useGeolocation();

  const roleLabel = isCitizen ? t('citizen') : t('technician');
  const modeLabel = isSignup ? t('create_account') : t('sign_in');

  const handleRequestOtp = async () => {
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

      const { data } = await auth.requestOtp(normalized);
      if (data.mock_otp) setMockOtp(data.mock_otp);
      setStep('otp');
    } catch (e) {
      let msg = e.response?.data?.detail || e.message || t('otp_failed');
      if (e.message === 'Network Error') msg = t('network_error');
      setError(typeof msg === 'string' ? msg : t('otp_failed'));
    }
    setLoading(false);
  };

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

  const handleGetLocation = async () => {
    getLocation();
  };

  const handleVerify = async () => {
    setLoading(true);
    setError('');

    if (isSignup && isCitizen && !location) {
      setError(t('location_required'));
      setLoading(false);
      return;
    }
    if (isSignup && !displayName.trim()) {
      setError(t('name_required'));
      setLoading(false);
      return;
    }

    try {
      const payload = {
        phone: phone.trim(),
        otp: otp.trim(),
      };
      if (isSignup) {
        payload.display_name = displayName.trim();
        payload.role = role;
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
      navigate(data.role === 'technician' ? '/technician' : '/');
    } catch (e) {
      const msg = e.response?.data?.detail || t('invalid_otp');
      setError(typeof msg === 'string' ? msg : t('invalid_otp'));
    }
    setLoading(false);
  };

  return (
    <div className="auth-page">
      <div className="card auth-form-card">
        <Link to="/welcome" className="auth-back">{t('back')}</Link>
        <h1>{modeLabel}</h1>
        <p className="auth-subtitle">
          {isCitizen ? t('citizen_auth_hint') : t('technician_auth_hint')}
          {' — '}
          <strong>{roleLabel}</strong>
        </p>

        {step === 'phone' ? (
          <>
            <label>{t('phone')}</label>
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+250788123456"
            />
            <button className="btn-primary auth-full-btn" onClick={handleRequestOtp} disabled={loading}>
              {t('send_otp')}
            </button>
          </>
        ) : (
          <>
            <label>OTP</label>
            <input
              value={otp}
              onChange={(e) => setOtp(e.target.value)}
              placeholder="6-digit code"
              maxLength={6}
            />
            {mockOtp && (
              <div className="otp-box">
                <p>{t('dev_otp_note')}</p>
                <p className="otp-code">{mockOtp}</p>
              </div>
            )}

            {isSignup && (
              <>
                <label>{t('your_name')}</label>
                <input
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder={isCitizen ? 'Jean Mukamana' : 'REG Technician'}
                />

                {isCitizen && (
                  <div className="location-box">
                    <label>{t('your_location')}</label>
                    <button
                      type="button"
                      className="btn-secondary auth-full-btn"
                      onClick={handleGetLocation}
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
                    <label>{t('reg_code_optional')}</label>
                    <input
                      value={registrationCode}
                      onChange={(e) => setRegistrationCode(e.target.value)}
                      placeholder={t('reg_code_placeholder')}
                    />
                  </>
                )}
              </>
            )}

            <button className="btn-primary auth-full-btn" onClick={handleVerify} disabled={loading}>
              {isSignup ? t('create_account') : t('sign_in')}
            </button>
            <button
              type="button"
              className="btn-secondary auth-full-btn"
              style={{ marginTop: 8 }}
              onClick={() => { setStep('phone'); setOtp(''); setError(''); }}
            >
              {t('change_phone')}
            </button>
          </>
        )}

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
