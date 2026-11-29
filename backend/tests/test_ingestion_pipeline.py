"""Unit tests for dataset ingestion, schema standardization, and data processing pipeline.

Tests:
1. CSV ingestion & metadata extraction
2. Excel ingestion & metadata extraction
3. Oceanographic schema standardization (no longitude invented, negatives preserved)
4. NBFGR schema standardization (Darwin Core to canonical fields)
5. Entity field detection
6. No-entity-field behavior (NOT_APPLICABLE)
7. Unique entity extraction & deduplication
8. Oceanographic pipeline execution without entity resolution
9. Species pipeline execution with benchmark cases & local/mocked taxonomy
10. ProcessingResult structure verification
"""

import os
import sys
import io
import unittest
from unittest.mock import MagicMock
import pandas as pd
import numpy as np

# Ensure backend root is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.services.dataset_ingestion import DatasetIngestionService, IngestionResult
from app.services.schema_standardizer import (
    SchemaStandardizer,
    StandardizationResult,
    detect_entity_field,
    EntityDetectionResult,
)
from app.services.processing_pipeline import DataProcessingPipeline, ProcessingResult
from app.entity_resolution.resolver import (
    EntityResolver,
    DECISION_MATCH,
    DECISION_NEEDS_VERIFICATION,
)


