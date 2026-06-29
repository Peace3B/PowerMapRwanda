import { Routes, Route, Navigate } from 'react-router-dom';
import LoginPage from './pages/LoginPage';
import WelcomePage from './pages/WelcomePage';
import AuthPage from './pages/AuthPage';
import MapPage from './pages/MapPage';
import ReportPage from './pages/ReportPage';
import ProfilePage from './pages/ProfilePage';
import LeaderboardPage from './pages/LeaderboardPage';
import SchedulesPage from './pages/SchedulesPage';
import TechnicianPage from './pages/TechnicianPage';
import Layout from './components/Layout';

function PrivateRoute({ children }) {
  const token = localStorage.getItem('token');
  return token ? children : <Navigate to="/welcome" />;
}

function TechnicianRoute({ children }) {
  const token = localStorage.getItem('token');
  const role = localStorage.getItem('role');
  if (!token) return <Navigate to="/welcome" />;
  if (role !== 'technician') return <Navigate to="/" />;
  return children;
}

// The map is a technician tool. Citizens land on the report page instead.
function HomeRoute() {
  const role = localStorage.getItem('role');
  if (role === 'citizen') return <Navigate to="/report" replace />;
  return <MapPage />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/welcome" element={<WelcomePage />} />
      <Route path="/auth/:role/:mode" element={<AuthPage />} />
      <Route path="/" element={<PrivateRoute><Layout /></PrivateRoute>}>
        <Route index element={<HomeRoute />} />
        <Route path="report" element={<ReportPage />} />
        <Route path="profile" element={<ProfilePage />} />
        <Route path="schedules" element={<SchedulesPage />} />
        <Route path="leaderboard" element={<TechnicianRoute><LeaderboardPage /></TechnicianRoute>} />
        <Route path="technician" element={<TechnicianRoute><TechnicianPage /></TechnicianRoute>} />
      </Route>
    </Routes>
  );
}
