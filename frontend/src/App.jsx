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
  if (role !== 'technician' && role !== 'admin') return <Navigate to="/" />;
  return children;
}

function AdminRoute({ children }) {
  const token = localStorage.getItem('token');
  const role = localStorage.getItem('role');
  if (!token) return <Navigate to="/welcome" />;
  if (role !== 'admin') return <Navigate to="/" />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/welcome" element={<WelcomePage />} />
      <Route path="/auth/:role/:mode" element={<AuthPage />} />
      <Route path="/" element={<PrivateRoute><Layout /></PrivateRoute>}>
        <Route index element={<MapPage />} />
        <Route path="report" element={<ReportPage />} />
        <Route path="profile" element={<ProfilePage />} />
        <Route path="schedules" element={<SchedulesPage />} />
        <Route path="leaderboard" element={<AdminRoute><LeaderboardPage /></AdminRoute>} />
        <Route path="technician" element={<TechnicianRoute><TechnicianPage /></TechnicianRoute>} />
      </Route>
    </Routes>
  );
}
