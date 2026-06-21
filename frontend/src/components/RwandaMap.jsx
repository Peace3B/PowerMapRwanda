import { useEffect, useRef } from 'react';
import { MapContainer, TileLayer, CircleMarker, Popup, Marker } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet.heat';

const RWANDA_CENTER = [-1.94, 29.87];
const RISK_COLORS = { low: '#4caf50', medium: '#ffeb3b', high: '#ff9800', critical: '#f44336' };

const stationIcon = (type) =>
  L.divIcon({
    className: '',
    html: `<div style="width:12px;height:12px;border-radius:50%;background:${type === 'generation' ? '#1565c0' : type === 'transmission' ? '#7b1fa2' : '#2e7d32'};border:2px solid white;box-shadow:0 1px 3px rgba(0,0,0,0.4)"></div>`,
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

export default function RwandaMap({
  stations = [], heatmap = [], riskZones = [], clusters = [], weather = [],
  userLocation = null,
  showHeatmap = true, showRisk = true, showStations = true, showWeather = false,
}) {
  const mapRef = useRef(null);
  const heatLayerRef = useRef(null);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (heatLayerRef.current) {
      map.removeLayer(heatLayerRef.current);
      heatLayerRef.current = null;
    }
    if (showHeatmap && heatmap.length) {
      const points = heatmap.map((p) => [p.latitude, p.longitude, p.intensity]);
      heatLayerRef.current = L.heatLayer(points, { radius: 25, blur: 15, maxZoom: 12 }).addTo(map);
    }
  }, [heatmap, showHeatmap]);

  return (
    <MapContainer center={RWANDA_CENTER} zoom={8} className="map-container" ref={mapRef}>
      <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap" />

      {userLocation && (
        <Marker position={[userLocation.latitude, userLocation.longitude]} icon={userIcon}>
          <Popup><strong>Your location</strong></Popup>
        </Marker>
      )}

      {showStations && stations.map((s) => (
        <Marker key={s.id} position={[s.latitude, s.longitude]} icon={stationIcon(s.station_type)}>
          <Popup>
            <strong>{s.name}</strong><br />
            {s.station_type}{s.capacity_mw ? ` — ${s.capacity_mw} MW` : ''}
          </Popup>
        </Marker>
      ))}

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
          radius={10}
          pathOptions={{ color: RISK_COLORS[z.risk_level] || '#999', fillColor: RISK_COLORS[z.risk_level], fillOpacity: 0.5 }}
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
    </MapContainer>
  );
}
