import { useState } from 'react';

function describeError(err) {
  switch (err?.code) {
    case 1: // PERMISSION_DENIED
      return 'Location permission denied — allow location access for this site in your browser settings, then try again';
    case 2: // POSITION_UNAVAILABLE
      return 'Location unavailable — check that your device location/GPS is turned on';
    case 3: // TIMEOUT
      return 'Getting your location took too long — try again outdoors or near a window';
    default:
      return 'Could not get your GPS location — please try again';
  }
}

export function useGeolocation() {
  const [location, setLocation] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const getLocation = () => {
    setLoading(true);
    setError('');

    if (!('geolocation' in navigator)) {
      setError('Geolocation is not supported by your browser');
      setLoading(false);
      return;
    }

    const onSuccess = (pos) => {
      setLocation({
        latitude: pos.coords.latitude,
        longitude: pos.coords.longitude,
        accuracy: pos.coords.accuracy,
      });
      setError('');
      setLoading(false);
    };

    // First try a precise fix; if that times out or fails, retry with a faster,
    // lower-accuracy lookup (often network-based) so the user still gets a fix.
    navigator.geolocation.getCurrentPosition(
      onSuccess,
      () => {
        navigator.geolocation.getCurrentPosition(
          onSuccess,
          (err) => {
            setError(describeError(err));
            setLoading(false);
          },
          { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 }
        );
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 0 }
    );
  };

  return { location, error, loading, getLocation, setLocation };
}
