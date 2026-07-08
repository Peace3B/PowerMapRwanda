import { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { MapContainer, TileLayer, CircleMarker, Popup, Marker, Polygon } from 'react-leaflet';
import L from 'leaflet';
import { maskPositions, rwandaRings, rwandaBounds } from './rwandaBoundary';

const RISK_COLORS = { low: '#2e7d32', medium: '#fbc02d', high: '#e53935', critical: '#b71c1c' };
const STATION_COLORS = { generation: '#1565c0', transmission: '#7b1fa2', distribution: '#2e7d32' };

const PAD = 0.15;
const MAX_BOUNDS = [
  [rwandaBounds[0][0] - PAD, rwandaBounds[0][1] - PAD],
  [rwandaBounds[1][0] + PAD, rwandaBounds[1][1] + PAD],
];

const stationIcon = (type) =>
  L.divIcon({
    className: '',
    html: `<div style="width:12px;height:12px;border-radius:50%;background:${STATION_COLORS[type] || '#2e7d32'};border:2px solid white;box-shadow:0 1px 3px rgba(0,0,0,0.4)"></div>`,
    iconSize: [12, 12],
  });

function weatherColor(rainfall) {
  const r = Number(rainfall) || 0;
  if (r > 5) return '#1565c0';
  if (r > 2) return '#42a5f5';
  if (r > 0.5) return '#90caf9';
  return '#e3f2fd';
}

function riskRadius(level) {
  if (level === 'high' || level === 'critical') return 22;
  if (level === 'medium') return 16;
  return 12;
}

const userIcon = L.divIcon({
  className: '',
  html: '<div style="width:16px;height:16px;border-radius:50%;background:#1565c0;border:3px solid white;box-shadow:0 2px 6px rgba(0,0,0,0.4)"></div>',
  iconSize: [16, 16],
});

function LegendSwatch({ color, label, circle = true, ring = false }) {
  return (
    <div className="map-legend-row">
      <span
        className={`map-legend-swatch${ring ? ' is-ring' : ''}`}
        style={{ background: color, borderColor: ring ? color : 'rgba(0,0,0,0.15)' }}
      />
      {label}
    </div>
  );
}

function MapLegend({ showRisk, showStations, showWeather, showClusters, t }) {
  if (!showRisk && !showStations && !showWeather && !showClusters) return null;
  return (
    <div className="map-legend">
      {showRisk && (
        <div className="map-legend-section">
          <strong>{t('legend_risk_zones')}</strong>
          <LegendSwatch color={RISK_COLORS.low} label={t('legend_low_risk')} />
          <LegendSwatch color={RISK_COLORS.medium} label={t('legend_medium_risk')} />
          <LegendSwatch color={RISK_COLORS.high} label={t('legend_high_risk')} ring />
        </div>
      )}
      {showWeather && (
        <div className="map-legend-section">
          <strong>{t('legend_weather')}</strong>
          <LegendSwatch color="#1565c0" label={t('legend_rain_heavy')} />
          <LegendSwatch color="#42a5f5" label={t('legend_rain_moderate')} />
          <LegendSwatch color="#90caf9" label={t('legend_rain_light')} />
          <LegendSwatch color="#e3f2fd" label={t('legend_rain_dry')} />
        </div>
      )}
      {showStations && (
        <div className="map-legend-section">
          <strong>{t('legend_stations')}</strong>
          <LegendSwatch color={STATION_COLORS.generation} label={t('legend_generation')} />
          <LegendSwatch color={STATION_COLORS.transmission} label={t('legend_transmission')} />
          <LegendSwatch color={STATION_COLORS.distribution} label={t('legend_distribution')} />
        </div>
      )}
      {showClusters && (
        <div className="map-legend-section">
          <strong>{t('legend_outages')}</strong>
          <LegendSwatch color="#c62828" label={t('legend_verified_outage')} />
          <LegendSwatch color="#ff9800" label={t('legend_pending_outage')} />
        </div>
      )}
    </div>
  );
}

export default function RwandaMap({
  stations = [], riskZones = [], clusters = [], weather = [],
  userLocation = null,
  showRisk = true, showStations = true, showWeather = true,
}) {
  const { t } = useTranslation();
  const mapRef = useRef(null);
  const highRiskZones = riskZones.filter((z) => z.risk_level === 'high' || z.risk_level === 'critical');

  return (
    <div style={{ position: 'relative', height: '100%' }}>
      <MapContainer
        bounds={rwandaBounds}
        minZoom={7}
        maxZoom={16}
        maxBounds={MAX_BOUNDS}
        maxBoundsViscosity={1.0}
        className="map-container"
        ref={mapRef}
      >
        <TileLayer
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution="&copy; OpenStreetMap"
          noWrap
        />

        <Polygon
          positions={maskPositions}
          pathOptions={{ stroke: false, fillColor: '#dde6ee', fillOpacity: 0.95 }}
          interactive={false}
        />
        <Polygon
          positions={rwandaRings}
          pathOptions={{ color: '#1a5f2a', weight: 2, fill: false }}
          interactive={false}
        />

        {userLocation && (
          <Marker position={[userLocation.latitude, userLocation.longitude]} icon={userIcon}>
            <Popup><strong>{t('your_location')}</strong></Popup>
          </Marker>
        )}

        {showRisk && highRiskZones.map((z) => (
          <CircleMarker
            key={`hi-${z.sector_id}`}
            center={[z.latitude, z.longitude]}
            radius={30}
            pathOptions={{
              color: '#b71c1c',
              weight: 2,
              fillColor: RISK_COLORS.high,
              fillOpacity: 0.18,
              dashArray: '6 4',
            }}
          />
        ))}

        {showRisk && riskZones.map((z) => (
          <CircleMarker
            key={z.sector_id}
            center={[z.latitude, z.longitude]}
            radius={riskRadius(z.risk_level)}
            pathOptions={{
              color: z.risk_level === 'high' || z.risk_level === 'critical' ? '#b71c1c' : '#ffffff',
              weight: z.risk_level === 'high' || z.risk_level === 'critical' ? 3 : 2,
              fillColor: RISK_COLORS[z.risk_level] || '#999',
              fillOpacity: z.risk_level === 'high' || z.risk_level === 'critical' ? 0.72 : 0.55,
            }}
          >
            <Popup>
              <strong>{z.sector_name}</strong> ({z.district})<br />
              {t('risk')}: <span className={`risk-${z.risk_level}`}>{z.risk_level}</span>
              {z.risk_score != null && ` — ${(z.risk_score * 100).toFixed(0)}%`}
            </Popup>
          </CircleMarker>
        ))}

        {clusters.map((c) => (
          <CircleMarker
            key={c.id}
            center={[c.latitude, c.longitude]}
            radius={8 + c.cluster_size}
            pathOptions={{ color: c.status === 'verified' ? '#c62828' : '#ff9800', fillOpacity: 0.7 }}
          >
            <Popup>
              Cluster #{c.id} — {c.cluster_size} reports<br />
              {c.status}{c.schedule_match ? ` (${t('scheduled_outage')})` : ''}<br />
              {c.predicted_restoration_hours && `${t('eta')}: ${c.predicted_restoration_hours}${t('hours')}`}
            </Popup>
          </CircleMarker>
        ))}

        {showWeather && weather.map((w, i) => (
          <CircleMarker
            key={`w-${w.sector_code || i}`}
            center={[w.lat, w.lon]}
            radius={9}
            pathOptions={{
              color: '#ffffff',
              weight: 2,
              fillColor: weatherColor(w.rainfall_intensity_mm_h),
              fillOpacity: 0.92,
            }}
          >
            <Popup>
              <strong>{w.district}</strong>
              {w.sector_code ? ` (${w.sector_code})` : ''}<br />
              {t('weather')}: {w.rainfall_intensity_mm_h?.toFixed(1)} mm/h<br />
              {t('legend_lightning')}: {(w.lightning_probability * 100)?.toFixed(0)}%<br />
              {t('legend_wind')}: {w.wind_speed_kmh?.toFixed(0)} km/h<br />
              {t('legend_temp')}: {w.temperature_c?.toFixed(1)}°C
            </Popup>
          </CircleMarker>
        ))}

        {showStations && stations.map((s) => (
          <Marker key={s.id} position={[s.latitude, s.longitude]} icon={stationIcon(s.station_type)}>
            <Popup>
              <strong>{s.name}</strong><br />
              {s.station_type}{s.capacity_mw ? ` — ${s.capacity_mw} MW` : ''}
            </Popup>
          </Marker>
        ))}
      </MapContainer>

      <MapLegend
        showRisk={showRisk}
        showStations={showStations}
        showWeather={showWeather}
        showClusters={clusters.length > 0}
        t={t}
      />

      {showRisk && highRiskZones.length > 0 && (
        <div className="map-high-risk-banner">
          {t('high_risk_alert', { count: highRiskZones.length })}
        </div>
      )}
    </div>
  );
}
