"""Data processing pipeline orchestrating ingestion, standardization, and entity resolution.

Execution Flow:
Input Dataset (File or DataFrame)
      ↓
File Loading (DatasetIngestionService)
      ↓
Preprocessing (Whitespace normalization, non-destructive quality inspection)
      ↓
Schema Standardization (SchemaStandardizer)
      ↓
Entity Field Detection (detect_entity_field)
      ↓
Entity Extraction (Extract UNIQUE entity names only)
      ↓
Entity Resolution (Sentence-BERT + RapidFuzz + Taxonomy Evidence, ONLY when applicable)
      ↓
Structured Processing Result

Design Rules:
- Sentence-BERT encoding and similarity comparisons operate strictly on UNIQUE entity names,
  never row-by-row, avoiding massive redundant tensor calculations.
- If a dataset lacks biological entity columns (e.g., Oceanographic observations),
  entity resolution is flagged as 'NOT_APPLICABLE' and completely bypassed.
- Negative measurements (e.g. sub-zero temperatures, nitrate, or oxygen levels) are preserved
  without destructive substitution or deletion.
- Confidence scores are explicitly documented as empirical evidence scores, not calibrated probabilities.
"""

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import BinaryIO, Dict, List, Optional, Union, Any, Tuple
import io
import pandas as pd
import numpy as np

from app.core.logging import setup_logger
from app.services.dataset_ingestion import DatasetIngestionService, IngestionResult
from app.services.schema_standardizer import SchemaStandardizer, StandardizationResult
from app.embeddings.sbert_embedder import SBERTEmbedder, get_sbert_embedder
from app.matching.similarity import cosine_similarity_matrix
from app.matching.fuzzy_match import fuzzy_similarity
from app.entity_resolution.resolver import (
    EntityResolver,
    DECISION_MATCH,
    DECISION_NEEDS_VERIFICATION,
    DECISION_LIKELY_DIFFERENT,
)

logger = setup_logger(__name__)


@dataclass
class ProcessingResult:
    """Structured result returned by the data processing pipeline.

    Attributes:
        dataset_metadata: Source file and structural metadata.
        standardized_columns: List of standardized column headers.
        entity_field: Name of the detected biological entity column, if any.
        entity_type: Type of biological entity (e.g. 'species') or None.
        unique_entity_count: Total count of distinct entity names evaluated.
        candidate_matches: All evaluated candidate entity pairs.
        resolved_matches: Candidate pairs classified with decision 'MATCH'.
        review_items: Candidate pairs requiring expert taxonomy review ('NEEDS_TAXONOMY_VERIFICATION').
        data_quality_summary: Statistical metrics and domain quality observations.
        processing_summary: Pipeline execution status, counts, and timing summaries.
        standardized_df: The cleaned and standardized pandas DataFrame.
    """
    dataset_metadata: Dict[str, Any]
    standardized_columns: List[str]
    entity_field: Optional[str]
    entity_type: Optional[str]
    unique_entity_count: int
    candidate_matches: List[Dict[str, Any]]
    resolved_matches: List[Dict[str, Any]]
    review_items: List[Dict[str, Any]]
    data_quality_summary: Dict[str, Any]
    processing_summary: Dict[str, Any]
    standardized_df: pd.DataFrame = field(repr=False)

    def to_dict(self, include_dataframe: bool = False) -> Dict[str, Any]:
        """Serializes processing result to a clean dictionary."""
        res = {
            "dataset_metadata": self.dataset_metadata,
            "standardized_columns": self.standardized_columns,
            "entity_field": self.entity_field,
            "entity_type": self.entity_type,
            "unique_entity_count": self.unique_entity_count,
            "candidate_matches": self.candidate_matches,
            "resolved_matches": self.resolved_matches,
            "review_items": self.review_items,
            "data_quality_summary": self.data_quality_summary,
            "processing_summary": self.processing_summary,
        }
        if include_dataframe:
            res["preview_rows"] = self.standardized_df.head(5).to_dict(orient="records")
        return res


