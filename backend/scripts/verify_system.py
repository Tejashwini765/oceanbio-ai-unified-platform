"""Comprehensive End-to-End System Verification for OceanBio Platform."""

import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.db.session import SessionLocal
from app.models.dataset import Dataset
from app.models.ocean_observation import OceanObservation
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.marine_entity import MarineEntity
from app.models.entity_match import EntityMatch
from app.models.user import User
from app.services.marine_query_service import MarineQueryService

def test_system():
    db = SessionLocal()
    qs = MarineQueryService()
    print("=== OCEANBIO SYSTEM VERIFICATION ===")

    # 1. Dataset domain integrity
    print("\n--- 1. Datasets Domain Verification ---")
    datasets = db.query(Dataset).order_by(Dataset.id).all()
    assert len(datasets) >= 7, f"Expected at least 7 datasets, found {len(datasets)}"
    for ds in datasets:
        ocean_cnt = db.query(OceanObservation).filter_by(dataset_id=ds.id).count()
        bio_cnt = db.query(BiodiversityObservation).filter_by(dataset_id=ds.id).count()
        print(f"Dataset {ds.id}: '{ds.dataset_name}' | Type: {ds.data_type} | Ocean Obs: {ocean_cnt} | Bio Obs: {bio_cnt}")
        if ds.id == 4:
            assert ds.data_type == "oceanographic" and ocean_cnt == 40 and bio_cnt == 0
        elif ds.id == 5:
            assert ds.data_type == "fisheries" and ocean_cnt == 0 and bio_cnt == 40
        elif ds.id == 6:
            assert ds.data_type == "biodiversity" and ocean_cnt == 0 and bio_cnt == 40
        elif ds.id == 7:
            assert ds.data_type == "molecular" and ocean_cnt == 0 and bio_cnt == 40

    print(">> Dataset domain integrity: PASSED")

    # 2. Oceanographic Longitude and Physical Parameters
    print("\n--- 2. Oceanographic Parameters Verification ---")
    ocean_rec = db.query(OceanObservation).filter(OceanObservation.dataset_id == 4).first()
    assert ocean_rec is not None
    assert ocean_rec.longitude is not None, "Dataset 4 ocean observation must have longitude populated"
    assert ocean_rec.temperature_c is not None
    assert ocean_rec.salinity is not None
    print(f"Station {ocean_rec.station_id}: Lat={ocean_rec.latitude}, Lon={ocean_rec.longitude}, Temp={ocean_rec.temperature_c}°C, Salinity={ocean_rec.salinity} PSU")
    
    # Verify CalCOFI does NOT have invented longitude
    calcofi_rec = db.query(OceanObservation).filter(OceanObservation.dataset_id == 2).first()
    assert calcofi_rec.longitude is None, "CalCOFI records must NOT invent longitude"
    print("CalCOFI longitude preservation: Correct (None)")
    print(">> Oceanographic parameter verification: PASSED")

    # 3. Canonical Marine Entities & Deduplication
    print("\n--- 3. Canonical Entities Verification ---")
    entity_count = db.query(MarineEntity).count()
    print(f"Total canonical marine entities: {entity_count}")
    assert entity_count > 0

    thunnus = db.query(MarineEntity).filter(MarineEntity.canonical_name.ilike("%Thunnus%")).all()
    print(f"Thunnus species in catalog: {[t.canonical_name for t in thunnus]}")
    assert len(thunnus) > 0
    print(">> Canonical entities verification: PASSED")

    # 4. Entity Resolution & Evidence
    print("\n--- 4. Entity Matches & Evidence Verification ---")
    matches, match_total = qs.list_matches(session=db, page=1, page_size=5)
    print(f"Total AI match evidence records: {match_total}")
    assert match_total > 0
    sample_match = matches[0]
    print(f"Sample Match: '{sample_match['entity_1_name']}' vs '{sample_match['entity_2_name']}'")
    print(f"  BERT: {sample_match['bert_score']} | Fuzzy: {sample_match['fuzzy_score']} | Combined: {sample_match['combined_score']} | Decision: {sample_match['decision']}")
    assert "bert_score" in sample_match and "fuzzy_score" in sample_match
    print(">> Entity matches verification: PASSED")

    # 5. Unified Search
    print("\n--- 5. Unified Search Verification ---")
    # Search species
    sp_items, sp_total = qs.unified_search(session=db, query="Thunnus", page=1, page_size=5)
    print(f"Search 'Thunnus': {sp_total} results found across entities and observations.")
    assert sp_total > 0

    # Search station
    st_items, st_total = qs.unified_search(session=db, query="ST-01", page=1, page_size=5)
    print(f"Search station 'ST-01': {st_total} results found.")
    assert st_total > 0

    # Search eDNA accession
    dna_items, dna_total = qs.unified_search(session=db, query="TEST-ACC", page=1, page_size=5)
    print(f"Search eDNA 'TEST-ACC': {dna_total} results found.")
    assert dna_total > 0
    print(">> Unified search verification: PASSED")

    # 6. User Scoping & Dataset Permissions
    print("\n--- 6. Security Scoping Verification ---")
    # Public datasets (all current are user_id=None) visible to researchers
    ds_public, pub_total = qs.list_datasets(session=db, page=1, page_size=20, user_id=999, is_admin=False)
    print(f"Public datasets visible to researcher (user_id=999): {pub_total}")
    assert pub_total >= 7
    print(">> Security scoping verification: PASSED")

    print("\n==========================================")
    print("ALL VERIFICATION SUITES COMPLETED SUCCESSFULLY!")
    print("==========================================")
    db.close()

if __name__ == "__main__":
    test_system()
