import React, { useEffect, useState } from 'react';
import { 
  GitMerge, 
  Search, 
  Filter, 
  RefreshCw, 
  CheckCircle2, 
  AlertTriangle, 
  HelpCircle, 
  Eye, 
  X, 
  Info,
  ShieldCheck,
  Check,
  ThumbsUp,
  ThumbsDown,
  Clock,
  History,
  FileText,
  ExternalLink,
  ChevronLeft,
  ChevronRight
} from 'lucide-react';
import { api } from '../services/api';
import Badge from './common/Badge';

export default function EntityResolutionView() {
  const [matches, setMatches] = useState([]);
  const [totalMatches, setTotalMatches] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  // Workflow summary metrics
  const [stats, setStats] = useState({
    pending_verification: 0,
    researcher_confirmed_matches: 0,
    researcher_confirmed_different: 0,
    likely_same_candidates: 0,
    unresolved_cases: 0,
    automated_matches: 0,
    total_candidates: 0,
  });

  // Filters
  const [verificationFilter, setVerificationFilter] = useState('');
  const [decisionFilter, setDecisionFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [aphiaFilter, setAphiaFilter] = useState('');

  // Inspect Modal & Evidence State
  const [selectedMatch, setSelectedMatch] = useState(null);
  const [evidenceData, setEvidenceData] = useState(null);
  const [isLoadingEvidence, setIsLoadingEvidence] = useState(false);
  const [isInspectOpen, setIsInspectOpen] = useState(false);

  // Researcher Decision Action State
  const [researcherNotes, setResearcherNotes] = useState('');
  const [isSubmittingDecision, setIsSubmittingDecision] = useState(false);
  const [decisionFeedback, setDecisionFeedback] = useState(null);

  const loadStats = async () => {
    try {
      const data = await api.getVerificationStats();
      if (data) setStats(data);
    } catch (err) {
      console.warn('Could not load verification stats:', err);
    }
  };

  const loadMatches = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await api.listMatches({
        page,
        pageSize,
        decision: decisionFilter || undefined,
        verificationStatus: verificationFilter || undefined,
        search: searchQuery.trim() || undefined,
        aphiaId: aphiaFilter.trim() ? parseInt(aphiaFilter.trim(), 10) : undefined,
      });
      setMatches(res?.items || []);
      setTotalMatches(res?.total || 0);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Failed to load matching candidates.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadStats();
  }, []);

  useEffect(() => {
    loadMatches();
  }, [page, decisionFilter, verificationFilter]);

  const handleSearchSubmit = (e) => {
    if (e) e.preventDefault();
    setPage(1);
    loadMatches();
  };

  const handleInspect = async (match) => {
    setSelectedMatch(match);
    setIsInspectOpen(true);
    setIsLoadingEvidence(true);
    setDecisionFeedback(null);
    setResearcherNotes('');
    try {
      const evidence = await api.getMatchEvidence(match.id);
      setEvidenceData(evidence);
    } catch (err) {
      console.error('Failed to load candidate pair evidence:', err);
    } finally {
      setIsLoadingEvidence(false);
    }
  };

  const handleVerificationAction = async (decision) => {
    if (!selectedMatch) return;
    setIsSubmittingDecision(true);
    setDecisionFeedback(null);
    try {
      const res = await api.submitVerification(selectedMatch.id, {
        decision,
        notes: researcherNotes,
      });
      setDecisionFeedback({
        type: 'success',
        message: res.message || `Successfully recorded decision: ${decision}`,
      });
      // Refresh modal evidence and candidate list
      const updatedEvidence = await api.getMatchEvidence(selectedMatch.id);
      setEvidenceData(updatedEvidence);
      loadMatches();
      loadStats();
    } catch (err) {
      setDecisionFeedback({
        type: 'error',
        message: err.response?.data?.detail || err.message || 'Verification submission failed.',
      });
    } finally {
      setIsSubmittingDecision(false);
    }
  };

  const getDecisionBadge = (decision) => {
    switch (decision) {
      case 'MATCH':
        return <Badge variant="success" size="xs">AUTO MATCH</Badge>;
      case 'NEEDS_TAXONOMY_VERIFICATION':
        return <Badge variant="warning" size="xs">NEEDS VERIFY</Badge>;
      case 'LIKELY_DIFFERENT':
        return <Badge variant="neutral" size="xs">DIFFERENT</Badge>;
      default:
        return <Badge variant="neutral" size="xs">{decision}</Badge>;
    }
  };

  const getResearcherBadge = (rDec) => {
    switch (rDec) {
      case 'CONFIRMED_MATCH':
        return <span className="inline-flex items-center space-x-1 px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-950 text-emerald-300 border border-emerald-800"><Check className="w-3 h-3 mr-0.5" /> CONFIRMED MATCH</span>;
      case 'LIKELY_SAME':
        return <span className="inline-flex items-center space-x-1 px-2 py-0.5 rounded text-[10px] font-mono bg-cyan-950 text-cyan-300 border border-cyan-800">LIKELY SAME</span>;
      case 'DIFFERENT_SPECIES':
        return <span className="inline-flex items-center space-x-1 px-2 py-0.5 rounded text-[10px] font-mono bg-red-950 text-red-300 border border-red-800">DIFFERENT</span>;
      case 'NEEDS_FURTHER_VERIFICATION':
        return <span className="inline-flex items-center space-x-1 px-2 py-0.5 rounded text-[10px] font-mono bg-amber-950 text-amber-300 border border-amber-800">UNRESOLVED</span>;
      default:
        return <span className="text-[10px] font-mono text-slate-500">PENDING REVIEW</span>;
    }
  };

  const getTaxonomyBadge = (status) => {
    const s = (status || 'UNAVAILABLE').toUpperCase();
    if (s === 'SAME' || s === 'MATCH') {
      return <span className="text-emerald-400 font-mono text-[11px] font-semibold">SAME</span>;
    }
    if (s === 'CONFLICTING' || s === 'MISMATCH') {
      return <span className="text-amber-400 font-mono text-[11px] font-semibold">CONFLICTING</span>;
    }
    return <span className="text-slate-500 font-mono text-[11px]">UNAVAILABLE</span>;
  };

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      {/* Header Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-slate-800/80 gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white font-mono">
            Taxonomic Entity Resolution
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Human-in-the-Loop verification system: Sentence-BERT embeddings, RapidFuzz orthography, and WoRMS concordance.
          </p>
        </div>

        <button
          onClick={() => { loadMatches(); loadStats(); }}
          disabled={isLoading}
          className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 text-xs font-medium transition-colors self-start sm:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin text-cyan-400' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Verification Management Statistics Ribbon */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 font-mono">
        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-[10px] uppercase text-amber-400 font-semibold">Pending Review</div>
          <div className="text-xl font-bold text-white mt-1">{stats.pending_verification}</div>
          <div className="text-[10px] text-slate-500">Needs researcher action</div>
        </div>
        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-[10px] uppercase text-emerald-400 font-semibold">Confirmed Matches</div>
          <div className="text-xl font-bold text-emerald-300 mt-1">{stats.researcher_confirmed_matches}</div>
          <div className="text-[10px] text-slate-500">Canonical entities linked</div>
        </div>
        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-[10px] uppercase text-cyan-400 font-semibold">Likely Same</div>
          <div className="text-xl font-bold text-cyan-300 mt-1">{stats.likely_same_candidates}</div>
          <div className="text-[10px] text-slate-500">Candidate flagged</div>
        </div>
        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-[10px] uppercase text-red-400 font-semibold">Confirmed Different</div>
          <div className="text-xl font-bold text-red-300 mt-1">{stats.researcher_confirmed_different}</div>
          <div className="text-[10px] text-slate-500">Separated taxa</div>
        </div>
        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-[10px] uppercase text-slate-400 font-semibold">Total Evaluated</div>
          <div className="text-xl font-bold text-white mt-1">{stats.total_candidates}</div>
          <div className="text-[10px] text-slate-500">Candidate pairs</div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Verification Status Filter Tabs */}
          <div className="flex items-center space-x-1 overflow-x-auto scrollbar-none text-xs">
            <span className="text-slate-500 font-mono text-[10px] uppercase mr-1">Status:</span>
            {[
              { id: '', label: 'All Cases' },
              { id: 'PENDING', label: 'Pending Review' },
              { id: 'CONFIRMED_MATCH', label: 'Confirmed Matches' },
              { id: 'LIKELY_SAME', label: 'Likely Same' },
              { id: 'DIFFERENT_SPECIES', label: 'Different Species' },
              { id: 'NEEDS_FURTHER_VERIFICATION', label: 'Unresolved' },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => { setVerificationFilter(tab.id); setPage(1); }}
                className={`px-2.5 py-1 rounded-lg transition-all font-mono whitespace-nowrap ${
                  verificationFilter === tab.id
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                    : 'text-slate-400 hover:text-white bg-slate-850 hover:bg-slate-800 border border-slate-800'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* Quick Search Form */}
          <form onSubmit={handleSearchSubmit} className="flex items-center space-x-2 w-full sm:w-auto">
            <div className="relative flex-1 sm:w-64">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search species name..."
                className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-9 pr-3 py-1.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-sans"
              />
            </div>
            <div className="relative w-28">
              <input
                type="text"
                value={aphiaFilter}
                onChange={(e) => setAphiaFilter(e.target.value)}
                placeholder="AphiaID..."
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono"
              />
            </div>
            <button
              type="submit"
              className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs font-mono"
            >
              Filter
            </button>
          </form>
        </div>
      </div>

      {/* Candidates Table or Empty State */}
      {isLoading ? (
        <div className="py-24 text-center">
          <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin mx-auto mb-3" />
          <p className="text-xs text-slate-400 font-mono">Loading candidate pairs...</p>
        </div>
      ) : matches.length === 0 ? (
        <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-12 text-center max-w-xl mx-auto shadow-xl">
          <div className="w-14 h-14 rounded-2xl bg-cyan-950/60 border border-cyan-800/80 flex items-center justify-center mx-auto mb-4 text-cyan-400">
            <GitMerge className="w-7 h-7" />
          </div>
          <h3 className="text-base font-bold text-white font-mono">
            No matching candidates found
          </h3>
          <p className="text-xs text-slate-400 mt-2 max-w-sm mx-auto leading-relaxed">
            No candidate pairs matched your current filter criteria. Try adjusting your verification status or search query.
          </p>
        </div>
      ) : (
        <div className="bg-slate-900/90 border border-slate-800 rounded-xl overflow-hidden shadow-md">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-300">
              <thead className="bg-slate-950/90 border-b border-slate-800 text-[10px] font-mono uppercase text-slate-400 tracking-wider">
                <tr>
                  <th className="py-3 px-4">Entity 1 (Query)</th>
                  <th className="py-3 px-4">Entity 2 (Target)</th>
                  <th className="py-3 px-3 text-right">BERT (0.7)</th>
                  <th className="py-3 px-3 text-right">Fuzzy (0.3)</th>
                  <th className="py-3 px-3 text-right">Combined</th>
                  <th className="py-3 px-4 text-center">Taxonomy</th>
                  <th className="py-3 px-4 text-center">Automated Decision</th>
                  <th className="py-3 px-4 text-center">Researcher Status</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-sans">
                {matches.map((m) => (
                  <tr key={m.id} className="hover:bg-slate-850/50 transition-colors">
                    <td className="py-3 px-4 font-semibold text-white italic">
                      {m.entity_1_name}
                    </td>
                    <td className="py-3 px-4 text-slate-300 italic">
                      {m.entity_2_name}
                    </td>
                    <td className="py-3 px-3 text-right font-mono text-[11px] text-cyan-300">
                      {Number(m.bert_score || 0).toFixed(3)}
                    </td>
                    <td className="py-3 px-3 text-right font-mono text-[11px] text-teal-300">
                      {Number(m.fuzzy_score || 0).toFixed(3)}
                    </td>
                    <td className="py-3 px-3 text-right font-mono font-bold text-white">
                      {Number(m.combined_score || 0).toFixed(3)}
                    </td>
                    <td className="py-3 px-4 text-center">
                      {getTaxonomyBadge(m.taxonomy_status)}
                    </td>
                    <td className="py-3 px-4 text-center">
                      {getDecisionBadge(m.decision)}
                    </td>
                    <td className="py-3 px-4 text-center">
                      {getResearcherBadge(m.researcher_decision)}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => handleInspect(m)}
                        className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg bg-cyan-950/80 hover:bg-cyan-900 text-cyan-300 border border-cyan-800 text-xs transition-colors"
                      >
                        <Eye className="w-3.5 h-3.5 text-cyan-400" />
                        <span>Inspect &amp; Verify</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination Controls */}
          {totalMatches > pageSize && (
            <div className="p-3 bg-slate-950/80 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400 font-mono">
              <span>
                Showing {((page - 1) * pageSize) + 1} - {Math.min(page * pageSize, totalMatches)} of {totalMatches} pairs
              </span>
              <div className="flex space-x-2">
                <button
                  disabled={page <= 1 || isLoading}
                  onClick={() => setPage((p) => p - 1)}
                  className="px-3 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-white"
                >
                  Previous
                </button>
                <span className="py-1 px-2 font-mono text-cyan-300">Page {page}</span>
                <button
                  disabled={page * pageSize >= totalMatches || isLoading}
                  onClick={() => setPage((p) => p + 1)}
                  className="px-3 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-white"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Comprehensive Dual-Entity Evidence & Human-in-the-Loop Verification Modal */}
      {isInspectOpen && selectedMatch && (
        <div className="fixed inset-0 z-50 bg-slate-950/85 backdrop-blur-md flex items-center justify-center p-3 sm:p-4 overflow-y-auto">
          <div className="w-full max-w-4xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 relative max-h-[92vh] flex flex-col space-y-5 animate-fadeIn overflow-y-auto">
            <button
              onClick={() => setIsInspectOpen(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>

            {/* Modal Header */}
            <div className="flex items-center space-x-3 pb-3 border-b border-slate-800">
              <div className="p-2 rounded-xl bg-cyan-950 text-cyan-400 border border-cyan-800/80">
                <ShieldCheck className="w-6 h-6" />
              </div>
              <div>
                <h3 className="text-lg font-bold text-white font-mono">
                  Human-in-the-Loop Taxonomic Verification
                </h3>
                <p className="text-xs text-slate-400">
                  Candidate Pair #{selectedMatch.id} &bull; Autonomous recommendation with authoritative researcher decision authority.
                </p>
              </div>
            </div>

            {isLoadingEvidence ? (
              <div className="py-20 text-center">
                <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin mx-auto mb-2" />
                <p className="text-xs text-slate-400 font-mono">Retrieving comprehensive evidence for both candidate entities...</p>
              </div>
            ) : evidenceData ? (
              <div className="space-y-5">
                {/* Section A & B: Side-by-Side Dual Entity Identity & Source Comparison */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {/* Entity 1 (Query) */}
                  <div className="p-4 rounded-xl bg-slate-950/80 border border-slate-800 space-y-3">
                    <div className="flex items-center justify-between border-b border-slate-850 pb-2">
                      <span className="text-[10px] font-mono uppercase font-bold text-cyan-400">Entity 1 (Query Species)</span>
                      <span className="text-[10px] font-mono text-slate-500">
                        {evidenceData.entity_1_identity?.aphia_id ? `AphiaID: ${evidenceData.entity_1_identity.aphia_id}` : 'AphiaID: Unavailable'}
                      </span>
                    </div>

                    <div>
                      <div className="text-base font-bold text-white italic">{evidenceData.entity_1_identity?.original_name}</div>
                      <div className="text-xs text-slate-400 font-mono">Accepted: {evidenceData.entity_1_identity?.accepted_name || 'Unverified'}</div>
                      <div className="text-xs text-slate-400 font-mono">Rank: {evidenceData.entity_1_identity?.taxonomic_rank || 'Species'}</div>
                    </div>

                    <div className="pt-2 border-t border-slate-850/60 text-xs space-y-1 text-slate-400 font-sans">
                      <div className="text-[10px] font-mono text-slate-500 uppercase">Source Provenance</div>
                      <div>Dataset: <span className="text-slate-200 font-medium">{evidenceData.entity_1_source?.dataset_name}</span></div>
                      <div>Record ID: <span className="text-slate-300 font-mono">{evidenceData.entity_1_source?.record_id || 'N/A'}</span></div>
                      <div>Locality: <span className="text-slate-300">{evidenceData.entity_1_source?.locality || 'N/A'}</span></div>
                      <div>Coordinates: <span className="text-slate-300 font-mono">{evidenceData.entity_1_source?.latitude ? `${evidenceData.entity_1_source.latitude}, ${evidenceData.entity_1_source.longitude}` : 'Unavailable'}</span></div>
                    </div>
                  </div>

                  {/* Entity 2 (Target) */}
                  <div className="p-4 rounded-xl bg-slate-950/80 border border-slate-800 space-y-3">
                    <div className="flex items-center justify-between border-b border-slate-850 pb-2">
                      <span className="text-[10px] font-mono uppercase font-bold text-teal-400">Entity 2 (Target Candidate)</span>
                      <span className="text-[10px] font-mono text-slate-500">
                        {evidenceData.entity_2_identity?.aphia_id ? `AphiaID: ${evidenceData.entity_2_identity.aphia_id}` : 'AphiaID: Unavailable'}
                      </span>
                    </div>

                    <div>
                      <div className="text-base font-bold text-white italic">{evidenceData.entity_2_identity?.original_name}</div>
                      <div className="text-xs text-slate-400 font-mono">Accepted: {evidenceData.entity_2_identity?.accepted_name || 'Unverified'}</div>
                      <div className="text-xs text-slate-400 font-mono">Rank: {evidenceData.entity_2_identity?.taxonomic_rank || 'Species'}</div>
                    </div>

                    <div className="pt-2 border-t border-slate-850/60 text-xs space-y-1 text-slate-400 font-sans">
                      <div className="text-[10px] font-mono text-slate-500 uppercase">Source Provenance</div>
                      <div>Dataset: <span className="text-slate-200 font-medium">{evidenceData.entity_2_source?.dataset_name}</span></div>
                      <div>Record ID: <span className="text-slate-300 font-mono">{evidenceData.entity_2_source?.record_id || 'N/A'}</span></div>
                      <div>Locality: <span className="text-slate-300">{evidenceData.entity_2_source?.locality || 'N/A'}</span></div>
                      <div>Coordinates: <span className="text-slate-300 font-mono">{evidenceData.entity_2_source?.latitude ? `${evidenceData.entity_2_source.latitude}, ${evidenceData.entity_2_source.longitude}` : 'Unavailable'}</span></div>
                    </div>
                  </div>
                </div>

                {/* Section C: Machine Learning Similarity Scores */}
                <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-3">
                  <div className="text-xs font-bold uppercase tracking-wider text-slate-400 font-mono">Multi-Criteria AI Evidence</div>
                  <div className="grid grid-cols-3 gap-3 font-mono text-center">
                    <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
                      <div className="text-[10px] uppercase text-cyan-400">Sentence-BERT (70%)</div>
                      <div className="text-lg font-bold text-white mt-1">{Number(evidenceData.matching_evidence?.bert_score || 0).toFixed(4)}</div>
                      <div className="text-[9px] text-slate-500">all-MiniLM-L6-v2</div>
                    </div>
                    <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
                      <div className="text-[10px] uppercase text-teal-400">RapidFuzz Token (30%)</div>
                      <div className="text-lg font-bold text-white mt-1">{Number(evidenceData.matching_evidence?.fuzzy_score || 0).toFixed(4)}</div>
                      <div className="text-[9px] text-slate-500">Orthographic similarity</div>
                    </div>
                    <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
                      <div className="text-[10px] uppercase text-amber-400">Composite Score</div>
                      <div className="text-lg font-bold text-white mt-1">{Number(evidenceData.matching_evidence?.combined_score || 0).toFixed(4)}</div>
                      <div className="text-[9px] text-slate-500">Empirical evidence metric</div>
                    </div>
                  </div>
                  <div className="text-[11px] text-slate-400 leading-relaxed font-sans">
                    {evidenceData.matching_evidence?.explanation}
                  </div>
                  <div className="text-[10px] text-slate-500 italic font-mono">
                    {evidenceData.matching_evidence?.score_disclaimer}
                  </div>
                </div>

                {/* Section D: Authoritative Taxonomy Verification Evidence */}
                <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-400 font-mono">Taxonomic Registry Concordance</span>
                    <Badge variant={evidenceData.taxonomy_evidence?.taxonomy_status === 'SAME' ? 'success' : 'warning'} size="xs">
                      {evidenceData.taxonomy_evidence?.taxonomy_status || 'UNVERIFIED'}
                    </Badge>
                  </div>
                  <div className="text-xs text-slate-300 font-sans leading-relaxed">
                    {evidenceData.taxonomy_evidence?.explanation}
                  </div>
                  <div className="flex flex-wrap gap-4 text-xs font-mono text-cyan-400 pt-1">
                    {evidenceData.taxonomy_evidence?.reference_link_1 && (
                      <a href={evidenceData.taxonomy_evidence.reference_link_1} target="_blank" rel="noreferrer" className="inline-flex items-center space-x-1 hover:underline">
                        <span>WoRMS Record #{evidenceData.taxonomy_evidence.aphia_id_1}</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                    {evidenceData.taxonomy_evidence?.reference_link_2 && (
                      <a href={evidenceData.taxonomy_evidence.reference_link_2} target="_blank" rel="noreferrer" className="inline-flex items-center space-x-1 hover:underline">
                        <span>WoRMS Record #{evidenceData.taxonomy_evidence.aphia_id_2}</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                </div>

                {/* Section E: Researcher Verification Actions */}
                <div className="p-4 rounded-xl bg-slate-950 border border-cyan-900/40 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-white font-mono">
                      Record Researcher Decision
                    </span>
                    {evidenceData.current_researcher_decision && (
                      <span className="text-xs font-mono text-emerald-400">
                        Current: {evidenceData.current_researcher_decision}
                        {evidenceData.verified_by_name && ` (by ${evidenceData.verified_by_name})`}
                      </span>
                    )}
                  </div>

                  <textarea
                    rows={2}
                    value={researcherNotes}
                    onChange={(e) => setResearcherNotes(e.target.value)}
                    placeholder="Enter researcher justification notes or literature citation (optional)..."
                    className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-sans"
                  />

                  {decisionFeedback && (
                    <div className={`p-2.5 rounded-lg text-xs ${
                      decisionFeedback.type === 'success' ? 'bg-emerald-950 text-emerald-300 border border-emerald-800' : 'bg-red-950 text-red-300 border border-red-800'
                    }`}>
                      {decisionFeedback.message}
                    </div>
                  )}

                  {/* 4 Standardized Actions */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 font-mono text-xs">
                    <button
                      onClick={() => handleVerificationAction('CONFIRM_SAME_SPECIES')}
                      disabled={isSubmittingDecision}
                      className="px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-slate-950 font-bold flex items-center justify-center space-x-1.5 shadow transition-all"
                    >
                      <Check className="w-4 h-4" />
                      <span>Confirm Same</span>
                    </button>

                    <button
                      onClick={() => handleVerificationAction('LIKELY_SAME')}
                      disabled={isSubmittingDecision}
                      className="px-3 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-slate-950 font-bold flex items-center justify-center space-x-1.5 shadow transition-all"
                    >
                      <ThumbsUp className="w-4 h-4" />
                      <span>Likely Same</span>
                    </button>

                    <button
                      onClick={() => handleVerificationAction('DIFFERENT_SPECIES')}
                      disabled={isSubmittingDecision}
                      className="px-3 py-2 rounded-lg bg-red-600 hover:bg-red-500 disabled:opacity-50 text-white font-bold flex items-center justify-center space-x-1.5 shadow transition-all"
                    >
                      <ThumbsDown className="w-4 h-4" />
                      <span>Different Taxa</span>
                    </button>

                    <button
                      onClick={() => handleVerificationAction('NEEDS_FURTHER_VERIFICATION')}
                      disabled={isSubmittingDecision}
                      className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-750 disabled:opacity-50 text-slate-200 font-semibold border border-slate-700 flex items-center justify-center space-x-1.5 transition-all"
                    >
                      <HelpCircle className="w-4 h-4" />
                      <span>Needs Verify</span>
                    </button>
                  </div>
                </div>

                {/* Section F: Audit History Trail */}
                {evidenceData.history && evidenceData.history.length > 0 && (
                  <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-2">
                    <div className="flex items-center space-x-1.5 text-xs font-bold uppercase tracking-wider text-slate-400 font-mono">
                      <History className="w-4 h-4 text-cyan-400" />
                      <span>Verification Audit Trail ({evidenceData.history.length} logged entries)</span>
                    </div>

                    <div className="space-y-2 pt-1 font-mono text-xs">
                      {evidenceData.history.map((h) => (
                        <div key={h.id} className="p-2.5 rounded-lg bg-slate-900 border border-slate-800/80 flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-[11px]">
                          <div>
                            <span className="text-white font-semibold">{h.decision}</span>
                            <span className="text-slate-500 mx-2">&bull;</span>
                            <span className="text-slate-400">Reviewer: {h.reviewer_name || `ID #${h.reviewer_id}`}</span>
                            {h.comments && <div className="text-slate-400 font-sans mt-0.5 italic">"{h.comments}"</div>}
                          </div>
                          <span className="text-slate-500 text-[10px] flex-shrink-0">{h.created_at ? new Date(h.created_at).toLocaleString() : ''}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : null}

            <div className="pt-2 flex justify-end">
              <button
                onClick={() => setIsInspectOpen(false)}
                className="px-4 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-750 text-slate-200 text-xs transition-colors font-mono"
              >
                Close Evidence Panel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
