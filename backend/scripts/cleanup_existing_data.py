"""Database and storage cleanup script for OceanBio.

Deletes existing sample datasets, observations, matches, and uploaded files.
Preserves all 198 taxonomy reference entries, all user accounts, and database schema.
"""

import sys
import os
import shutil
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.db.session import SessionLocal
from app.models.dataset import Dataset
from app.models.ocean_observation import OceanObservation
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.entity_match import EntityMatch
from app.models.verification_history import VerificationHistory
from app.models.marine_entity import MarineEntity
from app.models.taxonomy_reference import TaxonomyReference
from app.models.user import User

def cleanup():
    db = SessionLocal()
    print("=== OCEANBIO DATA CLEANUP ===")

    # 1. Inspect existing state
    datasets = db.query(Dataset).all()
    dataset_ids = [d.id for d in datasets]
    dataset_filenames = [d.file_name for d in datasets if d.file_name]
    print(f"Existing Datasets ({len(datasets)}): {[(d.id, d.dataset_name) for d in datasets]}")

    tax_count_initial = db.query(TaxonomyReference).count()
    user_count_initial = db.query(User).count()
    print(f"Taxonomy references before cleanup: {tax_count_initial}")
    print(f"User accounts before cleanup: {user_count_initial}")

    # 2. Delete verification history
    vh_deleted = db.query(VerificationHistory).delete()
    print(f"Deleted VerificationHistory records: {vh_deleted}")

    # 3. Delete entity matches
    em_deleted = db.query(EntityMatch).delete()
    print(f"Deleted EntityMatch records: {em_deleted}")

    # 4. Delete observations
    ocean_deleted = db.query(OceanObservation).delete()
    bio_deleted = db.query(BiodiversityObservation).delete()
    print(f"Deleted OceanObservation records: {ocean_deleted}")
    print(f"Deleted BiodiversityObservation records: {bio_deleted}")

    # 5. Delete dataset records
    ds_deleted = db.query(Dataset).delete()
    print(f"Deleted Dataset records: {ds_deleted}")

    # 6. Delete user-generated canonical entities that are not part of taxonomy references
    # Taxonomy references have scientificName which corresponds to canonical_name
    tax_names = {t.scientific_name.strip().lower() for t in db.query(TaxonomyReference).all() if t.scientific_name}
    orphaned_entities = db.query(MarineEntity).all()
    me_deleted = 0
    for me in orphaned_entities:
        # If the canonical name is not in the shared taxonomy reference table, delete it
        if me.canonical_name.strip().lower() not in tax_names:
            db.delete(me)
            me_deleted += 1
    print(f"Deleted orphaned MarineEntity records: {me_deleted}")

    db.commit()

    # 7. Physical files cleanup from data/raw
    raw_dir = backend_dir.parent / "data" / "raw"
    files_to_remove = [
        "cfdcfaae_occurrence.csv",
        "water.csv",
        "cdea41c0_oceanbio_sample_biodiversity.csv",
        "e177a1e2_01_oceanographic.csv",
        "cf7e7264_02_fisheries.csv",
        "969b4e07_03_biodiversity_occurrences.csv",
        "c35f0dd5_04_edna_metadata.csv",
        "2dfdf10d_nbfgr_collection.csv",
        "3f0249fa_california_synthetic.csv",
        "4177af1d_california_ocean.csv",
        "49e1102d_calcofi_live_verify.csv",
        "536247c2_california_ocean.csv",
        "59292f68_failing_run.csv",
        "5984c13b_nbfgr_collection.csv",
        "658ee49a_hydro_survey.xlsx",
        "6ac983bb_failing_run.csv",
        "74c66728_hydro_survey.xlsx",
        "99801b88_hydro_survey.xlsx",
        "a3bdea54_calcofi_live_verify.csv",
        "b81dc986_failing_run.csv",
        "cc16f093_failing_run.csv",
        "d119b543_california_ocean.csv",
        "e7fef69b_california_ocean.csv",
        "ea02f3d3_nbfgr_collection.csv",
        "f424b492_hydro_survey.xlsx",
        "f63cad0a_nbfgr_collection.csv",
    ]
    removed_files_count = 0
    for fname in files_to_remove:
        fpath = raw_dir / fname
        if fpath.exists():
            if fpath.is_dir():
                shutil.rmtree(fpath, ignore_errors=True)
            else:
                fpath.unlink(missing_ok=True)
            removed_files_count += 1
            print(f"Removed physical file: {fname}")

    print(f"Total physical files removed: {removed_files_count}")

    # 8. Post-cleanup verification
    final_ds = db.query(Dataset).count()
    final_ocean = db.query(OceanObservation).count()
    final_bio = db.query(BiodiversityObservation).count()
    final_em = db.query(EntityMatch).count()
    final_tax = db.query(TaxonomyReference).count()
    final_users = db.query(User).count()

    print("\n--- POST-CLEANUP VERIFICATION ---")
    print(f"Datasets: {final_ds} (Expected: 0)")
    print(f"Ocean Observations: {final_ocean} (Expected: 0)")
    print(f"Biodiversity Observations: {final_bio} (Expected: 0)")
    print(f"Entity Matches: {final_em} (Expected: 0)")
    print(f"Taxonomy References: {final_tax} (Expected: {tax_count_initial} == 198)")
    print(f"User Accounts: {final_users} (Expected: {user_count_initial})")

    assert final_ds == 0, "Datasets must be 0"
    assert final_ocean == 0, "Ocean observations must be 0"
    assert final_bio == 0, "Biodiversity observations must be 0"
    assert final_em == 0, "Entity matches must be 0"
    assert final_tax == 198, "All 198 taxonomy references must remain"
    assert final_users == user_count_initial, "User accounts must remain"

    print("\n>> CLEANUP COMPLETED AND VERIFIED SUCCESSFULLY.")
    db.close()

if __name__ == "__main__":
    cleanup()
