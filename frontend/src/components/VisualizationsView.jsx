import React, { useEffect, useState, useRef } from 'react';
import { 
  BarChart3, 
  MapPin, 
  Layers, 
  Thermometer, 
  Droplets, 
  Wind, 
  Fish, 
  Download, 
  RefreshCw, 
  Compass, 
  AlertCircle,
  Eye,
  CheckCircle2,
  Maximize2
} from 'lucide-react';
import { api } from '../services/api';
import Badge from './common/Badge';

export default function VisualizationsView() {
  const [data, setData] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activeDomain, setActiveDomain] = useState('all'); // 'all', 'oceanographic', 'fisheries', 'biodiversity'
  
  // GIS Map State
  const mapContainerRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const [mapDomainFilter, setMapDomainFilter] = useState('all');
  const [selectedPoint, setSelectedPoint] = useState(null);

  // Integrated observation query state
  const [integratedSpecies, setIntegratedSpecies] = useState('');
  const [integratedResults, setIntegratedResults] = useState(null);
  const [isQueryingIntegrated, setIsQueryingIntegrated] = useState(false);
  const [isExporting, setIsExporting] = useState(false);

  const loadData = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await api.getAnalyticsDistributions();
      setData(res);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Failed to load scientific visualization data.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  // Initialize or render GIS Map
  useEffect(() => {
    if (!data?.gis_points || !mapContainerRef.current) return;

    // Check if Leaflet is available in window or load it dynamically
    const initLeafletMap = () => {
      if (typeof window.L === 'undefined') {
        const link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
        document.head.appendChild(link);

        const script = document.createElement('script');
        script.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
        script.onload = () => setupMapInstance();
        document.head.appendChild(script);
      } else {
        setupMapInstance();
      }
    };

    const setupMapInstance = () => {
      if (!mapContainerRef.current || !window.L) return;

      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }

      // Default center: Arabian Sea / Indian Ocean & California transect corridor
      const map = window.L.map(mapContainerRef.current, {
        center: [16.0, 73.0],
        zoom: 5,
        zoomControl: true,
      });

      window.L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        attribution: '&copy; OpenStreetMap, &copy; CARTO',
        maxZoom: 18,
      }).addTo(map);

      mapInstanceRef.current = map;
      renderMarkers(map);
    };

    initLeafletMap();

    return () => {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
    };
  }, [data]);

  // Re-render markers when filter changes
  useEffect(() => {
    if (mapInstanceRef.current && window.L && data?.gis_points) {
      renderMarkers(mapInstanceRef.current);
    }
  }, [mapDomainFilter, data]);

  const renderMarkers = (map) => {
    if (!window.L || !map) return;

    // Clear existing layer groups if any
    map.eachLayer((layer) => {
      if (layer instanceof window.L.CircleMarker || layer instanceof window.L.Marker) {
        map.removeLayer(layer);
      }
    });

    const points = data.gis_points.filter((pt) => {
      if (mapDomainFilter === 'all') return true;
      if (mapDomainFilter === 'oceanographic') return pt.domain === 'oceanographic';
      if (mapDomainFilter === 'fisheries') return pt.domain === 'fisheries';
      if (mapDomainFilter === 'biodiversity') return pt.domain === 'biodiversity' || pt.domain === 'molecular';
      return true;
    });

    const bounds = [];

    points.forEach((pt) => {
      if (pt.lat == null || pt.lng == null) return;

      bounds.push([pt.lat, pt.lng]);

      const isOcean = pt.domain === 'oceanographic';
      const isFisheries = pt.domain === 'fisheries';
      const color = isOcean ? '#06b6d4' : isFisheries ? '#3b82f6' : '#10b981';

      const circle = window.L.circleMarker([pt.lat, pt.lng], {
        radius: isOcean ? 6 : 5,
        fillColor: color,
        color: '#ffffff',
        weight: 1,
        opacity: 0.9,
        fillOpacity: 0.75,
      }).addTo(map);

      circle.bindTooltip(
        `<div style="font-family: monospace; font-size: 11px;">
          <strong>${pt.label}</strong><br/>
          <span style="color: #94a3b8;">${pt.domain.toUpperCase()} &bull; ${pt.locality}</span>
        </div>`,
        { direction: 'top', className: 'gis-custom-tooltip' }
      );

      circle.on('click', () => {
        setSelectedPoint(pt);
      });
    });

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [25, 25], maxZoom: 8 });
    }
  };

  const handleQueryIntegrated = async (e) => {
    if (e) e.preventDefault();
    setIsQueryingIntegrated(true);
    try {
      const res = await api.getIntegratedObservations({
        species: integratedSpecies.trim() || undefined,
        pageSize: 10,
      });
      setIntegratedResults(res);
    } catch (err) {
      console.error('Integrated query failed:', err);
    } finally {
      setIsQueryingIntegrated(false);
    }
  };

  const handleExportData = async (format = 'csv') => {
    setIsExporting(true);
    try {
      await api.exportIntegratedData({
        species: integratedSpecies.trim() || undefined,
        format,
      });
    } catch (err) {
      alert(`Export failed: ${err.message}`);
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      {/* Header Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-slate-800/80 gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white font-mono">
            Scientific Visualizations &amp; GIS Intelligence
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Spatial-temporal oceanographic profiles, fisheries abundance comparisons, and cross-domain coordinate mapping.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <button
            onClick={() => handleExportData('csv')}
            disabled={isExporting}
            className="inline-flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs font-mono transition-colors shadow"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export Integrated CSV</span>
          </button>
          <button
            onClick={() => handleExportData('json')}
            disabled={isExporting}
            className="inline-flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-750 text-slate-200 text-xs font-mono border border-slate-700 transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            <span>JSON</span>
          </button>
          <button
            onClick={loadData}
            disabled={isLoading}
            className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-400 hover:text-white"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin text-cyan-400' : ''}`} />
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className="py-24 text-center">
          <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin mx-auto mb-3" />
          <p className="text-xs text-slate-400 font-mono">Computing domain distributions and spatial coordinates...</p>
        </div>
      ) : error ? (
        <div className="p-4 rounded-xl bg-red-950/40 border border-red-800 text-red-300 text-xs flex items-center space-x-2">
          <AlertCircle className="w-4 h-4" />
          <span>{error}</span>
        </div>
      ) : data ? (
        <div className="space-y-6">
          {/* Interactive GIS Geospatial Map Section */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 shadow-lg space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-800 pb-3">
              <div className="flex items-center space-x-2">
                <Compass className="w-5 h-5 text-cyan-400" />
                <h3 className="text-sm font-bold text-white font-mono uppercase tracking-wider">
                  Interactive Marine GIS Map
                </h3>
                <span className="text-xs font-mono text-slate-500">
                  ({data.gis_points?.length || 0} mapped stations &amp; specimen occurrences)
                </span>
              </div>

              {/* GIS Filter Pills */}
              <div className="flex flex-wrap items-center gap-1.5 text-xs font-mono">
                {[
                  { id: 'all', label: 'All Observations' },
                  { id: 'oceanographic', label: 'Oceanographic Stations (Cyan)' },
                  { id: 'fisheries', label: 'Fisheries Landings (Blue)' },
                  { id: 'biodiversity', label: 'Biodiversity Occurrences (Green)' },
                ].map((f) => (
                  <button
                    key={f.id}
                    onClick={() => setMapDomainFilter(f.id)}
                    className={`px-2.5 py-1 rounded-lg transition-all ${
                      mapDomainFilter === f.id
                        ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                        : 'bg-slate-850 hover:bg-slate-800 text-slate-400 border border-slate-800'
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Map Canvas Container */}
            <div className="relative w-full h-[420px] rounded-xl overflow-hidden border border-slate-800 bg-slate-950">
              <div ref={mapContainerRef} className="w-full h-full z-10" />

              {/* Selected Point Overlay Card */}
              {selectedPoint && (
                <div className="absolute bottom-4 left-4 z-20 max-w-sm p-3.5 rounded-xl bg-slate-900/95 border border-cyan-800/80 shadow-2xl backdrop-blur-md animate-fadeIn text-xs space-y-1 font-sans">
                  <div className="flex items-center justify-between border-b border-slate-800 pb-1">
                    <span className="font-mono text-[10px] uppercase font-bold text-cyan-400">{selectedPoint.domain}</span>
                    <button onClick={() => setSelectedPoint(null)} className="text-slate-500 hover:text-white"><X className="w-3.5 h-3.5" /></button>
                  </div>
                  <div className="font-bold text-white italic text-sm">{selectedPoint.label}</div>
                  <div className="text-slate-300 font-mono text-[11px]">Locality: {selectedPoint.locality}</div>
                  <div className="text-slate-400 font-mono text-[10px]">
                    Lat: {selectedPoint.lat.toFixed(4)}&deg; &bull; Lon: {selectedPoint.lng.toFixed(4)}&deg;
                  </div>
                  <div className="text-slate-500 font-mono text-[10px]">Dataset: {selectedPoint.dataset}</div>
                </div>
              )}
            </div>
          </div>

          {/* Oceanographic Scientific Visualizations */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Temperature Distribution Histogram */}
            <div className="p-5 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-4">
              <div className="flex items-center space-x-2 border-b border-slate-800 pb-2">
                <Thermometer className="w-4 h-4 text-cyan-400" />
                <h4 className="text-xs font-bold uppercase text-white font-mono tracking-wider">
                  Temperature Distribution (Hydrographic Surveys)
                </h4>
              </div>

              <div className="space-y-2.5 font-mono text-xs">
                {data.oceanographic?.temperature_distribution?.map((bin, i) => {
                  const maxCount = Math.max(...data.oceanographic.temperature_distribution.map((b) => b.count), 1);
                  const pct = ((bin.count / maxCount) * 100).toFixed(0);
                  return (
                    <div key={i} className="space-y-1">
                      <div className="flex justify-between text-slate-300 text-[11px]">
                        <span>{bin.range}</span>
                        <span className="font-bold text-cyan-300">{bin.count.toLocaleString()} readings</span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-slate-950 overflow-hidden border border-slate-800/80">
                        <div
                          className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 rounded-full transition-all duration-500"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Salinity Distribution Histogram */}
            <div className="p-5 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-4">
              <div className="flex items-center space-x-2 border-b border-slate-800 pb-2">
                <Droplets className="w-4 h-4 text-teal-400" />
                <h4 className="text-xs font-bold uppercase text-white font-mono tracking-wider">
                  Salinity Profile Distribution (PSU)
                </h4>
              </div>

              <div className="space-y-2.5 font-mono text-xs">
                {data.oceanographic?.salinity_distribution?.map((bin, i) => {
                  const maxCount = Math.max(...data.oceanographic.salinity_distribution.map((b) => b.count), 1);
                  const pct = ((bin.count / maxCount) * 100).toFixed(0);
                  return (
                    <div key={i} className="space-y-1">
                      <div className="flex justify-between text-slate-300 text-[11px]">
                        <span>{bin.range}</span>
                        <span className="font-bold text-teal-300">{bin.count.toLocaleString()} readings</span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-slate-950 overflow-hidden border border-slate-800/80">
                        <div
                          className="h-full bg-gradient-to-r from-teal-500 to-emerald-500 rounded-full transition-all duration-500"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Depth Profile Gradient */}
            <div className="p-5 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-4">
              <div className="flex items-center space-x-2 border-b border-slate-800 pb-2">
                <Layers className="w-4 h-4 text-blue-400" />
                <h4 className="text-xs font-bold uppercase text-white font-mono tracking-wider">
                  Ocean Depth Profiles &amp; Water Column Stratification
                </h4>
              </div>

              <div className="space-y-3 font-mono text-xs">
                {data.oceanographic?.depth_profiles?.map((dp, i) => (
                  <div key={i} className="p-3 rounded-xl bg-slate-950 border border-slate-850 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div>
                      <div className="font-bold text-white text-[11px]">{dp.bracket}</div>
                      <div className="text-[10px] text-slate-500">{dp.count.toLocaleString()} sensor readings</div>
                    </div>
                    <div className="flex items-center space-x-3 text-[11px]">
                      <div>Temp: <span className="text-cyan-300 font-bold">{dp.avg_temp_c !== null ? `${dp.avg_temp_c}°C` : 'N/A'}</span></div>
                      <div>O₂: <span className="text-teal-300 font-bold">{dp.avg_oxygen_ml_l !== null ? `${dp.avg_oxygen_ml_l} ml/L` : 'N/A'}</span></div>
                      <div>Salinity: <span className="text-blue-300 font-bold">{dp.avg_salinity !== null ? `${dp.avg_salinity} PSU` : 'N/A'}</span></div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Dissolved Oxygen Hypoxia Zones */}
            <div className="p-5 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-4">
              <div className="flex items-center space-x-2 border-b border-slate-800 pb-2">
                <Wind className="w-4 h-4 text-emerald-400" />
                <h4 className="text-xs font-bold uppercase text-white font-mono tracking-wider">
                  Dissolved Oxygen &amp; Hypoxic Zone Distribution
                </h4>
              </div>

              <div className="space-y-2.5 font-mono text-xs">
                {data.oceanographic?.oxygen_trends?.map((bin, i) => {
                  const maxCount = Math.max(...data.oceanographic.oxygen_trends.map((b) => b.count), 1);
                  const pct = ((bin.count / maxCount) * 100).toFixed(0);
                  return (
                    <div key={i} className="space-y-1">
                      <div className="flex justify-between text-slate-300 text-[11px]">
                        <span>{bin.range}</span>
                        <span className="font-bold text-emerald-300">{bin.count.toLocaleString()}</span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-slate-950 overflow-hidden border border-slate-800/80">
                        <div
                          className="h-full bg-gradient-to-r from-emerald-500 to-cyan-500 rounded-full transition-all duration-500"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Fisheries & Biodiversity Dominance */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Top Species Abundance */}
            <div className="p-5 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-4">
              <div className="flex items-center space-x-2 border-b border-slate-800 pb-2">
                <Fish className="w-4 h-4 text-cyan-400" />
                <h4 className="text-xs font-bold uppercase text-white font-mono tracking-wider">
                  Top Species Abundance &amp; Occurrences
                </h4>
              </div>

              <div className="space-y-2.5 text-xs font-sans">
                {data.fisheries_biodiversity?.top_species?.slice(0, 7).map((sp, i) => {
                  const maxCount = Math.max(...data.fisheries_biodiversity.top_species.map((s) => s.count), 1);
                  const pct = ((sp.count / maxCount) * 100).toFixed(0);
                  return (
                    <div key={i} className="space-y-1">
                      <div className="flex justify-between text-[11px]">
                        <span className="italic font-medium text-white">{sp.species}</span>
                        <span className="font-mono text-cyan-400 font-bold">{sp.count} records</span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-slate-950 overflow-hidden border border-slate-800">
                        <div className="h-full bg-cyan-500 rounded-full" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Geographic Sampling Localities */}
            <div className="p-5 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-4">
              <div className="flex items-center space-x-2 border-b border-slate-800 pb-2">
                <MapPin className="w-4 h-4 text-emerald-400" />
                <h4 className="text-xs font-bold uppercase text-white font-mono tracking-wider">
                  Top Specimen Collection Localities
                </h4>
              </div>

              <div className="space-y-2.5 text-xs font-sans">
                {data.fisheries_biodiversity?.top_localities?.slice(0, 7).map((loc, i) => {
                  const maxCount = Math.max(...data.fisheries_biodiversity.top_localities.map((l) => l.count), 1);
                  const pct = ((loc.count / maxCount) * 100).toFixed(0);
                  return (
                    <div key={i} className="space-y-1">
                      <div className="flex justify-between text-[11px]">
                        <span className="font-medium text-white truncate max-w-[260px]">{loc.locality}</span>
                        <span className="font-mono text-emerald-400 font-bold">{loc.count} observations</span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-slate-950 overflow-hidden border border-slate-800">
                        <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Spatial-Temporal Integration Quick Query Section */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 shadow-lg space-y-4">
            <div className="border-b border-slate-800 pb-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-white font-mono uppercase tracking-wider">
                  Cross-Domain Spatial &amp; Temporal Environmental Linkage
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Associates biological species observations with relevant physical/chemical ocean measurements.
                </p>
              </div>
              <form onSubmit={handleQueryIntegrated} className="flex items-center space-x-2">
                <input
                  type="text"
                  value={integratedSpecies}
                  onChange={(e) => setIntegratedSpecies(e.target.value)}
                  placeholder="Filter species (e.g. Thunnus, Ostichthys)..."
                  className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono w-60"
                />
                <button
                  type="submit"
                  disabled={isQueryingIntegrated}
                  className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs font-mono transition-all"
                >
                  {isQueryingIntegrated ? 'Querying...' : 'Query Links'}
                </button>
              </form>
            </div>

            {integratedResults && (
              <div className="overflow-x-auto border border-slate-800 rounded-xl">
                <table className="w-full text-left text-xs text-slate-300">
                  <thead className="bg-slate-950 text-[10px] font-mono uppercase text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2.5 px-3">Species Name</th>
                      <th className="py-2.5 px-3">Domain</th>
                      <th className="py-2.5 px-3">Coordinates</th>
                      <th className="py-2.5 px-3">Matched Ocean Station</th>
                      <th className="py-2.5 px-3">Distance</th>
                      <th className="py-2.5 px-3">Temperature</th>
                      <th className="py-2.5 px-3">Salinity</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                    {integratedResults.results?.map((row) => (
                      <tr key={row.observation_id} className="hover:bg-slate-850/50">
                        <td className="py-2 px-3 text-white italic font-sans font-medium">{row.species_name}</td>
                        <td className="py-2 px-3 uppercase text-[10px] text-cyan-400">{row.domain}</td>
                        <td className="py-2 px-3 text-slate-400">{row.latitude ? `${row.latitude.toFixed(3)}°, ${row.longitude?.toFixed(3)}°` : 'N/A'}</td>
                        <td className="py-2 px-3 text-teal-300 font-semibold">{row.environmental_measurements?.station_id || 'Corridor Matched'}</td>
                        <td className="py-2 px-3 text-slate-300">{row.environmental_measurements?.distance_km ? `${row.environmental_measurements.distance_km} km` : 'N/A'}</td>
                        <td className="py-2 px-3 text-cyan-300 font-bold">{row.environmental_measurements?.temperature_c ? `${row.environmental_measurements.temperature_c}°C` : 'N/A'}</td>
                        <td className="py-2 px-3 text-blue-300">{row.environmental_measurements?.salinity ? `${row.environmental_measurements.salinity} PSU` : 'N/A'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
