import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import RwandaMap from '../components/RwandaMap';
import { engagement, mapApi, technician } from '../services/api';
import { useMapRefresh } from '../hooks/useMapRefresh';

function StatCard({ value, label, icon, variant }) {
  return (
    <div className={`stat-card ${variant || ''}`}>
      {icon && <span className="stat-icon">{icon}</span>}
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

function BarList({ items }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <div>
      {items.map((i) => (
        <div className="bar-row" key={i.label}>
          <span className="bar-label" title={i.label}>{i.label}</span>
          <span className="bar-track"><span className="bar-fill" style={{ width: `${(i.value / max) * 100}%` }} /></span>
          <span className="bar-value">{i.value}</span>
        </div>
      ))}
    </div>
  );
}

const STATUS_OPTIONS = ['pending', 'verified', 'unverified', 'closed'];

export default function TechnicianPage() {
  const { t } = useTranslation();
  const [overview, setOverview] = useState(null);
  const [tickets, setTickets] = useState([]);
  const [clusters, setClusters] = useState([]);
  const [schedules, setSchedules] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [complaints, setComplaints] = useState([]);
  const [leaders, setLeaders] = useState([]);
  const [districtLeaders, setDistrictLeaders] = useState([]);
  const [mapData, setMapData] = useState({ stations: [], riskZones: [], clusters: [], weather: [] });
  const [layers, setLayers] = useState({ risk: true, stations: true, weather: true });
  const [etaResults, setEtaResults] = useState({});
  const [tab, setTab] = useState('complaints');
  const [form, setForm] = useState({
    title: '', description: '', reason_category: 'Maintenance',
    scheduled_start: '', scheduled_end: '', affected_districts: '', affected_sectors: '',
  });
  const [formMsg, setFormMsg] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    const [ov, tk, cl, sch, an, cp, lb, dlb, s, r, c, w] = await Promise.all([
      technician.overview(), technician.tickets(), technician.clusters(), technician.schedules(),
      technician.analytics(), technician.complaints(),
      engagement.leaderboard(), engagement.districtLeaderboard(),
      mapApi.stations(), mapApi.riskZones(), mapApi.clusters(), mapApi.weather(),
    ]);
    setOverview(ov.data);
    setTickets(tk.data);
    setClusters(cl.data);
    setSchedules(sch.data);
    setAnalytics(an.data);
    setComplaints(cp.data);
    setLeaders(lb.data);
    setDistrictLeaders(dlb.data);
    setMapData({ stations: s.data, riskZones: r.data, clusters: c.data, weather: w.data });
  }, []);

  useEffect(() => {
    load().catch(console.error);
    const interval = setInterval(load, 8000);
    return () => clearInterval(interval);
  }, [load]);

  useMapRefresh(load);

  const handleAck = async (id) => { await technician.acknowledge(id, 'Acknowledged by technician'); load(); };

  const handleClose = async (id, clusterId) => {
    const cluster = clusters.find((c) => c.id === clusterId);
    const hours = cluster?.predicted_restoration_hours || 3.2;
    await technician.close(id, { notes: 'Power restored', actual_restoration_hours: hours });
    load();
  };

  const handlePredict = async (clusterId) => {
    const { data } = await technician.predictEta(clusterId);
    setEtaResults((prev) => ({
      ...prev,
      [clusterId]: { eta: data.predicted_restoration_hours, cause: data.predicted_cause?.cause, confidence: data.predicted_cause?.confidence },
    }));
    load();
  };

  const handleComplaintStatus = async (id, status) => {
    try {
      await technician.updateComplaintStatus(id, status);
      setComplaints((prev) => prev.map((c) => (c.id === id ? { ...c, status } : c)));
      load();
    } catch (err) { console.error(err); }
  };

  const toggle = (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] }));

  const handleCreateSchedule = async (e) => {
    e.preventDefault();
    setFormMsg('');
    if (!form.title.trim() || !form.scheduled_start || !form.scheduled_end) {
      setFormMsg(t('schedule_missing_fields'));
      return;
    }
    setSubmitting(true);
    try {
      const payload = {
        title: form.title.trim(),
        description: form.description.trim() || null,
        reason_category: form.reason_category,
        scheduled_start: new Date(form.scheduled_start).toISOString(),
        scheduled_end: new Date(form.scheduled_end).toISOString(),
        affected_districts: form.affected_districts.split(',').map((d) => d.trim()).filter(Boolean),
        affected_sectors: form.affected_sectors.split(',').map((d) => d.trim()).filter(Boolean),
      };
      const { data } = await technician.createSchedule(payload);
      setFormMsg(t('schedule_created', { count: data.notified }));
      setForm({ title: '', description: '', reason_category: 'Maintenance', scheduled_start: '', scheduled_end: '', affected_districts: '', affected_sectors: '' });
      load();
    } catch (err) {
      setFormMsg(err.response?.data?.detail || t('schedule_failed'));
    }
    setSubmitting(false);
  };

  const reasonBars = (analytics?.reason_distribution || []).map((r) => ({ label: r.reason || 'Other', value: r.count }));
  const districtBars = (analytics?.top_districts || []).slice(0, 8).map((d) => ({ label: d.district, value: d.count }));

  return (
    <div className="dash">
      <div className="dash-map">
        <div className="map-control">
          <strong>{t('layers')}</strong>
          {['risk', 'stations', 'weather'].map((key) => (
            <label key={key}>
              <input type="checkbox" checked={layers[key]} onChange={() => toggle(key)} /> {t(key)}
            </label>
          ))}
        </div>
        <RwandaMap {...mapData} showRisk={layers.risk} showStations={layers.stations} showWeather={layers.weather} />
      </div>

      <div className="dash-side">
        <h2>{t('technician_dashboard')}</h2>
        <p className="muted" style={{ fontSize: 13, marginBottom: 14 }}>{t('dashboard_subtitle')}</p>

        {overview && (
          <div className="stat-grid">
            <StatCard value={overview.reports_today} label={t('reports_today')} icon="📨" />
            <StatCard value={overview.reports_pending} label={t('pending_review')} icon="⏳" variant="is-warn" />
            <StatCard value={overview.clusters_active} label={t('active_outages')} icon="⚡" variant="is-danger" />
            <StatCard value={overview.tickets_open} label={t('open_tickets')} icon="🎫" variant="is-info" />
            <StatCard value={overview.high_risk_sectors} label={t('high_risk_zones')} icon="🔴" variant="is-danger" />
            <StatCard value={`${overview.avg_restoration_h}h`} label={t('avg_restore')} icon="🛠️" />
          </div>
        )}

        <div className="card" style={{ marginTop: 16 }}>
          <div className="section-title" style={{ marginTop: 0 }}>📊 {t('what_happened')}</div>
          <p className="muted" style={{ fontSize: 12, marginBottom: 10 }}>{t('total_reports')}: <strong>{overview?.reports_total ?? '—'}</strong> · {t('last_24h')}: <strong>{overview?.reports_24h ?? '—'}</strong> · {t('resolved')}: <strong>{overview?.reports_resolved ?? '—'}</strong></p>
          {reasonBars.length > 0 ? (
            <>
              <div className="muted" style={{ fontSize: 12, fontWeight: 700, margin: '8px 0' }}>{t('reason_distribution')}</div>
              <BarList items={reasonBars} />
            </>
          ) : <p className="empty">{t('no_data')}</p>}
          {districtBars.length > 0 && (
            <>
              <div className="muted" style={{ fontSize: 12, fontWeight: 700, margin: '14px 0 8px' }}>{t('top_districts')}</div>
              <BarList items={districtBars} />
            </>
          )}
        </div>

        <div className="tabs">
          <button className={`tab ${tab === 'complaints' ? 'active' : ''}`} onClick={() => setTab('complaints')}>{t('citizen_complaints')}</button>
          <button className={`tab ${tab === 'tickets' ? 'active' : ''}`} onClick={() => setTab('tickets')}>{t('tickets')}</button>
          <button className={`tab ${tab === 'schedules' ? 'active' : ''}`} onClick={() => setTab('schedules')}>{t('reg_schedules')}</button>
          <button className={`tab ${tab === 'leaderboard' ? 'active' : ''}`} onClick={() => setTab('leaderboard')}>{t('leaderboard')}</button>
        </div>

        {tab === 'complaints' && (
          <div>
            {complaints.length === 0 && <p className="empty">{t('no_complaints')}</p>}
            {complaints.slice(0, 25).map((c) => (
              <div key={c.id} className="list-card">
                <div className="spread">
                  <strong>{c.district || 'Unknown'}{c.sector_name ? ` / ${c.sector_name}` : ''}</strong>
                  <span className={`status-badge status-${c.status}`}>{t(`status_${c.status}`)}</span>
                </div>
                <div style={{ fontSize: 13, color: '#444', margin: '6px 0' }}>{c.description || t('no_description')}</div>
                <div className="spread">
                  <span className="muted" style={{ fontSize: 12 }}>{new Date(c.reported_at).toLocaleString()}</span>
                  <select value={c.status} onChange={(e) => handleComplaintStatus(c.id, e.target.value)} style={{ width: 'auto', margin: 0, padding: '6px 8px', fontSize: 12 }}>
                    {STATUS_OPTIONS.map((st) => <option key={st} value={st}>{t(`status_${st}`)}</option>)}
                  </select>
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === 'tickets' && (
          <div>
            {tickets.length === 0 && <p className="empty">{t('no_tickets')}</p>}
            {tickets.map((tk) => {
              const cluster = clusters.find((c) => c.id === tk.cluster_id);
              const etaInfo = etaResults[tk.cluster_id];
              const eta = etaInfo?.eta || cluster?.predicted_restoration_hours;
              const cause = etaInfo?.cause;
              return (
                <div key={tk.id} className="list-card">
                  <div className="spread">
                    <strong>#{tk.id} — {cluster?.district || 'Unknown'} / {cluster?.sector_name || ''}</strong>
                    <span className="status-badge status-pending">{tk.status}</span>
                  </div>
                  <div style={{ fontSize: 13, margin: '6px 0' }}>{cluster?.cluster_size || 0} {t('reports')}{cluster?.schedule_match ? ` · ${t('scheduled_outage')}` : ''}</div>
                  {eta && <div style={{ fontSize: 13 }}>{t('eta')}: <strong>{eta} {t('hours')}</strong></div>}
                  {cause && <div style={{ fontSize: 13 }}>{t('predicted_cause')}: <strong>{cause}</strong>{etaInfo?.confidence ? ` (${(etaInfo.confidence * 100).toFixed(0)}%)` : ''}</div>}
                  <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                    {tk.status === 'open' && <button className="btn-secondary" onClick={() => handleAck(tk.id)}>{t('acknowledge')}</button>}
                    {tk.status !== 'closed' && (
                      <>
                        <button className="btn-primary" onClick={() => handleClose(tk.id, tk.cluster_id)}>{t('close_ticket')}</button>
                        <button className="btn-secondary" onClick={() => handlePredict(tk.cluster_id)}>{t('predict_eta')}</button>
                      </>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {tab === 'schedules' && (
          <div>
            <form className="card" onSubmit={handleCreateSchedule}>
              <div className="section-title" style={{ marginTop: 0 }}>🗓️ {t('create_schedule')}</div>
              <label>{t('schedule_title')}</label>
              <input value={form.title} onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))} placeholder="Remera substation maintenance" />
              <label>{t('description')}</label>
              <input value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} />
              <label>{t('reason')}</label>
              <select value={form.reason_category} onChange={(e) => setForm((f) => ({ ...f, reason_category: e.target.value }))}>
                {['Maintenance', 'Extension', 'Construction', 'Upgrading', 'Relocation', 'Stringing', 'Black Start Test', 'Other'].map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div><label>{t('start')}</label><input type="datetime-local" value={form.scheduled_start} onChange={(e) => setForm((f) => ({ ...f, scheduled_start: e.target.value }))} /></div>
                <div><label>{t('end')}</label><input type="datetime-local" value={form.scheduled_end} onChange={(e) => setForm((f) => ({ ...f, scheduled_end: e.target.value }))} /></div>
              </div>
              <label>{t('affected_districts')}</label>
              <input value={form.affected_districts} onChange={(e) => setForm((f) => ({ ...f, affected_districts: e.target.value }))} placeholder="Gasabo, Kicukiro" />
              <label>{t('affected_sectors')}</label>
              <input value={form.affected_sectors} onChange={(e) => setForm((f) => ({ ...f, affected_sectors: e.target.value }))} placeholder="Remera, Kimironko" />
              <button className="btn-primary auth-full-btn" type="submit" disabled={submitting} style={{ marginTop: 6 }}>{t('create_schedule')}</button>
              {formMsg && <p style={{ marginTop: 8, color: 'var(--brand)', fontSize: 13 }}>{formMsg}</p>}
            </form>

            <div className="section-title">📋 {t('reg_schedules')}</div>
            {schedules.length === 0 && <p className="empty">{t('no_upcoming')}</p>}
            {schedules.slice(0, 10).map((s) => (
              <div key={s.id} className="list-card" style={{ opacity: s.is_stale ? 0.6 : 1 }}>
                <div className="spread"><strong>{s.title?.slice(0, 60)}</strong><span className="pill pill-future">{s.reason_category}</span></div>
                <div style={{ fontSize: 12, color: '#555', marginTop: 4 }}>
                  {s.scheduled_start && new Date(s.scheduled_start).toLocaleString()}
                  {s.scheduled_end ? ` → ${new Date(s.scheduled_end).toLocaleString()}` : ''}
                </div>
                <div style={{ fontSize: 12, marginTop: 4 }}>{s.affected_districts?.join(', ')}{s.is_stale ? ` (${t('stale')})` : ''}</div>
              </div>
            ))}
          </div>
        )}

        {tab === 'leaderboard' && (
          <div>
            <div className="section-title" style={{ marginTop: 0 }}>🏆 {t('citizens')}</div>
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
                {leaders.length === 0 && <tr><td colSpan={4} className="empty">{t('no_data')}</td></tr>}
                {leaders.map((e) => (
                  <tr key={e.rank}>
                    <td>{e.rank === 1 ? '🥇' : e.rank === 2 ? '🥈' : e.rank === 3 ? '🥉' : e.rank}</td>
                    <td>{e.display_name || 'Anonymous'}</td>
                    <td>{e.district}</td>
                    <td style={{ textAlign: 'right', fontWeight: 700 }}>{e.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="section-title">📍 {t('districts')}</div>
            <table className="data-table">
              <thead>
                <tr>
                  <th>{t('district')}</th>
                  <th style={{ textAlign: 'right' }}>{t('points')}</th>
                  <th style={{ textAlign: 'right' }}>{t('reports')}</th>
                </tr>
              </thead>
              <tbody>
                {districtLeaders.length === 0 && <tr><td colSpan={3} className="empty">{t('no_data')}</td></tr>}
                {districtLeaders.map((e) => (
                  <tr key={e.district}>
                    <td>{e.district}</td>
                    <td style={{ textAlign: 'right', fontWeight: 700 }}>{e.total_points}</td>
                    <td style={{ textAlign: 'right' }}>{e.report_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
