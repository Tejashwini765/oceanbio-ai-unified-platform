# AI-Driven Unified Data Platform for Oceanographic, Fisheries and Molecular Biodiversity Insights

**Final-Year B.Tech Project**

---

## 🌊 Overview

The **OceanBio AI Unified Data Platform** is designed to address fragmentation across three disparate marine data domains:
1. **Oceanographic Data**: Physical and biogeochemical observations (SST, salinity, bathymetric depth, dissolved oxygen, chlorophyll-a).
2. **Fisheries Statistics**: Commercial landings, artisanal catch logs, regional vernacular species names, gear types.
3. **Molecular Biodiversity**: Environmental DNA (eDNA), mitochondrial COI barcodes, 16S/18S markers, NCBI GenBank accessions.

The platform provides a modular AI-driven entity resolution pipeline linking vernacular fish names and oceanographic coordinates directly to authoritative taxonomic registries (World Register of Marine Species - WoRMS).

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite, Tailwind CSS, Lucide Icons, Axios |
| **Backend** | Python 3.13, FastAPI, Uvicorn, Pydantic v2 |
| **Database** | PostgreSQL 16, SQLAlchemy 2.0 ORM |
| **Data Processing** | Pandas, NumPy, openpyxl |
| **AI / NLP Pipeline** *(Upcoming Stages)* | Sentence-BERT (`sentence-transformers`), Cosine Similarity, RapidFuzz |
| **Taxonomy Verification** *(Upcoming Stages)* | WoRMS (World Register of Marine Species) REST API |

---

## 📂 Modular Project Structure

```text
major p/
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI entry point & CORS configuration
│   │   ├── core/
│   │   │   ├── config.py               # Pydantic Settings & environment variables
│   │   │   └── logging.py              # Structured application logger
│   │   ├── db/
│   │   │   ├── session.py              # SQLAlchemy engine & PostgreSQL session factory
│   │   │   └── base.py                 # Declarative Base
│   │   ├── models/
│   │   │   ├── dataset.py              # DatasetUpload & DatasetColumn models
│   │   │   └── entity.py               # BiologicalEntity & WoRMSTaxonomyRecord models
│   │   ├── schemas/
│   │   │   ├── dataset.py              # DatasetInfoResponse & inspection schemas
│   │   │   └── entity.py               # Taxonomy & entity resolution request/response schemas
│   │   ├── api/
│   │   │   ├── router.py               # Central API v1 router
│   │   │   └── v1/
│   │   │       └── endpoints/
│   │   │           ├── datasets.py     # Dataset ingestion & metadata preview endpoint
│   │   │           ├── matching.py     # Vector & fuzzy matching endpoints (Stage 2 stubs)
│   │   │           ├── taxonomy.py     # WoRMS verification endpoints (Stage 2 stubs)
│   │   │           └── entities.py     # Entity resolution endpoints (Stage 2 stubs)
│   │   ├── preprocessing/
│   │   │   └── cleaner.py              # DataPreprocessor (tabular cleaning & schema validation)
│   │   ├── embeddings/
│   │   │   └── sbert_embedder.py       # SentenceBERTEmbedder interface (deferred)
│   │   ├── matching/
│   │   │   ├── similarity.py           # VectorSimilarityMatcher (cosine similarity)
│   │   │   └── fuzzy_match.py          # FuzzyMatcher (RapidFuzz string distance)
│   │   ├── taxonomy/
│   │   │   └── worms_verifier.py       # WoRMSVerifier (AphiaID & marine registry validation)
│   │   ├── entity_resolution/
│   │   │   ├── resolver.py             # EntityResolver pipeline orchestrator
│   │   │   └── confidence.py           # ConfidenceScorer (multi-evidence weighted score)
│   │   └── utils/
│   │       └── file_loader.py          # CSV, Excel (.xlsx/.xls), TXT parser & preview extractor
│   ├── requirements.txt                # Python backend dependencies
│   ├── .env.example                    # Environment configuration template
│   ├── .env                            # Active environment configuration
│   └── run.py                          # Local backend runner
├── frontend/
│   ├── index.html                      # HTML template
│   ├── vite.config.js                  # Vite bundler configuration & backend proxy
│   ├── tailwind.config.js              # Tailwind CSS configuration with ocean theme
│   ├── postcss.config.js               # PostCSS plugins
│   ├── package.json                    # Frontend dependencies & scripts
│   └── src/
│       ├── main.jsx                    # React entry point
│       ├── App.jsx                     # Top-level application layout & navigation
│       ├── index.css                   # Tailwind directives & styles
│       ├── components/
│       │   ├── Header.jsx              # Navbar with project branding
│       │   ├── ArchitectureView.jsx    # Domain pillars & pipeline stages breakdown
│       │   ├── DatasetUpload.jsx       # Drag-and-drop file ingestion (CSV, Excel, TXT)
│       │   └── MetadataViewer.jsx      # File metadata, detected columns & 5-row preview
│       └── services/
│           └── api.js                  # Axios client for FastAPI endpoints
├── data/
│   ├── raw/                            # Directory for unprocessed source files
│   └── processed/                      # Directory for standardized datasets
├── docker-compose.yml                  # PostgreSQL 16 container setup
└── README.md                           # Documentation
```

---

## 🚀 Running the Project

### 1. Database (PostgreSQL)
Start the PostgreSQL container:
```bash
docker compose up -d
```
*(Alternatively, point `DATABASE_URL` in `backend/.env` to any existing PostgreSQL instance.)*

### 2. Backend (FastAPI)
Navigate to `backend/` and install requirements:
```bash
cd backend
pip install -r requirements.txt
python run.py
```
- API will be accessible at: `http://localhost:8000`
- Interactive OpenAPI Swagger Docs: `http://localhost:8000/api/v1/docs`
- Health check: `http://localhost:8000/api/v1/health`

### 3. Frontend (React + Vite + Tailwind CSS)
Navigate to `frontend/`:
```bash
cd frontend
npm install
npm run dev
```
- Web interface will be accessible at: `http://localhost:5173`

---

## 📋 Stage 1 Verified Capabilities
- [x] Full-stack architecture cleanly separated into React + Vite frontend and FastAPI backend.
- [x] PostgreSQL database configuration with SQLAlchemy 2.0 ORM models.
- [x] Dataset Ingestion endpoint supporting `.csv`, `.xlsx`, `.xls`, and `.txt` files.
- [x] Real metadata extraction:
  - Filename
  - Number of rows
  - Number of columns
  - Detected column names
  - First 5 rows preview table
- [x] Clean modular pipeline stubs (Preprocessing, Sentence-BERT, Cosine Similarity, RapidFuzz, WoRMS Verifier, Entity Resolver, Confidence Scorer) with strict exclusion of mock results or placeholder AI predictions.
