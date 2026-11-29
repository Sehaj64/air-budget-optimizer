import React, { useEffect, useRef, useState } from 'react';
import { LocateFixed, MapPin, RefreshCw, Search } from 'lucide-react';
import {
  searchLocationsRemoteOrLocal,
  type LocationMatch,
} from '../services/apiClient';

interface LocationPickerProps {
  activeLocationName: string;
  activeLat: number;
  activeLon: number;
  isLive: boolean;
  locating: boolean;
  locationError: string | null;
  recentLocations: LocationMatch[];
  onUseMyLocation: () => void;
  onSelectLocation: (loc: LocationMatch) => void;
}

const QUICK_LIVE_METROS: LocationMatch[] = [
  { name: 'Gurugram', regionLabel: 'Haryana, India', displayName: 'Gurugram, Haryana', lat: 28.4595, lon: 77.0266 },
  { name: 'Pune', regionLabel: 'Maharashtra, India', displayName: 'Pune, Maharashtra', lat: 18.5204, lon: 73.8567 },
  { name: 'Kolkata', regionLabel: 'West Bengal, India', displayName: 'Kolkata, West Bengal', lat: 22.5726, lon: 88.3639 },
  { name: 'London', regionLabel: 'United Kingdom', displayName: 'London, UK', lat: 51.5072, lon: -0.1276 },
];

export const LocationPicker: React.FC<LocationPickerProps> = ({
  activeLocationName,
  activeLat,
  activeLon,
  isLive,
  locating,
  locationError,
  recentLocations,
  onUseMyLocation,
  onSelectLocation,
}) => {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<LocationMatch[]>([]);
  const [searching, setSearching] = useState(false);
  const [openDropdown, setOpenDropdown] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpenDropdown(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setResults([]);
      setOpenDropdown(false);
      return;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const matches = await searchLocationsRemoteOrLocal(q);
        setResults(matches);
        setOpenDropdown(matches.length > 0);
      } finally {
        setSearching(false);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [query]);

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        marginTop: 10,
        paddingTop: 10,
        borderTop: '1px solid var(--hair)',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <button
          type="button"
          className={`btn btn-sm ${isLive ? 'btn-primary' : ''}`}
          onClick={onUseMyLocation}
          disabled={locating}
          title="Detect GPS location and fetch live 24-hour AQI"
        >
          {locating ? <RefreshCw size={14} className="spin" /> : <LocateFixed size={14} />}
          {locating ? 'Locating...' : 'Use My Location (GPS)'}
        </button>

        <div ref={containerRef} style={{ position: 'relative', flex: '1 1 240px', maxWidth: 360 }}>
          <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
            <Search
              size={14}
              color="var(--mute)"
              style={{ position: 'absolute', left: 10, pointerEvents: 'none' }}
            />
            <input
              type="text"
              aria-label="Search any city worldwide for live air quality"
              className="input-sm"
              style={{ width: '100%', paddingLeft: 30, paddingRight: 10 }}
              placeholder="Search any city (e.g. Pune, Gurugram, Jaipur)..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onFocus={() => {
                if (results.length > 0) setOpenDropdown(true);
              }}
            />
          </div>

          {openDropdown && results.length > 0 && (
            <div
              style={{
                position: 'absolute',
                top: 'calc(100% + 4px)',
                left: 0,
                right: 0,
                background: '#ffffff',
                border: '1px solid var(--hair)',
                borderRadius: 8,
                boxShadow: '0 12px 28px rgba(15, 23, 42, 0.14)',
                zIndex: 40,
                maxHeight: 240,
                overflowY: 'auto',
              }}
            >
              {results.map((r, idx) => (
                <button
                  key={`${r.name}-${r.lat}-${idx}`}
                  type="button"
                  onClick={() => {
                    onSelectLocation(r);
                    setQuery('');
                    setOpenDropdown(false);
                  }}
                  style={{
                    width: '100%',
                    textAlign: 'left',
                    padding: '9px 12px',
                    border: 'none',
                    borderBottom: idx < results.length - 1 ? '1px solid var(--hair-light)' : 'none',
                    background: '#ffffff',
                    cursor: 'pointer',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 8,
                    fontSize: 13,
                  }}
                >
                  <span>
                    <strong style={{ color: 'var(--ink)' }}>{r.name}</strong>
                    {r.regionLabel ? (
                      <span style={{ color: 'var(--mute)', marginLeft: 6, fontSize: 12 }}>
                        {r.regionLabel}
                      </span>
                    ) : null}
                  </span>
                  <span className="mono" style={{ fontSize: 11, color: 'var(--mute)' }}>
                    {r.lat.toFixed(2)}, {r.lon.toFixed(2)}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        <span className="pill pill-teal" style={{ fontSize: 12 }}>
          <MapPin size={12} />
          {activeLocationName}
          <span className="mono" style={{ opacity: 0.78, fontSize: 11 }}>
            ({activeLat.toFixed(2)}°, {activeLon.toFixed(2)}°)
          </span>
        </span>

        {searching && (
          <span style={{ fontSize: 12, color: 'var(--mute)' }}>Searching...</span>
        )}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
        <span style={{ fontSize: 11.5, color: 'var(--mute)' }}>
          {recentLocations.length > 0 ? 'Saved & quick live cities:' : 'Quick live cities (Open-Meteo):'}
        </span>
        {[
          ...recentLocations,
          ...QUICK_LIVE_METROS.filter(
            (m) => !recentLocations.some((r) => r.name.toLowerCase() === m.name.toLowerCase())
          ),
        ]
          .slice(0, 6)
          .map((loc) => (
            <button
              key={`${loc.name}-${loc.lat}-${loc.lon}`}
              type="button"
              className={`seg-btn ${activeLocationName === loc.displayName && isLive ? 'active-teal' : ''}`}
              style={{ fontSize: 11.5, padding: '4px 9px' }}
              onClick={() => onSelectLocation(loc)}
            >
              {loc.displayName}
            </button>
          ))}
      </div>

      {locationError && (
        <div style={{ fontSize: 12, color: 'var(--red-dark)' }}>
          {locationError}
        </div>
      )}
    </div>
  );
};

