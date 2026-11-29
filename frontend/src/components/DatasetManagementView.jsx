import React, { useEffect, useState, useRef } from 'react';
import { 
  Database, 
  Upload, 
  Download, 
  FileText, 
  RefreshCw, 
  CheckCircle2, 
  AlertCircle, 
  Eye, 
  X, 
  Waves, 
  Fish, 
  Clock, 
  ArrowDownToLine,
  FileSpreadsheet
} from 'lucide-react';
import { api } from '../services/api';
import Badge from './common/Badge';

export default function DatasetManagementView({ initialOpenUpload = false, onUploadModalOpened }) {
  const [datasets, setDatasets] = useState([]);
  const [totalDatasets, setTotalDatasets] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  // Upload Modal State
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadName, setUploadName] = useState('');
  const [uploadSource, setUploadSource] = useState('');
  const [uploadType, setUploadType] = useState('biodiversity');
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState(null);
  const [uploadSuccess, setUploadSuccess] = useState(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (initialOpenUpload) {
      setIsUploadModalOpen(true);
      if (onUploadModalOpened) {
        onUploadModalOpened();
      }
    }
  }, [initialOpenUpload, onUploadModalOpened]);

  // Observations Inspection Modal State
  const [selectedDataset, setSelectedDataset] = useState(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);
  const [observations, setObservations] = useState([]);
  const [obsTotal, setObsTotal] = useState(0);
  const [obsPage, setObsPage] = useState(1);
  const [isLoadingObs, setIsLoadingObs] = useState(false);

  // Export State
  const [exportingId, setExportingId] = useState(null);

  const loadDatasets = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await api.listDatasets({ page: 1, pageSize: 50 });
      setDatasets(res?.items || []);
      setTotalDatasets(res?.total ?? (res?.items?.length || 0));
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Failed to retrieve datasets.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadDatasets();
  }, []);

  const handleOpenUpload = () => {
    setUploadFile(null);
    setUploadName('');
    setUploadSource('');
    setUploadType('biodiversity');
    setUploadProgress(0);
    setUploadError(null);
    setUploadSuccess(null);
    setIsUploadModalOpen(true);
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      setUploadFile(file);
      if (!uploadName) {
        // Automatically default name to file basename
        const cleanName = file.name.replace(/\.[^/.]+$/, '').replace(/[_-]/g, ' ');
        setUploadName(cleanName);
      }
    }
  };

  const handleConfirmUpload = async (e) => {
    e.preventDefault();
    if (!uploadFile) {
      setUploadError('Please select a CSV or Excel file to upload.');
      return;
    }

    setIsUploading(true);
    setUploadProgress(0);
    setUploadError(null);
    setUploadSuccess(null);

    try {
      const res = await api.uploadDataset({
        file: uploadFile,
        datasetName: uploadName.trim() || undefined,
        source: uploadSource.trim() || undefined,
        dataType: uploadType,
        onProgress: (p) => setUploadProgress(p),
      });

      setUploadSuccess(`Dataset "${res.dataset_name || uploadName}" successfully processed and ingested!`);
      setTimeout(() => {
        setIsUploadModalOpen(false);
        loadDatasets();
      }, 1500);
    } catch (err) {
      setUploadError(err.response?.data?.detail || err.message || 'Dataset upload failed.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleExportCsv = async (dataset) => {
    setExportingId(dataset.id);
    try {
      const cleanName = (dataset.dataset_name || `dataset_${dataset.id}`).replace(/[^\w-]/g, '_');
      await api.exportDatasetCsv(dataset.id, `${cleanName}_standardized.csv`);
    } catch (err) {
      alert('Failed to export dataset: ' + (err.response?.data?.detail || err.message));
    } finally {
      setExportingId(null);
    }
  };

  const handleViewObservations = async (dataset, page = 1) => {
    setSelectedDataset(dataset);
    setIsDetailModalOpen(true);
    setIsLoadingObs(true);
    setObsPage(page);

    try {
      const res = await api.getDatasetObservations(dataset.id, { page, pageSize: 20 });
      setObservations(res?.items || []);
      setObsTotal(res?.total || 0);
    } catch (err) {
      console.error('Failed to load observations:', err);
      setObservations([]);
      setObsTotal(0);
    } finally {
      setIsLoadingObs(false);
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      {/* Top Action Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-slate-800/80 gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white font-mono">
            Dataset Management
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Upload, inspect, standardize, and export marine oceanographic and biodiversity survey files.
          </p>
        </div>

        <div className="flex items-center space-x-2.5 self-start sm:self-auto">
          <button
            onClick={loadDatasets}
            disabled={isLoading}
            className="p-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 text-xs transition-colors"
            title="Refresh datasets"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin text-cyan-400' : ''}`} />
          </button>

          <button
            onClick={handleOpenUpload}
            className="inline-flex items-center space-x-2 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs tracking-wider uppercase font-mono shadow-md shadow-cyan-500/20 transition-all"
          >
            <Upload className="w-4 h-4" />
            <span>Upload Dataset</span>
          </button>
        </div>
      </div>

      {/* Main Datasets Content: Empty State vs Data Table */}
      {isLoading ? (
        <div className="py-24 text-center">
          <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin mx-auto mb-3" />
          <p className="text-xs text-slate-400 font-mono">Loading dataset registry...</p>
        </div>
      ) : datasets.length === 0 ? (
        /* Mandatory Empty State */
        <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-12 text-center max-w-xl mx-auto shadow-xl">
          <div className="w-14 h-14 rounded-2xl bg-cyan-950/60 border border-cyan-800/80 flex items-center justify-center mx-auto mb-4 text-cyan-400 shadow-inner shadow-cyan-500/10">
            <Database className="w-7 h-7" />
          </div>
          <h3 className="text-base font-bold text-white font-mono">
            No datasets uploaded yet.
          </h3>
          <p className="text-xs text-slate-400 mt-2 max-w-sm mx-auto leading-relaxed">
            Upload your first marine dataset to get started. Supports CSV and Excel (.csv, .xlsx) files with automatic schema standardization.
          </p>
          <button
            onClick={handleOpenUpload}
            className="mt-6 inline-flex items-center space-x-2 px-5 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs tracking-wider uppercase font-mono shadow-lg shadow-cyan-500/20 transition-all"
          >
            <Upload className="w-4 h-4" />
            <span>Upload First Dataset</span>
          </button>
        </div>
      ) : (
        /* Datasets Registry Table */
        <div className="bg-slate-900/90 border border-slate-800 rounded-xl overflow-hidden shadow-md">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-300">
              <thead className="bg-slate-950/90 border-b border-slate-800 text-[11px] font-mono uppercase text-slate-400 tracking-wider">
                <tr>
                  <th className="py-3 px-4">Dataset Name</th>
                  <th className="py-3 px-4">Source / Survey</th>
                  <th className="py-3 px-4">Data Domain</th>
                  <th className="py-3 px-4 text-right">Records</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-sans">
                {datasets.map((dataset) => {
                  const isOcean = (dataset.data_type || '').toLowerCase().includes('ocean');
                  return (
                    <tr key={dataset.id} className="hover:bg-slate-800/40 transition-colors">
                      <td className="py-3.5 px-4 font-medium text-white flex items-center space-x-2.5">
                        <div className={`p-1.5 rounded-lg border ${
                          isOcean 
                            ? 'bg-cyan-950/80 text-cyan-400 border-cyan-800/80' 
                            : 'bg-emerald-950/80 text-emerald-400 border-emerald-800/80'
                        }`}>
                          {isOcean ? <Waves className="w-3.5 h-3.5" /> : <Fish className="w-3.5 h-3.5" />}
                        </div>
                        <div>
                          <div className="font-semibold">{dataset.dataset_name}</div>
                          <div className="text-[10px] text-slate-500 font-mono">
                            {dataset.file_name} ({dataset.column_count} cols)
                          </div>
                        </div>
                      </td>
                      <td className="py-3.5 px-4 text-slate-300 font-mono text-[11px]">
                        {dataset.source || 'General Survey'}
                      </td>
                      <td className="py-3.5 px-4">
                        <Badge variant={isOcean ? 'cyan' : 'emerald'} size="xs">
                          {dataset.data_type || 'biodiversity'}
                        </Badge>
                      </td>
                      <td className="py-3.5 px-4 text-right font-mono font-bold text-slate-200">
                        {Number(dataset.row_count || 0).toLocaleString()}
                      </td>
                      <td className="py-3.5 px-4">
                        <Badge variant="success" size="xs">
                          {dataset.processing_status || 'COMPLETED'}
                        </Badge>
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <div className="inline-flex items-center space-x-1.5">
                          <button
                            onClick={() => handleViewObservations(dataset, 1)}
                            className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs transition-colors"
                            title="Inspect Observations"
                          >
                            <Eye className="w-3.5 h-3.5 text-cyan-400" />
                            <span>Details</span>
                          </button>

                          <button
                            onClick={() => handleExportCsv(dataset)}
                            disabled={exportingId === dataset.id}
                            className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-cyan-950/60 text-slate-200 hover:text-cyan-300 border border-slate-700 hover:border-cyan-800 text-xs transition-colors"
                            title="Download Standardized CSV (RFC-4180)"
                          >
                            <ArrowDownToLine className={`w-3.5 h-3.5 ${exportingId === dataset.id ? 'animate-bounce text-cyan-400' : 'text-slate-400'}`} />
                            <span>{exportingId === dataset.id ? 'Exporting...' : 'Export CSV'}</span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Manual Upload Modal */}
      {isUploadModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-lg bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 relative animate-fadeIn">
            <button
              onClick={() => setIsUploadModalOpen(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center space-x-3 mb-5">
              <div className="p-2 rounded-xl bg-cyan-950 text-cyan-400 border border-cyan-800/80">
                <Upload className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white font-mono">
                  Upload Marine Dataset
                </h3>
                <p className="text-xs text-slate-400">
                  Select a CSV or Excel file to process and standardize.
                </p>
              </div>
            </div>

            {uploadError && (
              <div className="mb-4 p-3 rounded-xl bg-red-950/40 border border-red-800/80 text-red-300 text-xs flex items-start space-x-2">
                <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                <span>{uploadError}</span>
              </div>
            )}

            {uploadSuccess && (
              <div className="mb-4 p-3 rounded-xl bg-emerald-950/40 border border-emerald-800/80 text-emerald-300 text-xs flex items-start space-x-2">
                <CheckCircle2 className="w-4 h-4 flex-shrink-0 mt-0.5" />
                <span>{uploadSuccess}</span>
              </div>
            )}

            <form onSubmit={handleConfirmUpload} className="space-y-4">
              {/* File Selection Box */}
              <div>
                <label className="block text-xs font-mono uppercase tracking-wider text-slate-300 mb-1.5">
                  Dataset File (.csv, .xlsx)
                </label>
                <div
                  onClick={() => fileInputRef.current?.click()}
                  className="border-2 border-dashed border-slate-700 hover:border-cyan-500/60 rounded-xl p-5 text-center cursor-pointer bg-slate-950/50 hover:bg-slate-950/80 transition-all"
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".csv, .xlsx, .xls"
                    onChange={handleFileChange}
                    className="hidden"
                  />
                  {uploadFile ? (
                    <div className="flex items-center justify-center space-x-2 text-cyan-400 font-mono text-xs">
                      <FileSpreadsheet className="w-4 h-4" />
                      <span className="font-semibold">{uploadFile.name}</span>
                      <span className="text-slate-500">({(uploadFile.size / 1024).toFixed(1)} KB)</span>
                    </div>
                  ) : (
                    <div className="space-y-1">
                      <Upload className="w-6 h-6 text-slate-500 mx-auto mb-1" />
                      <div className="text-xs text-slate-300 font-medium">Click to browse file</div>
                      <div className="text-[10px] text-slate-500 font-mono">Supports CSV and Microsoft Excel</div>
                    </div>
                  )}
                </div>
              </div>

              {/* Dataset Name */}
              <div>
                <label className="block text-xs font-mono uppercase tracking-wider text-slate-300 mb-1.5">
                  Dataset Name
                </label>
                <input
                  type="text"
                  value={uploadName}
                  onChange={(e) => setUploadName(e.target.value)}
                  placeholder="e.g. Western Indian Ocean Specimen Survey"
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500"
                />
              </div>

              {/* Source / Agency */}
              <div>
                <label className="block text-xs font-mono uppercase tracking-wider text-slate-300 mb-1.5">
                  Source / Survey Agency
                </label>
                <input
                  type="text"
                  value={uploadSource}
                  onChange={(e) => setUploadSource(e.target.value)}
                  placeholder="e.g. NBFGR / CMFRI / CalCOFI"
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono"
                />
              </div>

              {/* Data Type */}
              <div>
                <label className="block text-xs font-mono uppercase tracking-wider text-slate-300 mb-1.5">
                  Data Domain Profile
                </label>
                <select
                  value={uploadType}
                  onChange={(e) => setUploadType(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3.5 py-2 text-xs text-white focus:outline-none focus:border-cyan-500 font-mono"
                >
                  <option value="biodiversity">Biodiversity Specimen Occurrences (Darwin Core)</option>
                  <option value="oceanographic">Oceanographic Hydrography (CTD / Bottle Casts)</option>
                  <option value="fisheries">Fisheries Catch &amp; Biomass Records</option>
                  <option value="molecular">Molecular Barcoding Sequences (eDNA / GenBank)</option>
                </select>
              </div>

              {/* Progress Bar */}
              {isUploading && (
                <div className="space-y-1">
                  <div className="flex justify-between text-[11px] font-mono text-cyan-300">
                    <span>Uploading &amp; Standardizing...</span>
                    <span>{uploadProgress}%</span>
                  </div>
                  <div className="w-full bg-slate-800 rounded-full h-1.5 overflow-hidden">
                    <div className="bg-cyan-500 h-full rounded-full transition-all duration-200" style={{ width: `${uploadProgress}%` }} />
                  </div>
                </div>
              )}

              {/* Actions */}
              <div className="flex items-center justify-end space-x-2 pt-3 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsUploadModalOpen(false)}
                  disabled={isUploading}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isUploading || !uploadFile}
                  className="inline-flex items-center space-x-1.5 px-5 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 text-slate-950 font-bold text-xs uppercase font-mono tracking-wider shadow-md shadow-cyan-500/20 transition-all"
                >
                  <Upload className="w-3.5 h-3.5" />
                  <span>{isUploading ? 'Ingesting...' : 'Confirm Upload'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Observations Inspection Modal */}
      {isDetailModalOpen && selectedDataset && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-4xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 relative max-h-[85vh] flex flex-col animate-fadeIn">
            <button
              onClick={() => setIsDetailModalOpen(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div>
                <h3 className="text-base font-bold text-white font-mono flex items-center space-x-2">
                  <span>{selectedDataset.dataset_name}</span>
                  <Badge variant="cyan" size="xs">{selectedDataset.data_type}</Badge>
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  File: {selectedDataset.file_name} &bull; Total Ingested Records: {selectedDataset.row_count?.toLocaleString()}
                </p>
              </div>

              <button
                onClick={() => handleExportCsv(selectedDataset)}
                disabled={exportingId === selectedDataset.id}
                className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-cyan-950 text-xs text-slate-200 hover:text-cyan-300 border border-slate-700 transition-colors mr-8"
              >
                <ArrowDownToLine className="w-3.5 h-3.5" />
                <span>Export CSV</span>
              </button>
            </div>

            {/* Observations Table */}
            <div className="flex-1 overflow-y-auto mt-4 border border-slate-800 rounded-xl">
              {isLoadingObs ? (
                <div className="py-16 text-center text-xs text-slate-400 font-mono">
                  <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2 text-cyan-400" />
                  Loading observations...
                </div>
              ) : observations.length === 0 ? (
                <div className="py-16 text-center text-xs text-slate-500">
                  No observation records found for this dataset.
                </div>
              ) : (
                <table className="w-full text-left text-xs text-slate-300">
                  <thead className="bg-slate-950 text-[10px] font-mono uppercase text-slate-400 sticky top-0 border-b border-slate-800">
                    <tr>
                      <th className="py-2.5 px-3">ID</th>
                      <th className="py-2.5 px-3">Taxon / Station</th>
                      <th className="py-2.5 px-3">Coordinates / Depth</th>
                      <th className="py-2.5 px-3">Key Parameters</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                    {observations.map((obs) => (
                      <tr key={obs.id} className="hover:bg-slate-850">
                        <td className="py-2.5 px-3 text-slate-500">#{obs.id}</td>
                        <td className="py-2.5 px-3 font-semibold text-white">
                          {obs.scientific_name || obs.station || 'Observation'}
                        </td>
                        <td className="py-2.5 px-3 text-slate-300">
                          {obs.depth_m !== null && obs.depth_m !== undefined ? `Depth: ${obs.depth_m}m` : ''}
                          {obs.latitude ? ` (${obs.latitude}°N)` : ''}
                        </td>
                        <td className="py-2.5 px-3 text-slate-400">
                          {obs.temperature_c !== null && obs.temperature_c !== undefined && `Temp: ${obs.temperature_c}°C `}
                          {obs.salinity !== null && obs.salinity !== undefined && `Sal: ${obs.salinity} `}
                          {obs.locality && `Loc: ${obs.locality}`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            {/* Pagination Controls */}
            {obsTotal > 20 && (
              <div className="pt-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
                <span>Total: {obsTotal} records</span>
                <div className="flex space-x-2">
                  <button
                    disabled={obsPage <= 1 || isLoadingObs}
                    onClick={() => handleViewObservations(selectedDataset, obsPage - 1)}
                    className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-white"
                  >
                    Previous
                  </button>
                  <span className="py-1 px-2 font-mono text-cyan-300">Page {obsPage}</span>
                  <button
                    disabled={obsPage * 20 >= obsTotal || isLoadingObs}
                    onClick={() => handleViewObservations(selectedDataset, obsPage + 1)}
                    className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-white"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
