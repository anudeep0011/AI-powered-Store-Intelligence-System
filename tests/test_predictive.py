# test_predictive.py
#
# PROMPT: Write unit tests using pytest for a predictive analytics retail service.
# The tests must validate: (1) correct calculation of propensity scores based on zone enter events
# at cash counters and staff status exclusions, (2) cold start behavior returning a default trained status,
# (3) spatiotemporal attribution linking a visitor's cash counter visit to a POS invoice inside a 5-minute window,
# and (4) model training executing a Random Forest Regressor fit and returning non-empty feature importances.
#
# CHANGES MADE:
# 1. Used isolated in-memory SQLite instances to verify model training database queries.
# 2. Anchored POS transactions and event timestamps to align precisely.
# 3. Asserted exact propensity scores and spend values matching expected calculations.

import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, EventModel, POSTransactionModel
from app.predictive_analytics import calculate_propensity, train_predictive_model

TEST_DATABASE_URL = "sqlite:///:memory:"

@pytest.fixture
def db_session():
    engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

def test_propensity_calculations():
    # Case 1: Zone Entered at Billing by Customer -> 0.5 + 0.3 + 0.1 = 0.9
    assert calculate_propensity("zone_entered", "cam5_billing", False) == 0.9
    
    # Case 2: Zone Entered at Aisle by Customer -> 0.5 + 0.1 = 0.6
    assert calculate_propensity("zone_entered", "cam1_aisle", False) == 0.6
    
    # Case 3: Zone Entered at Billing by Staff -> 0.5 + 0.3 = 0.8
    assert calculate_propensity("zone_entered", "cam5_billing", True) == 0.8
    
    # Case 4: Entry event by Customer -> 0.5 + 0.1 = 0.6
    assert calculate_propensity("entry", "cam1", False) == 0.6

def test_cold_start_model_training(db_session):
    res = train_predictive_model("ST1008", db_session)
    assert res["status"] == "COLD_START"
    assert "avg_propensity" in res["feature_importances"]
    assert res["avg_target_spend"] == 0.0
    assert len(res["predictions"]) == 0

def test_spatiotemporal_attribution_and_training(db_session):
    base_time = datetime(2026, 4, 10, 12, 0, 0, tzinfo=timezone.utc)
    
    # Ingest 1 customer who visits billing counter and triggers a transaction
    # Ingest 1 customer who visits billing counter but triggers NO transaction
    # Ingest 1 customer who doesn't visit billing counter
    
    events = [
        # VIS_BUYER events
        EventModel(
            event_id="e1", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_BUYER",
            event_type="ENTRY", timestamp=base_time, confidence=0.9, is_staff=False,
            propensity_score=0.6, metadata_json={"gender_pred": "F", "age_pred": 28.0}
        ),
        EventModel(
            event_id="e2", store_id="ST1008", camera_id="CAM_5", visitor_id="VIS_BUYER",
            event_type="ZONE_ENTER", zone_id="BILLING_COUNTER", timestamp=base_time + timedelta(minutes=2),
            confidence=0.9, is_staff=False, propensity_score=0.9, metadata_json={"gender_pred": "F", "age_pred": 28.0}
        ),
        # VIS_LOOKER events
        EventModel(
            event_id="e3", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_LOOKER",
            event_type="ENTRY", timestamp=base_time + timedelta(minutes=10), confidence=0.9, is_staff=False,
            propensity_score=0.6, metadata_json={"gender_pred": "M", "age_pred": 35.0}
        ),
        EventModel(
            event_id="e4", store_id="ST1008", camera_id="CAM_5", visitor_id="VIS_LOOKER",
            event_type="ZONE_ENTER", zone_id="BILLING_COUNTER", timestamp=base_time + timedelta(minutes=12),
            confidence=0.9, is_staff=False, propensity_score=0.9, metadata_json={"gender_pred": "M", "age_pred": 35.0}
        ),
        # VIS_AISLE events (never goes to billing)
        EventModel(
            event_id="e5", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_AISLE",
            event_type="ENTRY", timestamp=base_time + timedelta(minutes=20), confidence=0.9, is_staff=False,
            propensity_score=0.6, metadata_json={"gender_pred": "F", "age_pred": 42.0}
        )
    ]
    for e in events:
        db_session.add(e)
        
    # Ingest 1 POS transaction matching VIS_BUYER billing window (enters billing at 12:02, transaction at 12:05)
    txn = POSTransactionModel(
        transaction_id="ST1008_TXN_0001", store_id="ST1008",
        timestamp=base_time + timedelta(minutes=5), basket_value_inr=350.00
    )
    db_session.add(txn)
    db_session.commit()
    
    res = train_predictive_model("ST1008", db_session)
    
    assert res["status"] == "TRAINED"
    assert "avg_propensity" in res["feature_importances"]
    assert "event_count" in res["feature_importances"]
    assert res["avg_target_spend"] > 0.0
    
    # Check predictions for our real visitors
    predictions = {p["visitor_id"]: p for p in res["predictions"]}
    
    assert "VIS_BUYER" in predictions
    assert "VIS_LOOKER" in predictions
    assert "VIS_AISLE" in predictions
    
    # VIS_BUYER should have actual_spend = 350.0
    assert predictions["VIS_BUYER"]["actual_spend"] == 350.0
    # VIS_LOOKER and VIS_AISLE should have actual_spend = 0.0
    assert predictions["VIS_LOOKER"]["actual_spend"] == 0.0
    assert predictions["VIS_AISLE"]["actual_spend"] == 0.0
    
    # Feature importances must sum to approximately 1.0
    assert 0.99 <= sum(res["feature_importances"].values()) <= 1.01

