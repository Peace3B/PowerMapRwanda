import { useRef } from 'react';
import { MapContainer, TileLayer, CircleMarker, Popup, Marker, Polygon } from 'react-leaflet';
import L from 'leaflet';
import { maskPositions, rwandaRings, rwandaBounds } from './rwandaBoundary';

const RISK_COLORS = { low: '#2e7d32', medium: '#fbc02d', high: '#e53935' };
const STATION_COLORS = { generation: '#1565c0', transmission: '#7b1fa2', distribution: '#2e7d32' };

// Pad the national bounds slightly so the border isn't flush against the frame.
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
  if (rainfall > 5) return '#1565c0';
  if (rainfall > 2) return '#42a5f5';
  if (rainfall > 0.5) return '#90caf9';
  return '#e3f2fd';
}

const userIcon = L.divIcon({
  className: '',
  html: '<div style="width:16px;height:16px;border-radius:50%;background:#1565c0;border:3px solid white;box-shadow:0 2px 6px rgba(0,0,0,0.4)"></div>',
  iconSize: [16, 16],
});

function LegendSwatch({ color, label, circle = true }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 4 }}>
      <span style={{ width: 12, height: 12, borderRadius: circle ? '50%' : 2, background: color, display: 'inline-block', border: '1px solid rgba(0,0,0,0.15)' }} />
      {label}
    </div>
  );
}

function MapLegend({ showRisk, showStations, showWeather }) {
  if (!showRisk && !showStations && !showWeather) return null;
  return (
    <div style={{ position: 'absolute', bottom: 18, left: 10, zIndex: 1000, background: 'white', padding: '10px 12px', borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.15)', fontSize: 12, maxWidth: 180 }}>
      {showRisk && (
        <div style={{ marginBottom: showStations || showWeather ? 10 : 0 }}>
          <strong>Risk zones</strong>
          <LegendSwatch color={RISK_COLORS.low} label="Low risk" />
          <LegendSwatch color={RISK_COLORS.medium} label="Medium risk" />
          <LegendSwatch color={RISK_COLORS.high} label="High risk" />
        </div>
      )}
      {showStations && (
        <div style={{ marginBottom: showWeather ? 10 : 0 }}>
          <strong>REG stations</strong>
          <LegendSwatch color={STATION_COLORS.generation} label="Generation" />
          <LegendSwatch color={STATION_COLORS.transmission} label="Transmission" />
          <LegendSwatch color={STATION_COLORS.distribution} label="Distribution" />
        </div>
      )}
      {showWeather && (
        <div>
          <strong>Weather (rainfall)</strong>
          <LegendSwatch color="#1565c0" label="Heavy (>5 mm/h)" />
          <LegendSwatch color="#42a5f5" label="Moderate (2–5)" />
          <LegendSwatch color="#90caf9" label="Light (0.5–2)" />
          <LegendSwatch color="#e3f2fd" label="Dry (<0.5)" />
        </div>
      )}
    </div>
  );
}

export default function RwandaMap({
  stations = [], riskZones = [], clusters = [], weather = [],
  userLocation = null,
  showRisk = true, showStations = true, showWeather = false,
}) {
  const mapRef = useRef(null);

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

        {/* Mask everything outside Rwanda, then trace the national border. */}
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
            <Popup><strong>Your location</strong></Popup>
          </Marker>
        )}

        {showWeather && weather.map((w, i) => (
          <CircleMarker
            key={`w-${i}`}
            center={[w.lat, w.lon]}
            radius={6}
            pathOptions={{ color: weatherColor(w.rainfall_intensity_mm_h), fillColor: weatherColor(w.rainfall_intensity_mm_h), fillOpacity: 0.6 }}
          >
            <Popup>
              {w.district}<br />
              Rain: {w.rainfall_intensity_mm_h?.toFixed(1)} mm/h<br />
              Lightning: {(w.lightning_probability * 100)?.toFixed(0)}%<br />
              Wind: {w.wind_speed_kmh?.toFixed(0)} km/h<br />
              Temp: {w.temperature_c?.toFixed(1)}°C
            </Popup>
          </CircleMarker>
        ))}

        {showRisk && riskZones.map((z) => (
          <CircleMarker
            key={z.sector_id}
            center={[z.latitude, z.longitude]}
            radius={14}
            pathOptions={{
              color: '#ffffff',
              weight: 2,
              fillColor: RISK_COLORS[z.risk_level] || '#999',
              fillOpacity: 0.85,
            }}
          >
            <Popup>
              <strong>{z.sector_name}</strong> ({z.district})<br />
              Risk: <span className={`risk-${z.risk_level}`}>{z.risk_level}</span>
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
              {c.status}{c.schedule_match ? ' (scheduled)' : ''}<br />
              {c.predicted_restoration_hours && `ETA: ${c.predicted_restoration_hours}h`}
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
      <MapLegend showRisk={showRisk} showStations={showStations} showWeather={showWeather} />
    </div>
  );
}