class TestIngestionPipeline(unittest.TestCase):

    def setUp(self):
        self.ingestion_service = DatasetIngestionService()
        self.standardizer = SchemaStandardizer()

    def test_01_csv_ingestion_and_metadata(self):
        """Test CSV file loading and structural metadata extraction."""
        csv_content = (
            "Sta_ID,Date,Lat_Deg,T_degC,Salnty\n"
            "001.0,2023-01-15,32.5,-0.5,34.2\n"
            "002.0,2023-01-16,32.6,14.2,34.5\n"
            "002.0,2023-01-16,32.6,14.2,34.5\n"  # Exact duplicate
        )
        stream = io.BytesIO(csv_content.encode("utf-8"))
        res: IngestionResult = self.ingestion_service.ingest(stream, filename="ocean_samples.csv")

        self.assertEqual(res.num_rows, 3)
        self.assertEqual(res.num_cols, 5)
        self.assertEqual(res.duplicate_row_count, 1)
        self.assertEqual(res.file_type, "csv")
        self.assertIn("Sta_ID", res.column_names)
        self.assertEqual(res.missing_value_counts["T_degC"], 0)
        # Verify negative measurement was preserved
        self.assertEqual(res.df["T_degC"].iloc[0], -0.5)

    def test_02_excel_ingestion(self):
        """Test Excel (.xlsx) file loading and metadata extraction."""
        df_orig = pd.DataFrame({
            "station_id": ["A1", "B2"],
            "depth_m": [10.0, 50.0],
            "salinity": [34.1, 35.2],
        })
        buffer = io.BytesIO()
        df_orig.to_excel(buffer, index=False)
        buffer.seek(0)

        res: IngestionResult = self.ingestion_service.ingest(buffer, filename="survey.xlsx")
        self.assertEqual(res.num_rows, 2)
        self.assertEqual(res.num_cols, 3)
        self.assertEqual(res.file_type, "xlsx")
        self.assertEqual(list(res.df["station_id"]), ["A1", "B2"])

    def test_03_oceanographic_schema_standardization(self):
        """Test Oceanographic dataset schema standardization:
        - Mappings match specifications
        - Quarter is unchanged
        - Longitude is NOT invented
        - Negative nutrient/temp values are preserved
        """
        ocean_df = pd.DataFrame({
            "Sta_ID": ["001.0-050.0"],
            "Date": ["2020-04-12"],
            "Lat_Deg": [33.5],
            "Depthm": [100],
            "Zone": ["Coastal"],
            "T_degC": [-1.2],  # Sub-zero temp
            "PO4uM": [1.4],
            "SiO3uM": [12.0],
            "NO2uM": [0.05],
            "NO3uM": [-0.02],  # Negative sensor measurement
            "Salnty": [33.8],
            "O2ml_L": [5.6],
            "Quarter": [2],
        })

        result: StandardizationResult = self.standardizer.standardize(ocean_df)
        std_cols = list(result.standardized_df.columns)

        self.assertIn("station_id", std_cols)
        self.assertIn("event_date", std_cols)
        self.assertIn("latitude", std_cols)
        self.assertIn("depth_m", std_cols)
        self.assertIn("marine_zone", std_cols)
        self.assertIn("temperature_c", std_cols)
        self.assertIn("phosphate_um", std_cols)
        self.assertIn("silicate_um", std_cols)
        self.assertIn("nitrite_um", std_cols)
        self.assertIn("nitrate_um", std_cols)
        self.assertIn("salinity", std_cols)
        self.assertIn("oxygen_ml_l", std_cols)
        self.assertIn("Quarter", std_cols)  # Quarter unchanged

        # Crucial check: longitude must NOT be invented
        self.assertNotIn("longitude", std_cols)
        self.assertNotIn("decimalLongitude", std_cols)

        # Scientific values preserved
        self.assertEqual(result.standardized_df["temperature_c"].iloc[0], -1.2)
        self.assertEqual(result.standardized_df["nitrate_um"].iloc[0], -0.02)

    def test_04_nbfgr_schema_standardization(self):
        """Test NBFGR Darwin Core schema standardization."""
        nbfgr_df = pd.DataFrame({
            "id": ["NBFGR_001"],
            "eventDate": ["2018-09-22"],
            "verbatimLocality": ["Arabian Sea off Kochi"],
            "minimumDepthInMeters": [20.0],
            "maximumDepthInMeters": [45.0],
            "decimalLatitude": [9.93],
            "decimalLongitude": [76.26],
            "coordinateUncertaintyInMeters": [100.0],
            "scientificNameID": ["urn:lsid:marinespecies.org:taxname:217936"],
            "scientificName": ["Ostichthys acanthorhinus"],
            "associatedSequences": ["NCBI:MK123456"],
            "institutionCode": ["NBFGR"],  # Extra column preserved
        })

        result = self.standardizer.standardize(nbfgr_df)
        std_cols = list(result.standardized_df.columns)

        self.assertIn("record_id", std_cols)
        self.assertIn("event_date", std_cols)
        self.assertIn("verbatim_locality", std_cols)
        self.assertIn("min_depth_m", std_cols)
        self.assertIn("max_depth_m", std_cols)
        self.assertIn("latitude", std_cols)
        self.assertIn("longitude", std_cols)
        self.assertIn("coordinate_uncertainty_m", std_cols)
        self.assertIn("taxon_id", std_cols)
        self.assertIn("species_name", std_cols)
        self.assertIn("sequence_link", std_cols)
        self.assertIn("institutionCode", std_cols)  # Unmapped column preserved

    def test_05_entity_field_detection(self):
        """Test detection of various equivalent biological entity field names."""
        for col_name in ["species_name", "scientificName", "scientific_name", "species", "taxon_name"]:
            test_df = pd.DataFrame({col_name: ["Gadus morhua", "Salmo salar", "Gadus morhua"]})
            det = detect_entity_field(test_df)
            self.assertTrue(det.has_entity_field)
            self.assertEqual(det.detected_entity_column, col_name)
            self.assertEqual(det.entity_type, "species")
            self.assertEqual(det.unique_entity_count, 2)
            self.assertEqual(det.entity_resolution_status, "APPLICABLE")

    def test_06_no_entity_field_behavior(self):
        """Test entity field detection when no biological entity column exists."""
        ocean_df = pd.DataFrame({
            "station_id": ["ST_1", "ST_2"],
            "temperature_c": [15.2, 14.8],
            "salinity": [34.5, 34.6],
        })
        det = detect_entity_field(ocean_df)
        self.assertFalse(det.has_entity_field)
        self.assertIsNone(det.detected_entity_column)
        self.assertIsNone(det.entity_type)
        self.assertEqual(det.unique_entity_count, 0)
        self.assertEqual(det.entity_resolution_status, "NOT_APPLICABLE")

    def test_07_unique_entity_extraction(self):
        """Test unique entity extraction deduplicates repeated species before AI processing."""
        pipeline = DataProcessingPipeline()
        df = pd.DataFrame({
            "species_name": [
                "Gadus morhua",
                "Salmo salar",
                "Gadus morhua",
                "Thunnus thynnus",
                "Salmo salar",
                None,
                "  ",
            ]
        })
        unique = pipeline._extract_unique_entities(df, "species_name")
        self.assertEqual(len(unique), 3)
        self.assertEqual(sorted(unique), ["Gadus morhua", "Salmo salar", "Thunnus thynnus"])

    def test_08_oceanographic_pipeline_execution(self):
        """Test end-to-end pipeline execution on Oceanographic data (no species resolution)."""
        ocean_df = pd.DataFrame({
            "Sta_ID": ["001.0", "002.0"],
            "T_degC": [12.4, -0.8],
            "Salnty": [34.1, 33.9],
            "NO3uM": [-0.01, 15.2],
        })

        pipeline = DataProcessingPipeline()
        result: ProcessingResult = pipeline.process(ocean_df, filename="california_current.csv")

        self.assertEqual(result.processing_summary["entity_resolution_status"], "NOT_APPLICABLE")
        self.assertEqual(len(result.candidate_matches), 0)
        self.assertEqual(len(result.resolved_matches), 0)
        self.assertEqual(len(result.review_items), 0)
        self.assertIn("temperature_c", result.standardized_columns)
        self.assertIn("station_id", result.standardized_columns)

        # Verify negative values are preserved in the standardized DataFrame
        self.assertEqual(result.standardized_df["temperature_c"].iloc[1], -0.8)
        self.assertEqual(result.standardized_df["nitrate_um"].iloc[0], -0.01)

    def test_09_pipeline_with_species_benchmark_dataset(self):
        """Test pipeline entity resolution with benchmark pairs:
        1. Ostichthys acanthorhinus <-> Ostichthys acanthurhinus (same taxon_id -> MATCH)
        2. Pterygotrigla hemisticta <-> Pterygotrigla hemistica (different taxon_id -> NEEDS_TAXONOMY_VERIFICATION)
        Mocked/local taxonomy evidence ensures NO live WoRMS calls are made.
        """
        species_df = pd.DataFrame({
            "scientificName": [
                "Ostichthys acanthorhinus",
                "Ostichthys acanthurhinus",
                "Pterygotrigla hemisticta",
                "Pterygotrigla hemistica",
            ],
            "scientificNameID": [
                "urn:lsid:marinespecies.org:taxname:217936",
                "urn:lsid:marinespecies.org:taxname:217936",  # Same taxon ID
                "urn:lsid:marinespecies.org:taxname:123456",
                "urn:lsid:marinespecies.org:taxname:654321",  # Different taxon IDs
            ],
            "locality": ["Arabian Sea", "Arabian Sea", "Bay of Bengal", "Bay of Bengal"],
        })

        # Inject a mock taxonomy verifier to guarantee no live API calls
        mock_verifier = MagicMock()
        mock_verifier.verify_species_name.return_value = {
            "verification_status": "UNAVAILABLE"
        }

        pipeline = DataProcessingPipeline(
            taxonomy_verifier=mock_verifier,
            candidate_similarity_cutoff=0.60,
        )

        result: ProcessingResult = pipeline.process(species_df, filename="nbfgr_sample.csv")

        self.assertEqual(result.processing_summary["entity_resolution_status"], "APPLICABLE")
        self.assertEqual(result.unique_entity_count, 4)

        # Check Ostichthys match
        ostichthys_matches = [
            m for m in result.candidate_matches
            if "Ostichthys acanthorhinus" in (m["entity_1"], m["entity_2"])
            and "Ostichthys acanthurhinus" in (m["entity_1"], m["entity_2"])
        ]
        self.assertEqual(len(ostichthys_matches), 1)
        self.assertEqual(ostichthys_matches[0]["decision"], DECISION_MATCH)
        self.assertAlmostEqual(ostichthys_matches[0]["combined_score"], 0.933319, places=2)

        # Check Pterygotrigla review item
        pterygotrigla_matches = [
            m for m in result.candidate_matches
            if "Pterygotrigla hemisticta" in (m["entity_1"], m["entity_2"])
            and "Pterygotrigla hemistica" in (m["entity_1"], m["entity_2"])
        ]
        self.assertEqual(len(pterygotrigla_matches), 1)
        self.assertEqual(pterygotrigla_matches[0]["decision"], DECISION_NEEDS_VERIFICATION)
        self.assertAlmostEqual(pterygotrigla_matches[0]["combined_score"], 0.979977, places=2)

        # Ensure Ostichthys is in resolved_matches and Pterygotrigla is in review_items
        self.assertTrue(any(m["entity_1"] == "Ostichthys acanthorhinus" or m["entity_2"] == "Ostichthys acanthorhinus" for m in result.resolved_matches))
        self.assertTrue(any(m["entity_1"] == "Pterygotrigla hemisticta" or m["entity_2"] == "Pterygotrigla hemisticta" for m in result.review_items))

    def test_10_processing_result_structure(self):
        """Test that ProcessingResult includes all requested fields and serializes cleanly."""
        pipeline = DataProcessingPipeline()
        df = pd.DataFrame({"species_name": ["Gadus morhua"], "catch_kg": [100]})
        result: ProcessingResult = pipeline.process(df, filename="simple.csv")

        # Required fields check
        self.assertIsNotNone(result.dataset_metadata)
        self.assertIsNotNone(result.standardized_columns)
        self.assertEqual(result.entity_field, "species_name")
        self.assertEqual(result.entity_type, "species")
        self.assertEqual(result.unique_entity_count, 1)
        self.assertIsInstance(result.candidate_matches, list)
        self.assertIsInstance(result.resolved_matches, list)
        self.assertIsInstance(result.review_items, list)
        self.assertIn("processing_status", result.data_quality_summary)
        self.assertIn("detected_profile", result.processing_summary)

        # Serialization check
        res_dict = result.to_dict(include_dataframe=True)
        self.assertIn("dataset_metadata", res_dict)
        self.assertIn("preview_rows", res_dict)
        self.assertIn("data_quality_summary", res_dict)


if __name__ == "__main__":
    unittest.main()
