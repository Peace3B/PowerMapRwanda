import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';

function RoleCard({ role, title, description, icon, loginTo, signupTo }) {
  const { t } = useTranslation();
  return (
    <div className="card auth-role-card">
      <div className="auth-role-icon">{icon}</div>
      <h2>{title}</h2>
      <p>{description}</p>
      <div className="auth-role-actions">
        <Link to={loginTo} className="btn-primary auth-btn">{t('sign_in')}</Link>
        <Link to={signupTo} className="btn-secondary auth-btn">{t('create_account')}</Link>
      </div>
    </div>
  );
}

export default function WelcomePage() {
  const { t } = useTranslation();

  return (
    <div className="auth-page">
      <div className="auth-header">
        <span className="brand-badge">⚡ {t('app_name')}</span>
        <p>{t('welcome_subtitle')}</p>
      </div>

      <div className="auth-role-grid">
        <RoleCard
          role="citizen"
          title={t('citizen')}
          description={t('citizen_desc')}
          icon="🏠"
          loginTo="/auth/citizen/login"
          signupTo="/auth/citizen/signup"
        />
        <RoleCard
          role="technician"
          title={t('technician')}
          description={t('technician_desc')}
          icon="🔧"
          loginTo="/auth/technician/login"
          signupTo="/auth/technician/signup"
        />
      </div>

      <p className="auth-switch" style={{ marginTop: 24 }}>
        <Link to="/auth/admin/login">🛡️ {t('admin_access')}</Link>
      </p>
    </div>
  );
}
