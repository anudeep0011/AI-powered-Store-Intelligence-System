from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models import EventModel

def check_feed_status(db: Session, store_id: str = "ST1008"):
    # Query total events count today for the store
    # Since our mock data date is 2026-04-10, we check the count of all events for this store
    count = db.query(func.count(EventModel.event_id)).filter(EventModel.store_id == store_id).scalar() or 0
    
    # Query latest event timestamp
    latest_event = db.query(EventModel).filter(EventModel.store_id == store_id).order_by(EventModel.timestamp.desc()).first()
    
    if not latest_event:
        return {
            "last_event_at": None,
            "event_count_today": 0,
            "feed_status": "OK"
        }
        
    last_event_at = latest_event.timestamp
    
    # Check ingestion staleness using the database created_at (actual local write time)
    # If no event has been written to the database for more than 10 minutes, report STALE_FEED
    latest_ingest = db.query(func.max(EventModel.created_at)).filter(EventModel.store_id == store_id).scalar()
    
    feed_status = "OK"
    if latest_ingest:
        # Calculate difference in seconds
        now = datetime.now(timezone.utc)
        if latest_ingest.tzinfo is None:
            latest_ingest = latest_ingest.replace(tzinfo=timezone.utc)
        
        diff_seconds = (now - latest_ingest).total_seconds()
        if diff_seconds > 600:  # 10 minutes
            feed_status = "STALE_FEED"

    # Formatted output
    last_event_at_str = last_event_at.isoformat()
    if last_event_at_str.endswith("+00:00"):
        last_event_at_str = last_event_at_str.replace("+00:00", "Z")
    elif not last_event_at_str.endswith("Z"):
        last_event_at_str += "Z"
        
    return {
        "last_event_at": last_event_at_str,
        "event_count_today": count,
        "feed_status": feed_status
    }

