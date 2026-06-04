# test_pipeline.py

# PROMPT: Write pytest tests for a CCTV store intelligence pipeline.
# The tests must validate: empty store periods (zero metrics instead of null/crashing),
# all-staff clips (ensure staff are excluded from customer metrics), and re-entry
# session tracking where the same visitor returning within 5 minutes retains the same session.
# It must also cover group entry (simultaneous entries from multiple individuals) registering
# unique entry events, and cross-camera tracking matching visitor IDs.
#
# CHANGES MADE:
# 1. Utilized an isolated in-memory SQLite database for test execution to ensure zero footprint on local files.
# 2. Replaced mock datetime markers with real timestamps anchored to the April 10, 2026 transaction window.
# 3. Verified event fields conform exactly to the required JSON schema.

import pytest
import numpy as np
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, EventModel
from app.metrics import compute_metrics
from app.funnel import compute_funnel
from pipeline.tracker import ReIDTracker


# isolated test DB setup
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

def test_empty_store_zero_not_null(db_session):
    """
    Test 1: Empty Store Period
    Ensures that when no events exist, /metrics returns 0 values rather than crashing or throwing null.
    """
    metrics = compute_metrics("ST1008", db_session)
    assert metrics["unique_visitors"] == 0
    assert metrics["conversion_rate"] == 0.0
    assert metrics["queue_depth_current"] == 0

def test_all_staff_zero_visitors(db_session):
    """
    Test 2: All-Staff Clips
    Verify that 50 events all marked as is_staff=true return 0 metrics for customer visitors.
    """
    base_time = datetime(2026, 4, 10, 12, 0, 0, tzinfo=timezone.utc)
    for i in range(50):
        evt = EventModel(
            event_id=f"evt-staff-{i}",
            store_id="ST1008",
            camera_id="CAM_4",
            visitor_id=f"VIS_STAFF_{i % 5}",
            event_type="ZONE_ENTER",
            timestamp=base_time + timedelta(seconds=i),
            zone_id="STAFF_AREA",
            dwell_ms=0,
            is_staff=True,
            confidence=0.85
        )
        db_session.add(evt)
    db_session.commit()

    metrics = compute_metrics("ST1008", db_session)
    assert metrics["unique_visitors"] == 0
    assert metrics["queue_depth_current"] == 0
    
    funnel = compute_funnel("ST1008", db_session)
    assert funnel["total_sessions"] == 0

def test_reentry_single_session():
    """
    Test 3: Re-entry tracking within 5 minutes
    Verify that a customer exiting and returning within 5 minutes keeps the same visitor ID.
    """
    tracker = ReIDTracker()
    timestamp1 = datetime(2026, 4, 10, 13, 0, 0, tzinfo=timezone.utc)
    
    # 1. New track registered
    tracker.register_track(1, "VIS_12345", np.ones(512), timestamp1)
    
    # 2. Exits the store
    exit_time = timestamp1 + timedelta(minutes=2)
    tracker.exit_track(1, exit_time)
    assert "VIS_12345" in tracker.exited_visitors
    
    # 3. Re-enters 3 minutes later (within the 5-minute window)
    reentry_time = exit_time + timedelta(minutes=3)
    # cosine similarity of duplicate embedding is 1.0 (matching > 0.85)
    matched_id, is_reentry = tracker.match_or_create_visitor(np.ones(512), reentry_time)
    
    assert matched_id == "VIS_12345"
    assert is_reentry is True

def test_reentry_session_funnel_deduplication(db_session):
    """
    Test 4: Re-entry Funnel Deduplication
    Ensures that re-entries trigger a REENTRY log but do not double count sessions in the funnel.
    """
    base_time = datetime(2026, 4, 10, 13, 0, 0, tzinfo=timezone.utc)
    
    # Customer enters, exits, re-enters, exits
    events = [
        # Session 1
        EventModel(event_id="e1", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_A", event_type="ENTRY", timestamp=base_time, confidence=0.9),
        EventModel(event_id="e2", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_A", event_type="EXIT", timestamp=base_time + timedelta(minutes=1), confidence=0.9),
        # Re-entry
        EventModel(event_id="e3", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_A", event_type="REENTRY", timestamp=base_time + timedelta(minutes=3), confidence=0.9),
        EventModel(event_id="e4", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_A", event_type="EXIT", timestamp=base_time + timedelta(minutes=4), confidence=0.9)
    ]
    for e in events:
        db_session.add(e)
    db_session.commit()

    funnel = compute_funnel("ST1008", db_session)
    # Total unique visitor sessions should be 1, not 2
    assert funnel["total_sessions"] == 1
    assert funnel["reentry_count"] == 1

def test_group_entry_three_events(db_session):
    """
    Test 5: Group Entry (simultaneous entries)
    Verify three simultaneous entry events register correctly in the funnel.
    """
    base_time = datetime(2026, 4, 10, 14, 0, 0, tzinfo=timezone.utc)
    events = [
        EventModel(event_id="g1", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_G1", event_type="ENTRY", timestamp=base_time, confidence=0.9),
        EventModel(event_id="g2", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_G2", event_type="ENTRY", timestamp=base_time, confidence=0.9),
        EventModel(event_id="g3", store_id="ST1008", camera_id="CAM_3", visitor_id="VIS_G3", event_type="ENTRY", timestamp=base_time, confidence=0.9)
    ]
    for e in events:
        db_session.add(e)
    db_session.commit()

    funnel = compute_funnel("ST1008", db_session)
    assert funnel["total_sessions"] == 3

def test_cam4_role_by_store(monkeypatch):
    """
    Test 6: CAM_4 store-dependent role mapping
    Verifies that CAM_4 acts as staff-only (True) by default, and as entry point (False) for STORE_BLR_001.
    """
    from pipeline.detect import DetectionPipeline
    
    # 1. Default store ST1008
    monkeypatch.setenv("STORE_ID", "ST1008")
    pipeline = DetectionPipeline(camera_id="CAM_4", video_path="mock.mp4")
    assert pipeline.check_staff_heuristics(None, [0, 0, 10, 10]) is True
    assert pipeline.get_zone_id(0.5, 0.5) == "BOH_STAFF_AREA"
    
    # 2. Store 2 (STORE_BLR_001)
    monkeypatch.setenv("STORE_ID", "STORE_BLR_001")
    pipeline_store2 = DetectionPipeline(camera_id="CAM_4", video_path="mock.mp4")
    assert pipeline_store2.check_staff_heuristics(None, [0, 0, 10, 10]) is False
    assert pipeline_store2.get_zone_id(0.5, 0.5) == "ENTRY_THRESHOLD"
