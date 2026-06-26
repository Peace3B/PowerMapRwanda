import { Outlet, Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { usePushNotifications } from '../hooks/usePushNotifications';

export default function Layout() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const role = localStorage.getItem('role');
  const displayName = localStorage.getItem('displayName');
  usePushNotifications();

  const toggleLang = async () => {
    const next = i18n.language === 'en' ? 'rw' : 'en';
    i18n.changeLanguage(next);
    localStorage.setItem('lang', next);
    try {
      const { engagement } = await import('../services/api');
      await engagement.setLanguage(next);
    } catch { /* not logged in yet */ }
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('role');
    localStorage.removeItem('userId');
    localStorage.removeItem('displayName');
    localStorage.removeItem('homeLat');
    localStorage.removeItem('homeLon');
    navigate('/welcome');
  };

  return (
    <>
      <nav className="nav">
        <div className="nav-left">
          <strong>{t('app_name')}</strong>
          {displayName && <span className="nav-user">{displayName}</span>}
          {role && <span className={`nav-role nav-role-${role}`}>{t(role)}</span>}
        </div>
        <div className="nav-right">
          <Link to="/">{t('map')}</Link>
          {role === 'citizen' && <Link to="/report">{t('report_outage')}</Link>}
          <Link to="/schedules">{t('reg_schedules')}</Link>
          {role === 'admin' && <Link to="/leaderboard">{t('leaderboard')}</Link>}
          <Link to="/profile">{t('profile')}</Link>
          {(role === 'technician' || role === 'admin') && (
            <Link to="/technician">{t('technician_dashboard')}</Link>
          )}
          <button type="button" className="nav-btn" onClick={toggleLang}>
            {i18n.language === 'en' ? 'RW' : 'EN'}
          </button>
          <button type="button" className="nav-btn nav-logout" onClick={handleLogout}>
            {t('logout')}
          </button>
        </div>
      </nav>
      <Outlet />
    </>
  );
}
