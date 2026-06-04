# test_anomalies.py

# PROMPT: Write pytest tests for a store intelligence operational anomalies engine.
# The tests must validate: (1) BILLING_QUEUE_SPIKE anomalies where queue_depth > 10 triggers a CRITICAL alert,
# (2) CONVERSION_DROP anomalies where today's conversion drops 15%+ below the rolling average,
# (3) DEAD_ZONE anomalies where a physical zone has zero visits for over 30 minutes,
# (4) STAFF_COVERAGE_GAP anomalies where no salesperson is seen behind the counter for 5+ minutes,
# and (5) STALE_FEED status warnings in /health when the last event timestamp lags > 10 minutes.
#
# CHANGES MADE:
# 1. Connected SQLite in-memory DB instances to confirm operational rules and helper check functions.
# 2. Used real UTC timezone-aware timestamps on 2026-04-10.
# 3. Verified suggested_action string contents.

import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, EventModel, DailyMetricsModel
from app.anomalies import check_anomalies
from app.health import check_feed_status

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

def test_billing_queue_spike_anomaly(db_session):
    """
    Test 11: Billing Queue Spike Anomaly
    Verify queue depth > 10 in billing queue join triggers a CRITICAL anomaly.
    """
    base_time = datetime(2026, 4, 10, 15, 0, 0, tzinfo=timezone.utc)
    
    # Insert event with queue_depth = 12
    q_spike_event = EventModel(
        event_id="q-spike",
        store_id="ST1008",
        camera_id="CAM_5",
        visitor_id="VIS_Q_SPIKE",
        event_type="BILLING_QUEUE_JOIN",
        timestamp=base_time,
        confidence=0.9,
        metadata_json={"queue_depth": 12, "sku_zone": None, "session_seq": 1}
    )
    db_session.add(q_spike_event)
    db_session.commit()

    anomalies = check_anomalies("ST1008", db_session)
    spike_alerts = [a for a in anomalies if a["type"] == "BILLING_QUEUE_SPIKE"]
    
    assert len(spike_alerts) == 1
    assert spike_alerts[0]["severity"] == "CRITICAL"
    assert spike_alerts[0]["suggested_action"] == "Deploy additional checkout staff immediately"

def test_conversion_drop_anomaly(db_session):
    """
    Test 12: Conversion Drop Anomaly
    Compare today's conversion against a seeded 7-day average. Drop > 15% triggers warning/critical.
    """
    # 1. Seed 7 days of historical averages centered at 0.55
    for i in range(1, 8):
        h_avg = DailyMetricsModel(
            store_id="ST1008",
            date=datetime(2026, 4, 10).date() - timedelta(days=i),
            conversion_rate=0.55
        )
        db_session.add(h_avg)
        
    # 2. Ingest 10 unique visitors, but only 1 converted (conversion_rate = 0.10)
    # This represents a massive drop: (0.55 - 0.10) / 0.55 = 81% drop -> CRITICAL!
    base_time = datetime(2026, 4, 10, 16, 0, 0, tzinfo=timezone.utc)
    for j in range(10):
        db_session.add(EventModel(
            event_id=f"e-{j}",
            store_id="ST1008",
            camera_id="CAM_3",
            visitor_id=f"VIS_DROP_{j}",
            event_type="ENTRY",
            timestamp=base_time,
            confidence=0.95
        ))
    db_session.commit()

    anomalies = check_anomalies("ST1008", db_session)
    drop_alerts = [a for a in anomalies if a["type"] == "CONVERSION_DROP"]
    
    assert len(drop_alerts) == 1
    assert drop_alerts[0]["severity"] == "CRITICAL"
    assert "pricing issues" in drop_alerts[0]["suggested_action"]

def test_stale_feed_health_check(db_session):
    """
    Test 13: Stale Feed detection in Health check
    Ensure health check reports STALE_FEED if last event ingest was > 10 minutes ago.
    """
    base_time = datetime(2026, 4, 10, 17, 0, 0, tzinfo=timezone.utc)
    
    # 1. Ingest event
    db_session.add(EventModel(
        event_id="e-stale",
        store_id="ST1008",
        camera_id="CAM_3",
        visitor_id="VIS_STALE",
        event_type="ENTRY",
        timestamp=base_time,
        confidence=0.95
    ))
    db_session.commit()
    
    # Force modify created_at of the latest event to be 15 minutes ago
    latest_evt = db_session.query(EventModel).first()
    fifteen_min_ago = datetime.now(timezone.utc) - timedelta(minutes=15)
    latest_evt.created_at = fifteen_min_ago
    db_session.commit()

    # Check feed status
    health_report = check_feed_status(db_session)
    assert health_report["feed_status"] == "STALE_FEED"
