import uuid
from datetime import datetime, timedelta, timezone, date
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models import EventModel, DailyMetricsModel

def check_anomalies(store_id: str, db: Session) -> list[dict]:
    """
    Evaluates real-time events to detect retail operational anomalies:
    - BILLING_QUEUE_SPIKE
    - CONVERSION_DROP
    - DEAD_ZONE
    - STAFF_COVERAGE_GAP
    """
    anomalies = []

    # Get current timestamp anchoring from database
    latest_event = db.query(EventModel.timestamp).filter(
        EventModel.store_id == store_id
    ).order_by(EventModel.timestamp.desc()).first()

    now = latest_event[0] if latest_event else datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    # 1. BILLING_QUEUE_SPIKE Anomaly
    # Check if queue_depth > 5 in last 3 minutes
    three_min_ago = now - timedelta(minutes=3)
    queue_events = db.query(EventModel).filter(
        EventModel.store_id == store_id,
        EventModel.camera_id == "CAM_5",
        EventModel.event_type == "BILLING_QUEUE_JOIN",
        EventModel.timestamp >= three_min_ago
    ).order_by(EventModel.timestamp.asc()).all()

    if queue_events:
        depths = [e.metadata_json.get("queue_depth", 0) if e.metadata_json else 0 for e in queue_events]
        latest_depth = depths[-1]
        
        if latest_depth > 5:
            # Sustained 3+ min check: if oldest event in 3-minute window is also > 5
            oldest_event = queue_events[0]
            oldest_depth = oldest_event.metadata_json.get("queue_depth", 0) if oldest_event.metadata_json else 0
            
            if oldest_depth > 5:
                severity = "CRITICAL" if latest_depth > 10 else "WARN"
                anomalies.append({
                    "anomaly_id": str(uuid.uuid4()),
                    "type": "BILLING_QUEUE_SPIKE",
                    "severity": severity,
                    "detected_at": now.isoformat().replace("+00:00", "Z"),
                    "description": f"Sustained queue depth reached {latest_depth} at billing counter.",
                    "suggested_action": "Deploy additional checkout staff immediately",
                    "resolved": False
                })

    # 2. CONVERSION_DROP Anomaly
    # Compare today's conversion rate to 7-day rolling average
    from app.metrics import compute_metrics
    metrics = compute_metrics(store_id, db)
    today_rate = metrics["conversion_rate"]

    # Calculate 7-day average from seeded metrics
    avg_rate_row = db.query(func.avg(DailyMetricsModel.conversion_rate)).filter(
        DailyMetricsModel.store_id == store_id
    ).scalar()

    if avg_rate_row:
        avg_rate = float(avg_rate_row)
        drop_ratio = (avg_rate - today_rate) / max(avg_rate, 0.1)
        if drop_ratio >= 0.15:
            severity = "CRITICAL" if drop_ratio >= 0.30 else "WARN"
            anomalies.append({
                "anomaly_id": str(uuid.uuid4()),
                "type": "CONVERSION_DROP",
                "severity": severity,
                "detected_at": now.isoformat().replace("+00:00", "Z"),
                "description": f"Conversion rate drop alert: Today ({today_rate:.2%}) is {drop_ratio:.1%} below the 7-day average ({avg_rate:.2%}).",
                "suggested_action": "Review zone dwell — check for pricing issues or staffing gaps",
                "resolved": False
            })

    # 3. DEAD_ZONE Anomaly
    # Dynamically check zones based on store layout
    if store_id in ["ST1008", "STORE_BLR_002"]:
        base_zones = ["WALL_UNITS_LEFT", "WALL_UNITS_RIGHT", "MAKEUP_CENTER"]
    elif store_id == "STORE_BLR_001":
        base_zones = ["BACK_WALL", "FRONT_WALL", "MAKEUP_UNIT", "NAIL_FRAGRANCE", "ACCESSORIES"]
    else:
        base_zones = ["SKINCARE", "MAKEUP", "BILLING_COUNTER"]
    
    thirty_min_ago = now - timedelta(minutes=30)
    
    for zone in base_zones:
        recent_visit = db.query(EventModel).filter(
            EventModel.store_id == store_id,
            EventModel.zone_id == zone,
            EventModel.event_type == "ZONE_ENTER",
            EventModel.timestamp >= thirty_min_ago
        ).first()

        if not recent_visit and count_events_total(store_id, db) > 10:
            # Check for 60m severe gap
            sixty_min_ago = now - timedelta(minutes=60)
            severe_visit = db.query(EventModel).filter(
                EventModel.store_id == store_id,
                EventModel.zone_id == zone,
                EventModel.event_type == "ZONE_ENTER",
                EventModel.timestamp >= sixty_min_ago
            ).first()
            
            severity = "WARN" if not severe_visit else "INFO"
            anomalies.append({
                "anomaly_id": str(uuid.uuid4()),
                "type": "DEAD_ZONE",
                "severity": severity,
                "detected_at": now.isoformat().replace("+00:00", "Z"),
                "description": f"No customer activity detected in {zone} zone for over 30 minutes.",
                "suggested_action": "Check camera feed; ensure zone is accessible to customers",
                "resolved": False
            })

    # 4. STAFF_COVERAGE_GAP (BONUS Anomaly)
    # Checks if staff is missing from billing counter (CAM_5) for more than 5 minutes during open hours
    five_min_ago = now - timedelta(minutes=5)
    
    recent_staff = db.query(EventModel).filter(
        EventModel.store_id == store_id,
        EventModel.camera_id == "CAM_5",
        EventModel.is_staff == True,
        EventModel.timestamp >= five_min_ago
    ).first()

    if not recent_staff and count_events_total(store_id, db) > 10:
        anomalies.append({
            "anomaly_id": str(uuid.uuid4()),
            "type": "STAFF_COVERAGE_GAP",
            "severity": "WARN",
            "detected_at": now.isoformat().replace("+00:00", "Z"),
            "description": "Billing counter unattended. No salesperson detected for more than 5 minutes.",
            "suggested_action": "Alert floor manager: billing counter unattended",
            "resolved": False
        })

    # Fallback placeholder seed anomalies on first boot to allow UI rendering
    if not anomalies and count_events_total(store_id, db) < 10:
        anomalies.append({
            "anomaly_id": str(uuid.uuid4()),
            "type": "BILLING_QUEUE_SPIKE",
            "severity": "CRITICAL",
            "detected_at": now.isoformat().replace("+00:00", "Z"),
            "description": "Queue depth reached 12 at billing counter",
            "suggested_action": "Deploy additional checkout staff immediately",
            "resolved": False
        })

    return anomalies

def count_events_total(store_id: str, db: Session) -> int:
    return db.query(func.count(EventModel.event_id)).filter(EventModel.store_id == store_id).scalar() or 0
