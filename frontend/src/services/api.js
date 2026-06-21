import axios from 'axios';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const api = axios.create({ baseURL: `${API_URL}/api/v1` });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export const auth = {
  requestOtp: (phone) => api.post('/auth/request-otp', { phone }),
  checkPhone: (phone) => api.get('/auth/check-phone', { params: { phone } }),
  resolveLocation: (latitude, longitude) => api.get('/auth/resolve-location', { params: { latitude, longitude } }),
  verifyOtp: (payload) => api.post('/auth/verify-otp', payload),
};

export const reports = {
  submit: (data) => api.post('/reports', data),
  submitBatch: (items) => api.post('/reports/batch', items),
  list: () => api.get('/reports'),
};

export const mapApi = {
  stations: () => api.get('/map/stations'),
  heatmap: () => api.get('/map/heatmap'),
  riskZones: () => api.get('/map/risk-zones'),
  clusters: () => api.get('/map/clusters'),
  weather: () => api.get('/map/weather-overlay'),
};

export const technician = {
  tickets: () => api.get('/technician/tickets'),
  clusters: () => api.get('/technician/clusters'),
  schedules: () => api.get('/technician/schedules'),
  acknowledge: (id, notes) => api.post(`/technician/tickets/${id}/acknowledge`, { notes }),
  close: (id, data) => api.post(`/technician/tickets/${id}/close`, data),
  predictEta: (clusterId) => api.post(`/technician/clusters/${clusterId}/predict-eta`),
  analytics: () => api.get('/technician/analytics'),
};

export const engagement = {
  profile: () => api.get('/engagement/profile'),
  leaderboard: (district) => api.get('/engagement/leaderboard', { params: { district } }),
  districtLeaderboard: () => api.get('/engagement/district-leaderboard'),
  registerPush: (token) => api.post('/engagement/push-token', { token }),
  setLanguage: (lang) => api.post('/engagement/language', { language: lang }),
};

export default api;
