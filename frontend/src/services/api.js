import axios from 'axios';

// When running through Vite dev proxy, relative paths route to FastAPI backend (localhost:8000)
// If VITE_API_URL is configured, use it as prefix.
const API_BASE_URL = import.meta.env.VITE_API_URL || '';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Accept': 'application/json',
  },
});

// Attach Authorization Bearer token to all outgoing requests if stored
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('oceanbio_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Intercept 401 Unauthorized responses to notify authentication handler
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      // Don't intercept login or register endpoint failures
      const url = error.config?.url || '';
      if (!url.includes('/auth/login') && !url.includes('/auth/register')) {
        localStorage.removeItem('oceanbio_token');
        localStorage.removeItem('oceanbio_user');
        window.dispatchEvent(new CustomEvent('oceanbio:unauthorized'));
      }
    }
    return Promise.reject(error);
  }
);

export const api = {
  // ==========================================
  // Authentication & Session Endpoints
  // ==========================================

  /**
   * Check platform authentication status and whether accounts exist
   */
  getAuthStatus: async () => {
    const response = await apiClient.get('/auth/status');
    return response.data;
  },

  /**
   * User login with email and password
   */
  login: async ({ email, password }) => {
    const response = await apiClient.post('/auth/login', { email, password });
    if (response.data?.access_token) {
      localStorage.setItem('oceanbio_token', response.data.access_token);
      localStorage.setItem('oceanbio_user', JSON.stringify(response.data.user));
    }
    return response.data;
  },

  /**
   * Register a new research or administrator account
   */
  register: async ({ email, password, full_name, institution, role = 'researcher' }) => {
    const response = await apiClient.post('/auth/register', {
      email,
      password,
      full_name,
      institution,
      role,
    });
    if (response.data?.access_token) {
      localStorage.setItem('oceanbio_token', response.data.access_token);
      localStorage.setItem('oceanbio_user', JSON.stringify(response.data.user));
    }
    return response.data;
  },

  /**
   * Fetch authenticated user profile using Bearer token
   */
  getCurrentUser: async () => {
    const response = await apiClient.get('/auth/me');
    return response.data;
  },

  /**
   * Terminate user session
   */
  logout: async () => {
    try {
      await apiClient.post('/auth/logout');
    } catch {
      // Ignore network errors on logout
    } finally {
      localStorage.removeItem('oceanbio_token');
      localStorage.removeItem('oceanbio_user');
    }
    return true;
  },

  /**
   * Request password reset instructions
   */
  forgotPassword: async (email) => {
    const response = await apiClient.post('/auth/forgot-password', { email });
    return response.data;
  },

  /**
   * Complete password reset
   */
  resetPassword: async ({ token, new_password }) => {
    const response = await apiClient.post('/auth/reset-password', { token, new_password });
    return response.data;
  },

  // ==========================================
  // Core Platform Endpoints
  // ==========================================

  /**
   * Health check endpoint
   */
  getHealth: async () => {
    const response = await apiClient.get('/health');
    return response.data;
  },

  /**
   * Retrieves accurate platform aggregate metrics and data quality indicators
   */
  getAnalyticsSummary: async () => {
    const response = await apiClient.get('/analytics/summary');
    return response.data;
  },

  /**
   * Retrieves domain-specific scientific distributions and GIS coordinates
   */
  getAnalyticsDistributions: async () => {
    const response = await apiClient.get('/analytics/distributions');
    return response.data;
  },

  /**
   * Lists uploaded datasets with pagination
   */
  listDatasets: async ({ page = 1, pageSize = 20 } = {}) => {
    const response = await apiClient.get('/datasets', {
      params: { page, page_size: pageSize },
    });
    return response.data;
  },

  /**
   * Retrieves detailed metadata and counts for a dataset
   */
  getDataset: async (id) => {
    const response = await apiClient.get(`/datasets/${id}`);
    return response.data;
  },

  /**
   * Retrieves paginated observations belonging to a dataset
   */
  getDatasetObservations: async (id, { page = 1, pageSize = 20, observationType = null } = {}) => {
    const params = { page, page_size: pageSize };
    if (observationType) {
      params.observation_type = observationType;
    }
    const response = await apiClient.get(`/datasets/${id}/observations`, { params });
    return response.data;
  },

  /**
   * Uploads and ingests a dataset file with optional metadata
   */
  uploadDataset: async ({ file, datasetName, source, dataType, onProgress }) => {
    const formData = new FormData();
    formData.append('file', file);
    if (datasetName) formData.append('dataset_name', datasetName);
    if (source) formData.append('source', source);
    if (dataType) formData.append('data_type', dataType);

    const response = await apiClient.post('/datasets/upload', formData, {
      onUploadProgress: (progressEvent) => {
        if (onProgress && progressEvent.total) {
          const percentCompleted = Math.round(
            (progressEvent.loaded * 100) / progressEvent.total
          );
          onProgress(percentCompleted);
        }
      },
    });

    return response.data;
  },

  /**
   * Gets export URL for a dataset
   */
  getExportUrl: (datasetId, format = 'csv') => {
    return `${API_BASE_URL}/datasets/${datasetId}/export?format=${format}`;
  },

  /**
   * Streams and downloads dataset export (CSV or Excel)
   */
  exportDatasetCsv: async (datasetId, filename = `dataset_${datasetId}_export.csv`, format = 'csv') => {
    const response = await apiClient.get(`/datasets/${datasetId}/export`, {
      params: { format },
      responseType: 'blob',
    });

    const mimeType = format === 'csv' ? 'text/csv' : 'application/octet-stream';
    const url = window.URL.createObjectURL(new Blob([response.data], { type: mimeType }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
    return true;
  },

  /**
   * Lists canonical marine entities
   */
  listEntities: async ({ page = 1, pageSize = 20, search = null, entityType = null } = {}) => {
    const params = { page, page_size: pageSize };
    if (search) params.search = search;
    if (entityType) params.entity_type = entityType;
    const response = await apiClient.get('/entities', { params });
    return response.data;
  },

  /**
   * Retrieves canonical entity details and linked observations
   */
  getEntity: async (id, { page = 1, pageSize = 20 } = {}) => {
    const response = await apiClient.get(`/entities/${id}`, {
      params: { page, page_size: pageSize },
    });
    return response.data;
  },

  /**
   * Lists AI entity resolution match evidence records with verification filters
   */
  listMatches: async ({
    page = 1,
    pageSize = 20,
    decision = null,
    taxonomyStatus = null,
    minScore = null,
    search = null,
    verificationStatus = null,
    aphiaId = null,
    datasetId = null,
  } = {}) => {
    const params = { page, page_size: pageSize };
    if (decision) params.decision = decision;
    if (taxonomyStatus) params.taxonomy_status = taxonomyStatus;
    if (minScore !== null && minScore !== undefined && minScore !== '') {
      params.min_score = minScore;
    }
    if (search) params.search = search;
    if (verificationStatus) params.verification_status = verificationStatus;
    if (aphiaId) params.aphia_id = aphiaId;
    if (datasetId) params.dataset_id = datasetId;

    const response = await apiClient.get('/matches', { params });
    return response.data;
  },

  /**
   * Retrieves specific entity match details
   */
  getMatch: async (id) => {
    const response = await apiClient.get(`/matches/${id}`);
    return response.data;
  },

  /**
   * Retrieves comprehensive dual-entity candidate pair evidence for researcher inspection
   */
  getMatchEvidence: async (matchId) => {
    const response = await apiClient.get(`/matches/${matchId}/evidence`);
    return response.data;
  },

  /**
   * Submits a researcher taxonomic verification decision
   */
  submitVerification: async (matchId, { decision, notes }) => {
    const response = await apiClient.post(`/matches/${matchId}/verify`, {
      decision,
      notes: notes || null,
    });
    return response.data;
  },

  /**
   * Retrieves historical audit trail for an entity match
   */
  getMatchHistory: async (matchId) => {
    const response = await apiClient.get(`/matches/${matchId}/history`);
    return response.data;
  },

  /**
   * Retrieves aggregate verification management metrics
   */
  getVerificationStats: async () => {
    const response = await apiClient.get('/matches/stats/verification');
    return response.data;
  },

  /**
   * Executes unified case-insensitive search across marine database
   */
  unifiedSearch: async (query, { page = 1, pageSize = 20 } = {}) => {
    const response = await apiClient.get('/search', {
      params: { q: query, page, page_size: pageSize },
    });
    return response.data;
  },

  /**
   * Retrieves spatially and temporally integrated observations
   */
  getIntegratedObservations: async ({
    species = null,
    datasetId = null,
    latitude = null,
    longitude = null,
    maxDistanceKm = 250,
    page = 1,
    pageSize = 20,
  } = {}) => {
    const params = { page, page_size: pageSize, max_distance_km: maxDistanceKm };
    if (species) params.species = species;
    if (datasetId) params.dataset_id = datasetId;
    if (latitude != null) params.latitude = latitude;
    if (longitude != null) params.longitude = longitude;

    const response = await apiClient.get('/integrated/observations', { params });
    return response.data;
  },

  /**
   * Exports integrated observations in CSV or JSON
   */
  exportIntegratedData: async ({
    species = null,
    datasetId = null,
    format = 'csv',
    maxDistanceKm = 250,
  } = {}) => {
    const params = { format, max_distance_km: maxDistanceKm };
    if (species) params.species = species;
    if (datasetId) params.dataset_id = datasetId;

    const response = await apiClient.get('/integrated/export', {
      params,
      responseType: 'blob',
    });

    const mimeType = format === 'json' ? 'application/json' : 'text/csv';
    const filename = `integrated_marine_data.${format}`;
    const url = window.URL.createObjectURL(new Blob([response.data], { type: mimeType }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
    return true;
  },
};

export const datasetApi = api;
export default apiClient;
