import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import RwandaMap from '../components/RwandaMap';
import { mapApi, technician } from '../services/api';
import { useMapRefresh } from '../hooks/useMapRefresh';

export default function TechnicianPage() {
  const { t } = useTranslation();
  const [tickets, setTickets] = useState([]);
  const [clusters, setClusters] = useState([]);
  const [schedules, setSchedules] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [mapData, setMapData] = useState({ stations: [], heatmap: [], riskZones: [], clusters: [], weather: [] });
  const [layers, setLayers] = useState({ heatmap: true, risk: true, stations: true, weather: true });
  const [etaResults, setEtaResults] = useState({});

  const load = useCallback(async () => {
    const [tk, cl, sch, an, s, h, r, c, w] = await Promise.all([
      technician.tickets(), technician.clusters(), technician.schedules(), technician.analytics(),
      mapApi.stations(), mapApi.heatmap(), mapApi.riskZones(), mapApi.clusters(), mapApi.weather(),
    ]);
    setTickets(tk.data);
    setClusters(cl.data);
    setSchedules(sch.data);
    setAnalytics(an.data);
    setMapData({ stations: s.data, heatmap: h.data, riskZones: r.data, clusters: c.data, weather: w.data });
  }, []);

  useEffect(() => {
    load().catch(console.error);
    const interval = setInterval(load, 5000);
    return () => clearInterval(interval);
  }, [load]);

  useMapRefresh(load);

  const handleAck = async (id) => {
    await technician.acknowledge(id, 'Acknowledged by technician');
    load();
  };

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
      [clusterId]: {
        eta: data.predicted_restoration_hours,
        cause: data.predicted_cause?.cause,
        confidence: data.predicted_cause?.confidence,
      },
    }));
    load();
  };

  const toggle = (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] }));

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 400px', height: 'calc(100vh - 48px)' }}>
      <div style={{ position: 'relative' }}>
        <div style={{ position: 'absolute', top: 10, right: 10, zIndex: 1000, background: 'white', padding: 8, borderRadius: 8, fontSize: 12 }}>
          {['heatmap', 'risk', 'stations', 'weather'].map((key) => (
            <label key={key} style={{ display: 'block' }}>
              <input type="checkbox" checked={layers[key]} onChange={() => toggle(key)} /> {t(key)}
            </label>
          ))}
        </div>
        <RwandaMap {...mapData} showHeatmap={layers.heatmap} showRisk={layers.risk} showStations={layers.stations} showWeather={layers.weather} />
      </div>

      <div style={{ overflow: 'auto', padding: 16, background: '#fafafa' }}>
        <h2>{t('technician_dashboard')}</h2>

        {analytics && (
          <div className="card" style={{ marginTop: 12, fontSize: 14 }}>
            <p>{t('total_reports')}: <strong>{analytics.total_reports}</strong></p>
            <p>{t('verified_clusters')}: <strong>{analytics.verified_clusters}</strong></p>
            <p>{t('avg_duration')}: <strong>{analytics.avg_duration_hours.toFixed(1)}h</strong></p>
          </div>
        )}

        <h3 style={{ marginTop: 16 }}>{t('reg_schedules')}</h3>
        {schedules.slice(0, 5).map((s) => (
          <div key={s.id} className="card" style={{ marginTop: 6, fontSize: 12, opacity: s.is_stale ? 0.6 : 1 }}>
            <strong>{s.reason_category}</strong> — {s.title?.slice(0, 50)}<br />
            {s.affected_districts?.join(', ')}{s.is_stale ? ` (${t('stale')})` : ''}
          </div>
        ))}

        <h3 style={{ marginTop: 16 }}>{t('active_clusters')} / {t('tickets')}</h3>
        {tickets.map((tk) => {
          const cluster = clusters.find((c) => c.id === tk.cluster_id);
          const etaInfo = etaResults[tk.cluster_id];
          const eta = etaInfo?.eta || cluster?.predicted_restoration_hours;
          const cause = etaInfo?.cause;
          return (
            <div key={tk.id} className="card" style={{ marginTop: 8, fontSize: 13 }}>
              <p><strong>#{tk.id}</strong> — {cluster?.district || 'Unknown'} / {cluster?.sector_name || ''}</p>
              <p>{t('status')}: <strong>{tk.status}</strong> | {cluster?.cluster_size || 0} reports</p>
              {cluster?.schedule_match && <p style={{ color: '#1565c0' }}>{t('scheduled_outage')}</p>}
              {eta && <p>{t('eta')}: <strong>{eta} {t('hours')}</strong></p>}
              {cause && <p>Predicted cause: <strong>{cause}</strong>{etaInfo?.confidence ? ` (${(etaInfo.confidence * 100).toFixed(0)}%)` : ''}</p>}
              <div style={{ display: 'flex', gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
                {tk.status === 'open' && (
                  <button className="btn-secondary" onClick={() => handleAck(tk.id)}>{t('acknowledge')}</button>
                )}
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

        {analytics?.reason_distribution?.length > 0 && (
          <>
            <h3 style={{ marginTop: 16 }}>{t('reason_distribution')}</h3>
            <div className="card" style={{ fontSize: 12 }}>
              {analytics.reason_distribution.map((r) => (
                <div key={r.reason} style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <span>{r.reason}</span>
                  <strong>{r.count}</strong>
                </div>
              ))}
            </div>
          </>
        )}

        {analytics?.top_districts && (
          <>
            <h3 style={{ marginTop: 16 }}>{t('top_districts')}</h3>
            <div className="card" style={{ fontSize: 12 }}>
              {analytics.top_districts.map((d) => (
                <p key={d.district}>{d.district}: {d.count}</p>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