class DataProcessingPipeline:
    """Orchestrator for end-to-end dataset ingestion, schema mapping, and entity resolution."""

    def __init__(
        self,
        embedder: Optional[SBERTEmbedder] = None,
        resolver: Optional[EntityResolver] = None,
        standardizer: Optional[SchemaStandardizer] = None,
        ingestion_service: Optional[DatasetIngestionService] = None,
        taxonomy_verifier: Optional[Any] = None,
        candidate_similarity_cutoff: float = 0.65,
    ) -> None:
        """Initializes the processing pipeline with pluggable components.

        Args:
            embedder: Sentence-BERT embedder instance (cached default used if None).
            resolver: EntityResolver instance (default created if None).
            standardizer: SchemaStandardizer instance.
            ingestion_service: DatasetIngestionService instance.
            taxonomy_verifier: Optional taxonomy verifier service or mock.
            candidate_similarity_cutoff: Minimum cosine similarity cutoff to form a candidate pair.
        """
        self.embedder = embedder
        self.resolver = resolver or EntityResolver()
        self.standardizer = standardizer or SchemaStandardizer()
        self.ingestion_service = ingestion_service or DatasetIngestionService()
        self.taxonomy_verifier = taxonomy_verifier
        self.candidate_similarity_cutoff = candidate_similarity_cutoff

    def _get_embedder(self) -> SBERTEmbedder:
        """Lazily obtains the Sentence-BERT embedder."""
        if self.embedder is None:
            self.embedder = get_sbert_embedder()
        return self.embedder

    def _extract_unique_entities(
        self,
        df: pd.DataFrame,
        entity_col: str,
    ) -> List[str]:
        """Extracts sorted list of non-null, stripped unique entity names."""
        series = df[entity_col].dropna().astype(str).str.strip()
        unique_entities = sorted(list(series[series != ""].unique()))
        return unique_entities

    def _resolve_unique_entities(
        self,
        unique_entities: List[str],
        taxon_id_map: Optional[Dict[str, str]] = None,
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Performs entity resolution across unique species names.

        Generates embeddings in a single batch, calculates pairwise cosine similarities,
        and applies RapidFuzz + taxonomy evidence decision logic.

        Args:
            unique_entities: Distinct biological names.
            taxon_id_map: Optional mapping from species name to taxon ID (if present in dataset).

        Returns:
            Tuple[candidate_matches, resolved_matches, review_items]
        """
        n_entities = len(unique_entities)
        if n_entities < 2:
            return [], [], []

        logger.info(
            "Generating Sentence-BERT embeddings for %d unique entities in a single batch...",
            n_entities,
        )
        embedder = self._get_embedder()
        embeddings = embedder.encode(unique_entities)

        logger.info("Computing pairwise cosine similarity matrix...")
        sim_matrix = cosine_similarity_matrix(embeddings)

        candidate_matches: List[Dict[str, Any]] = []
        resolved_matches: List[Dict[str, Any]] = []
        review_items: List[Dict[str, Any]] = []

        # Iterate through unique candidate pairs (i < j)
        for i in range(n_entities):
            e1 = unique_entities[i]
            for j in range(i + 1, n_entities):
                e2 = unique_entities[j]
                bert_sim = float(sim_matrix[i, j])

                # Quick filtering: if cosine similarity is below the candidate cutoff,
                # also check quick fuzzy similarity before discarding
                if bert_sim < self.candidate_similarity_cutoff:
                    fz_quick = fuzzy_similarity(e1, e2)
                    if fz_quick < self.candidate_similarity_cutoff:
                        continue
                    fuzzy_score = fz_quick
                else:
                    fuzzy_score = fuzzy_similarity(e1, e2)

                # Determine explicit taxonomy evidence
                taxonomy_evidence = None
                if taxon_id_map:
                    tid1 = taxon_id_map.get(e1)
                    tid2 = taxon_id_map.get(e2)
                    if tid1 and tid2:
                        taxonomy_evidence = (tid1 == tid2)

                # Check taxonomy verification (uses injected verifier or defaults to local taxonomy reference)
                if taxonomy_evidence is None:
                    verifier = self.taxonomy_verifier
                    if verifier is None:
                        if not hasattr(self, "_default_verifier") or self._default_verifier is None:
                            from app.taxonomy.worms_verifier import WoRMSVerifier
                            self._default_verifier = WoRMSVerifier(use_local_reference=True)
                        verifier = self._default_verifier

                    if verifier is not None:
                        try:
                            v1 = verifier.verify_species_name(e1)
                            v2 = verifier.verify_species_name(e2)
                            if v1.get("verification_status") == "VERIFIED" and v2.get("verification_status") == "VERIFIED":
                                # Compare canonical accepted names or AphiaIDs
                                id1 = v1.get("aphia_id") or v1.get("accepted_name")
                                id2 = v2.get("aphia_id") or v2.get("accepted_name")
                                taxonomy_evidence = (id1 == id2)
                            elif v1.get("verification_status") == "UNAVAILABLE" or v2.get("verification_status") == "UNAVAILABLE":
                                taxonomy_evidence = "UNAVAILABLE"
                        except Exception as verif_err:
                            logger.warning("Taxonomy verification check failed: %s", verif_err)
                            taxonomy_evidence = "UNAVAILABLE"

                # Execute resolution decision
                res = self.resolver.resolve_pair(
                    species_1=e1,
                    species_2=e2,
                    taxonomy_evidence=taxonomy_evidence,
                    bert_score=bert_sim,
                    fuzzy_score=fuzzy_score,
                )

                match_record = {
                    "entity_1": e1,
                    "entity_2": e2,
                    "bert_score": res["bert_score"],
                    "fuzzy_score": res["fuzzy_score"],
                    "combined_score": res["combined_score"],
                    "taxonomy_status": res["taxonomy_status"],
                    "decision": res["decision"],
                    "confidence_score": res["evidence_score"],  # Transparent evidence score
                }

                candidate_matches.append(match_record)

                if res["decision"] == DECISION_MATCH:
                    resolved_matches.append(match_record)
                elif res["decision"] == DECISION_NEEDS_VERIFICATION:
                    review_items.append(match_record)

        logger.info(
            "Resolution completed: %d candidates evaluated, %d resolved matches, %d review items.",
            len(candidate_matches),
            len(resolved_matches),
            len(review_items),
        )

        return candidate_matches, resolved_matches, review_items

    def process(
        self,
        file_input: Union[str, Path, BinaryIO, io.BytesIO, pd.DataFrame],
        filename: Optional[str] = None,
    ) -> ProcessingResult:
        """Executes the complete ingestion, standardization, and resolution pipeline.

        Args:
            file_input: File path, stream, or pandas DataFrame.
            filename: Optional filename or identifier.

        Returns:
            ProcessingResult: Comprehensive result container.
        """
        # Step 1 & 2: Ingest and baseline clean
        ingestion_res = self.ingestion_service.ingest(file_input, filename=filename)
        df_raw = ingestion_res.df

        # Step 3: Schema Standardization
        standard_res = self.standardizer.standardize(df_raw)
        df_std = standard_res.standardized_df
        entity_det = standard_res.entity_detection

        # Step 4 & 5: Entity Resolution (Only when applicable)
        candidate_matches: List[Dict[str, Any]] = []
        resolved_matches: List[Dict[str, Any]] = []
        review_items: List[Dict[str, Any]] = []
        unique_entities: List[str] = []

        if entity_det.has_entity_field and entity_det.detected_entity_column:
            entity_col = entity_det.detected_entity_column
            unique_entities = self._extract_unique_entities(df_std, entity_col)

            # Build local taxon ID lookup if present in dataset
            taxon_map = None
            if "taxon_id" in df_std.columns:
                taxon_map = (
                    df_std[[entity_col, "taxon_id"]]
                    .dropna()
                    .drop_duplicates(subset=[entity_col])
                    .set_index(entity_col)["taxon_id"]
                    .to_dict()
                )

            candidate_matches, resolved_matches, review_items = self._resolve_unique_entities(
                unique_entities=unique_entities,
                taxon_id_map=taxon_map,
            )
            pipeline_status = "COMPLETED"
        else:
            pipeline_status = "NOT_APPLICABLE"
            logger.info("Dataset profile '%s' does not require entity resolution.", standard_res.detected_profile)

        # Step 6: Data Quality Summary
        data_quality_summary = {
            "row_count": ingestion_res.num_rows,
            "column_count": ingestion_res.num_cols,
            "missing_values": ingestion_res.missing_value_counts,
            "duplicate_count": ingestion_res.duplicate_row_count,
            "detected_entity_field": entity_det.detected_entity_column,
            "unique_entity_count": len(unique_entities),
            "processing_status": pipeline_status,
            "quality_observations": ingestion_res.quality_observations,
        }

        # Step 7: Processing Summary
        processing_summary = {
            "detected_profile": standard_res.detected_profile,
            "mapped_columns_count": len(standard_res.mapped_columns),
            "unmapped_columns_count": len(standard_res.unmapped_columns),
            "entity_resolution_status": entity_det.entity_resolution_status,
            "candidates_count": len(candidate_matches),
            "resolved_matches_count": len(resolved_matches),
            "review_items_count": len(review_items),
        }

        return ProcessingResult(
            dataset_metadata=ingestion_res.to_metadata_dict(),
            standardized_columns=list(df_std.columns),
            entity_field=entity_det.detected_entity_column,
            entity_type=entity_det.entity_type,
            unique_entity_count=len(unique_entities),
            candidate_matches=candidate_matches,
            resolved_matches=resolved_matches,
            review_items=review_items,
            data_quality_summary=data_quality_summary,
            processing_summary=processing_summary,
            standardized_df=df_std,
        )
