"""Reprocess and normalize datasets 4, 5, 6, 7 with updated schema standardization.

Preserves datasets 1 (NBFGR), 2 (CalCOFI 337k), 3 (Sample Bio) without touching them.
"""

import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import sys
from pathlib import Path

# Add backend directory to path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.db.session import SessionLocal
from app.models.dataset import Dataset
from app.models.ocean_observation import OceanObservation
from app.models.biodiversity_observation import BiodiversityObservation
from app.services.processing_pipeline import DataProcessingPipeline
from app.services.database_persistence import DatabasePersistenceService

def main():
    db = SessionLocal()
    pipeline = DataProcessingPipeline()
    persistence = DatabasePersistenceService()

    targets = [
        (4, backend_dir.parent / "data" / "raw" / "e177a1e2_01_oceanographic.csv", "01 oceanographic", "oceanographic"),
        (5, backend_dir.parent / "data" / "raw" / "cf7e7264_02_fisheries.csv", "02 fisheries", "fisheries"),
        (6, backend_dir.parent / "data" / "raw" / "969b4e07_03_biodiversity_occurrences.csv", "03 biodiversity occurrences", "biodiversity"),
        (7, backend_dir.parent / "data" / "raw" / "c35f0dd5_04_edna_metadata.csv", "04 edna metadata", "molecular"),
    ]

    for ds_id, file_path, ds_name, expected_type in targets:
        print(f"\nProcessing Dataset {ds_id} ({ds_name}) from {file_path.name}...")
        dataset = db.query(Dataset).filter(Dataset.id == ds_id).first()
        if not dataset:
            print(f"Dataset {ds_id} not found in database, skipping.")
            continue

        # 1. Clean existing observations for this dataset
        del_ocean = db.query(OceanObservation).filter(OceanObservation.dataset_id == ds_id).delete()
        del_bio = db.query(BiodiversityObservation).filter(BiodiversityObservation.dataset_id == ds_id).delete()
        db.flush()
        print(f"Cleared previous records for Dataset {ds_id}: deleted {del_ocean} ocean, {del_bio} bio.")

        # 2. Process with updated pipeline
        result = pipeline.process(str(file_path), filename=file_path.name)
        print(f"Pipeline finished: profile={result.processing_summary.get('detected_profile')}, rows={len(result.standardized_df)}")

        # 3. Persist observations, entities, and matches
        summary = persistence.persist_processing_result(
            session=db,
            dataset=dataset,
            result=result,
            source_name=dataset.dataset_name,
        )
        dataset.row_count = len(result.standardized_df)
        dataset.column_count = len(result.standardized_columns)
        dataset.data_type = expected_type
        dataset.processing_status = "COMPLETED"
        db.commit()
        print(f"Persisted Dataset {ds_id}: data_type={dataset.data_type}, summary={summary}")

    print("\nRunning backfill_canonical_entities...")
    bf_summary = persistence.backfill_canonical_entities(db)
    print(f"Backfill summary: {bf_summary}")

    # Verify counts
    print("\n=== FINAL DATASET STATE ===")
    for ds in db.query(Dataset).all():
        ocean_c = db.query(OceanObservation).filter(OceanObservation.dataset_id == ds.id).count()
        bio_c = db.query(BiodiversityObservation).filter(BiodiversityObservation.dataset_id == ds.id).count()
        print(f"ID={ds.id} | Name={ds.dataset_name} | Type={ds.data_type} | Rows={ds.row_count} | OceanObs={ocean_c} | BioObs={bio_c}")

    db.close()

if __name__ == "__main__":
    main()
