import React, { useEffect, useState } from 'react';
import { 
  Database, 
  Layers, 
  GitMerge, 
  CheckCircle2, 
  AlertTriangle, 
  ArrowRight, 
  Upload,
  RefreshCw,
  Info,
  ShieldCheck,
  Activity
} from 'lucide-react';
import { api } from '../services/api';
import Badge from './common/Badge';

export default function DashboardView({ onNavigate }) {
  const [data, setData] = useState({
    total_datasets: 0,
    total_source_observations: 0,
    total_biodiversity_observations: 0,
    total_oceanographic_observations: 0,
    total_unique_canonical_marine_entities: 0,
    total_entity_matches: 0,
    confirmed_matches: 0,
    likely_different_pairs: 0,
    matches_requiring_taxonomy_verification: 0,
    unlinked_biodiversity_observations: 0,
    data_quality_statistics: {
      biodiversity_linkage_rate_pct: 0,
      taxonomy_reference_records: 0,
      unique_aphia_ids: 0,
      taxonomic_coverage_pct: 0,
      entities_with_aphia_id: 0,
    },
    isLoading: true,
    error: null,
  });

  const loadDashboardData = async () => {
    setData((prev) => ({ ...prev, isLoading: true, error: null }));
    try {
      const summary = await api.getAnalyticsSummary();
      setData({
        ...summary,
        isLoading: false,
        error: null,
      });
    } catch (err) {
      setData((prev) => ({
        ...prev,
        isLoading: false,
        error: err.response?.data?.detail || err.message || 'Failed to load platform statistics',
      }));
    }
  };

  useEffect(() => {
    loadDashboardData();
  }, []);

  const totalPairs = data.total_entity_matches || 0;
  const matchPct = totalPairs > 0 ? ((data.confirmed_matches / totalPairs) * 100).toFixed(1) : 0;
  const verifyPct = totalPairs > 0 ? ((data.matches_requiring_taxonomy_verification / totalPairs) * 100).toFixed(1) : 0;
  const diffPct = totalPairs > 0 ? ((data.likely_different_pairs / totalPairs) * 100).toFixed(1) : 0;

  return (
    <div className="space-y-6 animate-fadeIn pb-10">
      {/* Platform Welcome Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-2 border-b border-slate-800/80 gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white font-mono">
            Platform Dashboard
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Verified database-wide aggregate metrics, harmonized observations, and AI entity-resolution decisions.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          {onNavigate && (
            <button
              onClick={() => onNavigate('datasets', { openUpload: true })}
              className="inline-flex items-center space-x-1.5 px-3.5 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs font-mono transition-all shadow-md shadow-cyan-500/20"
              title="Navigate to Dataset Management to upload new marine datasets"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>Upload Dataset</span>
            </button>
          )}
          <button
            onClick={loadDashboardData}
            disabled={data.isLoading}
            className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 text-xs font-medium transition-colors self-start sm:self-auto"
            title="Reload statistics from backend"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${data.isLoading ? 'animate-spin text-cyan-400' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {data.error && (
        <div className="p-3.5 rounded-xl bg-red-950/40 border border-red-800/80 text-red-300 text-xs flex items-center space-x-2">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          <span>{data.error}</span>
        </div>
      )}

      {/* Primary Research Metrics Grid (5 Core Counters) */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
        {/* Metric 1: Total Uploaded Datasets */}
        <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-[11px] font-mono uppercase tracking-wider">Datasets</span>
            <Database className="w-4 h-4 text-cyan-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-white font-mono">
              {data.isLoading ? '...' : data.total_datasets}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Registered data sources
            </div>
          </div>
        </div>

        {/* Metric 2: Total Source Records */}
        <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-[11px] font-mono uppercase tracking-wider">Total Records</span>
            <Layers className="w-4 h-4 text-teal-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-white font-mono">
              {data.isLoading ? '...' : Number(data.total_source_observations || 0).toLocaleString()}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {Number(data.total_oceanographic_observations || 0).toLocaleString()} ocean &bull; {Number(data.total_biodiversity_observations || 0).toLocaleString()} bio
            </div>
          </div>
        </div>

        {/* Metric 3: Canonical Marine Entities */}
        <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-[11px] font-mono uppercase tracking-wider">Canonical Entities</span>
            <ShieldCheck className="w-4 h-4 text-cyan-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-white font-mono">
              {data.isLoading ? '...' : data.total_unique_canonical_marine_entities}
            </div>
            <div className="text-[11px] text-cyan-400/90 mt-1">
              {data.data_quality_statistics?.taxonomic_coverage_pct || 0}% WoRMS verified
            </div>
          </div>
        </div>

        {/* Metric 4: Candidate Entity Pairs */}
        <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-[11px] font-mono uppercase tracking-wider">Match Pairs</span>
            <GitMerge className="w-4 h-4 text-blue-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-white font-mono">
              {data.isLoading ? '...' : data.total_entity_matches}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              AI evaluated pairs
            </div>
          </div>
        </div>

        {/* Metric 5: Confirmed Matches */}
        <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 shadow-sm flex flex-col justify-between col-span-2 sm:col-span-1">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-[11px] font-mono uppercase tracking-wider">Confirmed Matches</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div>
            <div className="text-2xl font-bold text-emerald-400 font-mono">
              {data.isLoading ? '...' : data.confirmed_matches}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Valid biological synonyms
            </div>
          </div>
        </div>
      </div>

      {/* Secondary Metrics / Quality Health Strip */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-slate-900/70 border border-slate-800/80 flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <Activity className="w-4 h-4" />
            </div>
            <div>
              <div className="text-xs text-slate-400 font-medium">Biodiversity Linkage Rate</div>
              <div className="text-lg font-bold font-mono text-emerald-400">
                {data.isLoading ? '...' : `${data.data_quality_statistics?.biodiversity_linkage_rate_pct || 0}%`}
              </div>
            </div>
          </div>
          <span className="text-[11px] text-slate-500 font-mono">
            {data.unlinked_biodiversity_observations} unlinked
          </span>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/70 border border-slate-800/80 flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="p-2 rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <ShieldCheck className="w-4 h-4" />
            </div>
            <div>
              <div className="text-xs text-slate-400 font-medium">Taxonomic Authority Coverage</div>
              <div className="text-lg font-bold font-mono text-cyan-400">
                {data.isLoading ? '...' : `${data.data_quality_statistics?.taxonomic_coverage_pct || 0}%`}
              </div>
            </div>
          </div>
          <span className="text-[11px] text-slate-500 font-mono">
            {data.data_quality_statistics?.entities_with_aphia_id || 0} / {data.total_unique_canonical_marine_entities || 0}
          </span>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/70 border border-slate-800/80 flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="p-2 rounded-lg bg-amber-500/10 text-amber-400 border border-amber-500/20">
              <AlertTriangle className="w-4 h-4" />
            </div>
            <div>
              <div className="text-xs text-slate-400 font-medium">Taxonomy Conflicts Flagged</div>
              <div className="text-lg font-bold font-mono text-amber-400">
                {data.isLoading ? '...' : data.matches_requiring_taxonomy_verification}
              </div>
            </div>
          </div>
          <span className="text-[11px] text-slate-500 font-mono">
            Requires verification
          </span>
        </div>
      </div>

      {/* Main Content Area: Decision Distribution & Taxonomic Reference Status */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Decision Distribution Card (2 Columns) */}
        <div className="lg:col-span-2 bg-slate-900/90 border border-slate-800 rounded-xl p-6 shadow-md flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
              <h3 className="text-sm font-bold text-white font-mono flex items-center space-x-2">
                <GitMerge className="w-4 h-4 text-cyan-400" />
                <span>Entity-Resolution Decision Distribution</span>
              </h3>
              {totalPairs > 0 && (
                <Badge variant="cyan" size="sm">{totalPairs} Evaluated</Badge>
              )}
            </div>

            {totalPairs === 0 ? (
              <div className="py-12 px-4 text-center">
                <div className="w-12 h-12 rounded-xl bg-slate-800/80 border border-slate-700/60 flex items-center justify-center mx-auto mb-3 text-slate-500">
                  <GitMerge className="w-6 h-6" />
                </div>
                <h4 className="text-sm font-semibold text-slate-300">
                  No entity-resolution decisions recorded
                </h4>
                <p className="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
                  Upload and process a marine dataset to evaluate candidate pairs using Sentence-BERT semantic similarity and RapidFuzz matching.
                </p>
                {onNavigate && (
                  <button
                    onClick={() => onNavigate('datasets')}
                    className="mt-4 inline-flex items-center space-x-1.5 px-4 py-2 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 text-xs font-medium transition-all"
                  >
                    <span>Upload Dataset in Management</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ) : (
              <div className="space-y-4 pt-2">
                <div>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span className="text-slate-300 flex items-center space-x-1.5">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                      <span>MATCH (Score &ge; 0.85 &amp; Valid Taxonomy)</span>
                    </span>
                    <span className="font-mono text-emerald-300 font-bold">
                      {data.confirmed_matches} ({matchPct}%)
                    </span>
                  </div>
                  <div className="w-full bg-slate-800 rounded-full h-2 overflow-hidden">
                    <div className="bg-emerald-500 h-full rounded-full transition-all duration-500" style={{ width: `${matchPct}%` }} />
                  </div>
                </div>

                <div>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span className="text-slate-300 flex items-center space-x-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                      <span>NEEDS TAXONOMY VERIFICATION</span>
                    </span>
                    <span className="font-mono text-amber-300 font-bold">
                      {data.matches_requiring_taxonomy_verification} ({verifyPct}%)
                    </span>
                  </div>
                  <div className="w-full bg-slate-800 rounded-full h-2 overflow-hidden">
                    <div className="bg-amber-500 h-full rounded-full transition-all duration-500" style={{ width: `${verifyPct}%` }} />
                  </div>
                </div>

                <div>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span className="text-slate-300 flex items-center space-x-1.5">
                      <Info className="w-3.5 h-3.5 text-slate-400" />
                      <span>LIKELY DIFFERENT (&lt; 0.70)</span>
                    </span>
                    <span className="font-mono text-slate-300 font-bold">
                      {data.likely_different_pairs} ({diffPct}%)
                    </span>
                  </div>
                  <div className="w-full bg-slate-800 rounded-full h-2 overflow-hidden">
                    <div className="bg-slate-600 h-full rounded-full transition-all duration-500" style={{ width: `${diffPct}%` }} />
                  </div>
                </div>
              </div>
            )}
          </div>

          {totalPairs > 0 && onNavigate && (
            <div className="pt-4 border-t border-slate-800 mt-4 flex justify-end">
              <button
                onClick={() => onNavigate('entity-resolution')}
                className="text-xs text-cyan-400 hover:text-cyan-300 flex items-center space-x-1 font-medium transition-colors"
              >
                <span>Inspect All Candidate Matches</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>

        {/* Data Quality & Taxonomic Authority Summary Panel */}
        <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-6 shadow-md flex flex-col justify-between space-y-4">
          <div>
            <h3 className="text-sm font-bold text-white font-mono pb-3 border-b border-slate-800 flex items-center space-x-2">
              <ShieldCheck className="w-4 h-4 text-cyan-400" />
              <span>Taxonomic Authority Summary</span>
            </h3>

            <div className="mt-4 space-y-3 font-mono text-xs">
              <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">WoRMS Reference Taxa</span>
                  <span className="text-cyan-300 font-bold">{Number(data.data_quality_statistics?.taxonomy_reference_records || 0).toLocaleString()}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Unique AphiaIDs</span>
                  <span className="text-teal-300 font-bold">{Number(data.data_quality_statistics?.unique_aphia_ids || 0).toLocaleString()}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Entities with AphiaID</span>
                  <span className="text-white font-bold">{data.data_quality_statistics?.entities_with_aphia_id || 0}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Taxonomic Coverage</span>
                  <span className="text-emerald-400 font-bold">{data.data_quality_statistics?.taxonomic_coverage_pct || 0}%</span>
                </div>
              </div>

              <p className="text-[11px] text-slate-400 leading-relaxed font-sans">
                Authoritative local reference dataset standardizes taxonomic reconciliation, verified against the World Register of Marine Species (WoRMS).
              </p>
            </div>
          </div>

          {onNavigate && (
            <button
              onClick={() => onNavigate('visualizations')}
              className="w-full inline-flex items-center justify-center space-x-2 px-4 py-2.5 rounded-xl bg-cyan-950 hover:bg-cyan-900 text-cyan-300 border border-cyan-800 font-bold text-xs transition-all font-mono uppercase tracking-wider"
            >
              <span>Explore GIS &amp; Visualizations</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