@pytest.mark.asyncio
async def test_collab_data_ingestion_and_modeling(db_session):
    import json
    import os
    import uuid
    from app.ingestion import process_ingestion
    
    # Path to collab jsonl files
    base_dir = os.path.dirname(os.path.abspath(__file__))
    jsonl_path = os.path.join(base_dir, "../fromCollab/submission_events.jsonl")
    if not os.path.exists(jsonl_path):
        jsonl_path = os.path.join(base_dir, "../fromCollab/submission_events (1)_new.jsonl")
        
    assert os.path.exists(jsonl_path), f"Collab event file not found at {jsonl_path}"
    
    # Read and parse lines
    events = []
    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                events.append(json.loads(line))
                
    # Format events to fit our schema mapping
    formatted_events = []
    for ev in events:
        evt_type = ev.get("event_type", "ENTRY").upper()
        visitor_id = ev.get("id_token") or ev.get("track_id")
        if visitor_id is None:
            visitor_id = "VIS_UNKNOWN"
        else:
            visitor_id = str(visitor_id)
            
        store_id = ev.get("store_id") or ev.get("store_code") or "ST1076"
        if store_id == "store_1076" or store_id == "ST1076":
            store_id = "ST1076"
            
        timestamp = ev.get("event_timestamp") or ev.get("event_time") or "2026-03-08T18:10:00Z"
        
        metadata = {}
        for k, v in ev.items():
            if k not in ["event_id", "store_id", "camera_id", "visitor_id", "event_type", "timestamp", "confidence", "propensity_score", "is_staff"]:
                metadata[k] = v
                
        formatted_events.append({
            "event_id": ev.get("event_id") or str(uuid.uuid4()),
            "store_id": store_id,
            "camera_id": ev.get("camera_id") or "CAM_1",
            "visitor_id": visitor_id,
            "event_type": evt_type,
            "timestamp": timestamp,
            "zone_id": ev.get("zone_id"),
            "dwell_ms": int(ev.get("dwell_ms") or (ev.get("wait_seconds") or 0) * 1000),
            "is_staff": bool(ev.get("is_staff", False)),
            "confidence": ev.get("confidence") or 0.95,
            "propensity_score": ev.get("propensity_score"),
            "metadata": metadata
        })
        
    payload = {"events": formatted_events}
    ingest_out = await process_ingestion(payload, db_session)
    
    assert ingest_out["accepted"] > 0
    assert ingest_out["rejected"] == 0
    
    # Check database counts
    db_events = db_session.query(EventModel).filter(EventModel.store_id == "ST1076").all()
    assert len(db_events) == len(events)
    
    # Seed mock POS transaction for ST1076 to enable full spatiotemporal mapping
    mock_txn = POSTransactionModel(
        transaction_id="ST1076_TXN_TEST1", store_id="ST1076",
        timestamp=datetime.fromtimestamp(1772993415120/1000.0, tz=timezone.utc), basket_value_inr=500.0
    )
    db_session.add(mock_txn)
    db_session.commit()
    
    model_res = train_predictive_model("ST1076", db_session)
    assert model_res["status"] == "TRAINED"
    assert len(model_res["predictions"]) > 0
    assert "avg_propensity" in model_res["feature_importances"]
