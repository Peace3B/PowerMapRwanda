import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import RwandaMap from '../components/RwandaMap';
import { engagement, mapApi } from '../services/api';
import { useMapRefresh } from '../hooks/useMapRefresh';

export default function MapPage() {
  const { t } = useTranslation();
  const [data, setData] = useState({ stations: [], heatmap: [], riskZones: [], clusters: [], weather: [] });
  const [layers, setLayers] = useState({ heatmap: true, risk: true, stations: true, weather: false });
  const [userLocation, setUserLocation] = useState(null);

  const load = useCallback(async () => {
    const [s, h, r, c, w] = await Promise.all([
      mapApi.stations(), mapApi.heatmap(), mapApi.riskZones(), mapApi.clusters(), mapApi.weather(),
    ]);
    setData({ stations: s.data, heatmap: h.data, riskZones: r.data, clusters: c.data, weather: w.data });
  }, []);

  useEffect(() => {
    const lat = parseFloat(localStorage.getItem('homeLat'));
    const lon = parseFloat(localStorage.getItem('homeLon'));
    if (Number.isFinite(lat) && Number.isFinite(lon)) {
      setUserLocation({ latitude: lat, longitude: lon });
    } else {
      engagement.profile().then((r) => {
        if (r.data.home_latitude != null && r.data.home_longitude != null) {
          setUserLocation({ latitude: r.data.home_latitude, longitude: r.data.home_longitude });
          localStorage.setItem('homeLat', String(r.data.home_latitude));
          localStorage.setItem('homeLon', String(r.data.home_longitude));
        }
      }).catch(() => {});
    }
  }, []);

  useEffect(() => {
    load();
    const interval = setInterval(load, 5000);
    const onRefresh = () => load();
    window.addEventListener('powermap:map-refresh', onRefresh);
    return () => {
      clearInterval(interval);
      window.removeEventListener('powermap:map-refresh', onRefresh);
    };
  }, [load]);

  useMapRefresh(load);

  const toggle = (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] }));

  return (
    <div style={{ position: 'relative' }}>
      <div style={{ position: 'absolute', top: 10, right: 10, zIndex: 1000, background: 'white', padding: 10, borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.15)', fontSize: 13 }}>
        <strong>{t('layers')}</strong>
        {['heatmap', 'risk', 'stations', 'weather'].map((key) => (
          <label key={key} style={{ display: 'block', marginTop: 4 }}>
            <input type="checkbox" checked={layers[key]} onChange={() => toggle(key)} /> {t(key)}
          </label>
        ))}
      </div>
      <RwandaMap
        {...data}
        userLocation={userLocation}
        showHeatmap={layers.heatmap}
        showRisk={layers.risk}
        showStations={layers.stations}
        showWeather={layers.weather}
      />
    </div>
  );
}
