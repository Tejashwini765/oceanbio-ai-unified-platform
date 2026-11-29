import React, { useState } from 'react';
import { 
  Search, 
  Fish, 
  MapPin, 
  Database, 
  ExternalLink, 
  RefreshCw, 
  X, 
  AlertCircle,
  ShieldCheck,
  BookOpen,
  ChevronLeft,
  ChevronRight
} from 'lucide-react';
import { api } from '../services/api';
import Badge from './common/Badge';

export default function UnifiedSearchView() {
  const [searchQuery, setSearchQuery] = useState('');
  const [results, setResults] = useState(null);
  const [isSearching, setIsSearching] = useState(false);
  const [error, setError] = useState(null);
  const [activeTab, setActiveTab] = useState('all'); // 'all', 'canonical', 'taxonomy', 'observations'

  // Canonical Entity Inspection Modal
  const [selectedEntity, setSelectedEntity] = useState(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isLoadingEntity, setIsLoadingEntity] = useState(false);

  const executeSearch = async (query, page = 1) => {
    const cleanQuery = query.trim();
    if (!cleanQuery) return;

    setIsSearching(true);
    setError(null);
    try {
      const data = await api.unifiedSearch(cleanQuery, { page, pageSize: 20 });
      setResults(data);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Search execution failed');
      setResults(null);
    } finally {
      setIsSearching(false);
    }
  };

  const handleSearch = (e) => {
    if (e) e.preventDefault();
    executeSearch(searchQuery, 1);
  };

  const handleClear = () => {
    setSearchQuery('');
    setResults(null);
    setError(null);
  };

  const handlePageChange = (newPage) => {
    if (!results || newPage < 1 || newPage > results.total_pages) return;
    executeSearch(searchQuery, newPage);
  };

  const handleInspectEntity = async (entityId) => {
    setIsLoadingEntity(true);
    setIsModalOpen(true);
    try {
      const data = await api.getEntity(entityId);
      setSelectedEntity(data);
    } catch (err) {
      console.error('Failed to load canonical entity details:', err);
    } finally {
      setIsLoadingEntity(false);
    }
  };

  // Derive categories from backend response structure: { query, total, page, page_size, total_pages, results }
  const rawResults = results?.results || [];
  const canonicalEntities = rawResults.filter((r) => r.entity_id != null);
  const taxonomyReferences = rawResults.filter((r) => r.entity_type === 'taxonomy_reference');
  const observations = rawResults.filter((r) => r.entity_id == null && r.entity_type !== 'taxonomy_reference');

  const filteredResults = activeTab === 'canonical' 
    ? canonicalEntities 
    : activeTab === 'taxonomy' 
    ? taxonomyReferences 
    : activeTab === 'observations' 
    ? observations 
    : rawResults;

  const hasAnyResults = rawResults.length > 0;

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      {/* Search Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-slate-800/80 gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white font-mono">
            Unified Marine Search
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Query canonical marine entities, WoRMS taxonomy references, and specimen observations across the unified database.
          </p>
        </div>
      </div>

      {/* Main Search Input Form */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-sm space-y-3">
        <form onSubmit={handleSearch} className="flex gap-2">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search scientific species name (e.g. Epinephelus, Gadus morhua), WoRMS AphiaID (e.g. 126487), or collection locality..."
              className="w-full bg-slate-950 border border-slate-700 rounded-xl pl-10 pr-10 py-3 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-sans"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={handleClear}
                className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          <button
            type="submit"
            disabled={isSearching || !searchQuery.trim()}
            className="inline-flex items-center space-x-2 px-6 py-3 rounded-xl bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 text-slate-950 font-bold text-xs uppercase font-mono tracking-wider shadow-md shadow-cyan-500/20 transition-all flex-shrink-0"
          >
            {isSearching ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
            <span>Search</span>
          </button>
        </form>

        {/* Quick Suggestion Pills */}
        <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] text-slate-400">
          <span className="font-mono text-slate-500">Quick queries:</span>
          {['Ostichthys', 'Paratriacanthodes', 'Acanthocepola', '218873', 'Epinephelus', 'Gadus morhua', '126487', 'Kochi'].map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => {
                setSearchQuery(q);
                executeSearch(q, 1);
              }}
              className="px-2 py-0.5 rounded-md bg-slate-800 hover:bg-slate-750 text-cyan-300 border border-slate-700/60 font-mono transition-colors"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Error Message */}
      {error && (
        <div className="p-4 rounded-xl bg-red-950/40 border border-red-800/80 text-red-300 text-xs flex items-start space-x-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Results Display or Empty State */}
      {results === null ? (
        /* Mandatory Initial Empty State */
        <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-12 text-center max-w-xl mx-auto shadow-xl">
          <div className="w-14 h-14 rounded-2xl bg-cyan-950/60 border border-cyan-800/80 flex items-center justify-center mx-auto mb-4 text-cyan-400">
            <Search className="w-7 h-7" />
          </div>
          <h3 className="text-base font-bold text-white font-mono">
            Unified Marine Database Search
          </h3>
          <p className="text-xs text-slate-400 mt-2 max-w-sm mx-auto leading-relaxed">
            Enter a species name, taxonomic identification code (AphiaID), or collection locality above to query harmonized records.
          </p>
        </div>
      ) : !hasAnyResults ? (
        /* Zero matches for specific search query */
        <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-10 text-center max-w-md mx-auto">
          <div className="w-10 h-10 rounded-xl bg-slate-800 flex items-center justify-center mx-auto mb-3 text-slate-500">
            <Search className="w-5 h-5" />
          </div>
          <h4 className="text-sm font-semibold text-slate-300 font-mono">
            No records found
          </h4>
          <p className="text-xs text-slate-500 mt-1">
            No matching entities, taxonomy references, or observations found for "{searchQuery}". Try another species name or taxon ID.
          </p>
        </div>
      ) : (
        /* Search Results Content */
        <div className="space-y-6">
          {/* Header Summary & Category Tabs */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <span className="text-xs text-slate-400">
                Found <strong className="text-white font-mono">{results.total}</strong> results for{' '}
                <span className="text-cyan-400 font-mono">"{results.query}"</span>
              </span>
              <span className="text-xs text-slate-600">&bull;</span>
              <span className="text-xs text-slate-400 font-mono">
                Page {results.page} of {results.total_pages}
              </span>
            </div>

            {/* Filter Tabs */}
            <div className="flex flex-wrap gap-1.5">
              <button
                onClick={() => setActiveTab('all')}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium font-mono transition-colors ${
                  activeTab === 'all'
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                    : 'bg-slate-850 hover:bg-slate-800 text-slate-400 border border-slate-800'
                }`}
              >
                All ({rawResults.length})
              </button>
              <button
                onClick={() => setActiveTab('canonical')}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium font-mono transition-colors ${
                  activeTab === 'canonical'
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                    : 'bg-slate-850 hover:bg-slate-800 text-slate-400 border border-slate-800'
                }`}
              >
                Canonical ({canonicalEntities.length})
              </button>
              <button
                onClick={() => setActiveTab('taxonomy')}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium font-mono transition-colors ${
                  activeTab === 'taxonomy'
                    ? 'bg-blue-500/20 text-blue-300 border border-blue-500/40'
                    : 'bg-slate-850 hover:bg-slate-800 text-slate-400 border border-slate-800'
                }`}
              >
                Taxonomy Ref ({taxonomyReferences.length})
              </button>
              <button
                onClick={() => setActiveTab('observations')}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium font-mono transition-colors ${
                  activeTab === 'observations'
                    ? 'bg-teal-500/20 text-teal-300 border border-teal-500/40'
                    : 'bg-slate-850 hover:bg-slate-800 text-slate-400 border border-slate-800'
                }`}
              >
                Observations ({observations.length})
              </button>
            </div>
          </div>

          {/* Results Grid / List */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filteredResults.map((item, idx) => {
              const isCanonical = item.entity_id != null;
              const isTaxRef = item.entity_type === 'taxonomy_reference';
              const isObs = !isCanonical && !isTaxRef;

              return (
                <div
                  key={`${item.entity_id || item.taxon_id || 'item'}_${idx}`}
                  className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 hover:border-slate-700 transition-all flex flex-col justify-between space-y-3"
                >
                  <div>
                    {/* Item Type Badge and Meta */}
                    <div className="flex items-center justify-between">
                      {isCanonical ? (
                        <Badge variant="cyan" size="xs">Canonical Marine Taxon</Badge>
                      ) : isTaxRef ? (
                        <Badge variant="blue" size="xs">WoRMS Taxonomy Reference</Badge>
                      ) : (
                        <Badge variant="teal" size="xs">Specimen Observation</Badge>
                      )}

                      {item.entity_id ? (
                        <span className="text-[10px] font-mono text-cyan-400/80">Entity #{item.entity_id}</span>
                      ) : item.taxon_id ? (
                        <span className="text-[10px] font-mono text-slate-500">AphiaID {item.taxon_id}</span>
                      ) : null}
                    </div>

                    {/* Primary Name */}
                    <h4 className="text-base font-bold text-white italic mt-2">
                      {item.canonical_name || item.species_name || 'Unresolved Taxon'}
                    </h4>

                    {/* Metadata attributes */}
                    <div className="mt-2 space-y-1 text-xs text-slate-400 font-mono">
                      {item.species_name && item.species_name !== item.canonical_name && (
                        <div className="text-[11px] text-slate-400">
                          Source name: <span className="text-slate-300 italic">{item.species_name}</span>
                        </div>
                      )}

                      {item.taxon_id && (
                        <div className="text-[11px] text-slate-400">
                          AphiaID: <span className="text-cyan-300">{item.taxon_id}</span>
                        </div>
                      )}

                      {item.source_name && (
                        <div className="text-[11px] text-slate-400 truncate">
                          Source: <span className="text-slate-300 font-sans">{item.source_name}</span>
                        </div>
                      )}

                      {item.locality && (
                        <div className="text-[11px] text-slate-400 flex items-center space-x-1 pt-0.5">
                          <MapPin className="w-3 h-3 text-emerald-400 flex-shrink-0" />
                          <span className="text-slate-300 font-sans truncate">{item.locality}</span>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Actions footer */}
                  <div className="pt-2 border-t border-slate-800 flex items-center justify-between">
                    <span className="text-[11px] text-slate-500">
                      {isCanonical ? 'Canonical Entity' : isTaxRef ? 'Reference Catalog' : 'Harmonized Record'}
                    </span>

                    {item.entity_id ? (
                      <button
                        onClick={() => handleInspectEntity(item.entity_id)}
                        className="inline-flex items-center space-x-1 text-xs text-cyan-400 hover:text-cyan-300 font-medium transition-colors"
                      >
                        <span>View Details</span>
                        <ExternalLink className="w-3 h-3" />
                      </button>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Pagination Controls */}
          {results.total_pages > 1 && (
            <div className="pt-4 border-t border-slate-800 flex items-center justify-between">
              <span className="text-xs text-slate-400 font-mono">
                Showing page {results.page} of {results.total_pages} ({results.total} total)
              </span>

              <div className="flex items-center space-x-2">
                <button
                  onClick={() => handlePageChange(results.page - 1)}
                  disabled={results.page <= 1 || isSearching}
                  className="inline-flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:bg-slate-850 disabled:opacity-40 text-xs text-slate-300 font-medium transition-colors"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Previous</span>
                </button>

                <button
                  onClick={() => handlePageChange(results.page + 1)}
                  disabled={results.page >= results.total_pages || isSearching}
                  className="inline-flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:bg-slate-850 disabled:opacity-40 text-xs text-slate-300 font-medium transition-colors"
                >
                  <span>Next</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Entity Inspection Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 relative max-h-[80vh] flex flex-col animate-fadeIn">
            <button
              onClick={() => setIsModalOpen(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>

            {isLoadingEntity ? (
              <div className="py-16 text-center text-xs text-slate-400 font-mono">
                <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2 text-cyan-400" />
                Loading canonical entity records...
              </div>
            ) : selectedEntity ? (
              <div className="space-y-4">
                <div className="pb-3 border-b border-slate-800">
                  <div className="flex items-center space-x-2">
                    <Badge variant="cyan" size="xs">Canonical Marine Taxon</Badge>
                    <span className="text-[10px] font-mono text-slate-500">ID #{selectedEntity.id}</span>
                  </div>
                  <h3 className="text-xl font-bold text-white italic mt-1 font-mono">
                    {selectedEntity.canonical_name}
                  </h3>
                  <div className="flex flex-wrap gap-3 text-xs text-slate-400 font-mono mt-1">
                    {selectedEntity.taxon_id && <span>AphiaID: {selectedEntity.taxon_id}</span>}
                    {selectedEntity.source_name && <span>Authority: {selectedEntity.source_name}</span>}
                    {selectedEntity.entity_type && <span>Rank: {selectedEntity.entity_type}</span>}
                  </div>
                </div>

                <div>
                  <h4 className="text-xs font-semibold uppercase text-slate-400 font-mono tracking-wider mb-2">
                    Linked Specimen Occurrences ({selectedEntity.linked_observations_count || selectedEntity.observations?.items?.length || 0})
                  </h4>
                  <div className="max-h-60 overflow-y-auto border border-slate-800 rounded-xl">
                    <table className="w-full text-left text-xs text-slate-300">
                      <thead className="bg-slate-950 text-[10px] font-mono uppercase text-slate-400 sticky top-0 border-b border-slate-800">
                        <tr>
                          <th className="py-2 px-3">Occurrence ID / ID</th>
                          <th className="py-2 px-3">Scientific Name</th>
                          <th className="py-2 px-3">Locality</th>
                          <th className="py-2 px-3">Depth</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
                        {selectedEntity.observations?.items && selectedEntity.observations.items.length > 0 ? (
                          selectedEntity.observations.items.map((obs) => (
                            <tr key={obs.id} className="hover:bg-slate-850">
                              <td className="py-2 px-3 text-cyan-300">
                                {obs.occurrence_id || `#${obs.id}`}
                              </td>
                              <td className="py-2 px-3 text-white italic font-sans">
                                {obs.scientific_name || selectedEntity.canonical_name}
                              </td>
                              <td className="py-2 px-3 text-slate-300 font-sans">
                                {obs.locality || 'Coastal / Oceanic Waters'}
                              </td>
                              <td className="py-2 px-3 text-slate-400">
                                {obs.depth_m !== null && obs.depth_m !== undefined ? `${obs.depth_m}m` : 'N/A'}
                              </td>
                            </tr>
                          ))
                        ) : (
                          <tr>
                            <td colSpan={4} className="py-6 text-center text-slate-500">
                              No specimen occurrences linked.
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() => setIsModalOpen(false)}
                    className="px-4 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs transition-colors"
                  >
                    Close
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
