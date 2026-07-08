import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import RwandaMap from '../components/RwandaMap';
import { engagement, mapApi } from '../services/api';
import { useMapRefresh } from '../hooks/useMapRefresh';

export default function MapPage() {
  const { t } = useTranslation();
  const [data, setData] = useState({ stations: [], riskZones: [], clusters: [], weather: [] });
  const [layers, setLayers] = useState({ risk: true, stations: true, weather: true });
  const [userLocation, setUserLocation] = useState(null);

  const load = useCallback(async () => {
    try {
      const [s, r, c, w] = await Promise.all([
        mapApi.stations(), mapApi.riskZones(), mapApi.clusters(), mapApi.weather(),
      ]);
      setData({ stations: s.data, riskZones: r.data, clusters: c.data, weather: w.data });
    } catch (err) {
      console.error('Map load failed:', err);
    }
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
      <div className="map-control">
        <strong>{t('layers')}</strong>
        {['risk', 'stations', 'weather'].map((key) => (
          <label key={key}>
            <input type="checkbox" checked={layers[key]} onChange={() => toggle(key)} /> {t(key)}
          </label>
        ))}
      </div>
      <RwandaMap
        {...data}
        userLocation={userLocation}
        showRisk={layers.risk}
        showStations={layers.stations}
        showWeather={layers.weather}
      />
    </div>
  );
}
