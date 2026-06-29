import rwandaGeo from '../data/rwanda.geo.json';

// Convert the Rwanda ADM0 GeoJSON (MultiPolygon, [lng, lat]) into Leaflet-ready
// data used to render an "only Rwanda" map: a border outline, a mask that hides
// everything outside the national border, and the bounds to fit the view to.

function extractOuterRings(geojson) {
  const rings = [];
  for (const feature of geojson.features || []) {
    const geom = feature.geometry;
    if (!geom) continue;
    if (geom.type === 'Polygon') {
      rings.push(geom.coordinates[0]);
    } else if (geom.type === 'MultiPolygon') {
      for (const polygon of geom.coordinates) rings.push(polygon[0]);
    }
  }
  // GeoJSON is [lng, lat]; Leaflet wants [lat, lng].
  return rings.map((ring) => ring.map(([lng, lat]) => [lat, lng]));
}

export const rwandaRings = extractOuterRings(rwandaGeo);

// Outer ring covering the whole world; combined with the Rwanda rings as holes
// it produces a fill that blanks out every country except Rwanda.
const WORLD_RING = [
  [-89.9, -179.9],
  [-89.9, 179.9],
  [89.9, 179.9],
  [89.9, -179.9],
];

export const maskPositions = [WORLD_RING, ...rwandaRings];

function computeBounds(rings) {
  let minLat = 90;
  let maxLat = -90;
  let minLng = 180;
  let maxLng = -180;
  for (const ring of rings) {
    for (const [lat, lng] of ring) {
      if (lat < minLat) minLat = lat;
      if (lat > maxLat) maxLat = lat;
      if (lng < minLng) minLng = lng;
      if (lng > maxLng) maxLng = lng;
    }
  }
  return [
    [minLat, minLng],
    [maxLat, maxLng],
  ];
}

export const rwandaBounds = computeBounds(rwandaRings);
