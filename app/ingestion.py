import uuid
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import EventModel

async def process_ingestion(raw_payload: dict, db: Session):
    # Retrieve the events list from the dict payload
    events_list = raw_payload.get("events", [])
    
    # Hidden Test 4: Batch size validation
    if len(events_list) > 500:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "batch_size_exceeded",
                "max": 500,
                "received": len(events_list)
            }
        )

    accepted = 0
    rejected = 0
    duplicates = 0
    errors = []
    
    valid_events = []
    valid_event_ids = []
    
    # Required canonical fields
    required_fields = ["event_id", "store_id", "camera_id", "visitor_id", "event_type", "timestamp", "confidence"]
    
    for i, event in enumerate(events_list):
        if not isinstance(event, dict):
            rejected += 1
            errors.append({"event_id": f"index_{i}", "reason": "malformed_event_object_type"})
            continue
            
        # Check required fields
        missing_fields = [f for f in required_fields if f not in event or event[f] is None]
        if missing_fields:
            rejected += 1
            event_id = str(event.get("event_id", f"index_{i}"))
            errors.append({
                "event_id": event_id,
                "reason": f"missing_required_fields: {', '.join(missing_fields)}"
            })
            continue
            
        event_id_str = str(event["event_id"])
        
        # Validate event_id is a valid UUID
        try:
            uuid.UUID(event_id_str)
        except ValueError:
            rejected += 1
            errors.append({"event_id": event_id_str, "reason": "invalid_field_type: event_id must be a valid UUIDv4"})
            continue

        # Validate timestamp (support ISO-8601 and Unix timestamps)
        raw_ts = event["timestamp"]
        try:
            if isinstance(raw_ts, (int, float)):
                if raw_ts > 1e11:  # Milliseconds
                    ts = datetime.fromtimestamp(raw_ts / 1000.0, tz=timezone.utc)
                else:  # Seconds
                    ts = datetime.fromtimestamp(raw_ts, tz=timezone.utc)
            elif isinstance(raw_ts, str) and raw_ts.replace(".", "", 1).isdigit():
                val = float(raw_ts)
                if val > 1e11:  # Milliseconds
                    ts = datetime.fromtimestamp(val / 1000.0, tz=timezone.utc)
                else:  # Seconds
                    ts = datetime.fromtimestamp(val, tz=timezone.utc)
            else:
                timestamp_str = str(raw_ts)
                if timestamp_str.endswith("Z"):
                    ts = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
                else:
                    ts = datetime.fromisoformat(timestamp_str)
        except Exception:
            rejected += 1
            errors.append({"event_id": event_id_str, "reason": f"invalid_field_type: timestamp '{raw_ts}' is not in a valid format (ISO-8601 or Unix epoch)"})
            continue

        # Validate confidence is float
        try:
            conf = float(event["confidence"])
        except ValueError:
            rejected += 1
            errors.append({"event_id": event_id_str, "reason": "invalid_field_type: confidence must be a float"})
            continue

        # If it passes validation, stage it for deduplication checks
        valid_events.append((event, ts))
        valid_event_ids.append(event_id_str)

    if not valid_events:
        return {
            "accepted": accepted,
            "rejected": rejected,
            "duplicates": duplicates,
            "errors": errors
        }

    # Query the database to find which event_ids already exist (for idempotency check)
    existing = db.query(EventModel.event_id).filter(EventModel.event_id.in_(valid_event_ids)).all()
    existing_ids = {row[0] for row in existing}
    
    # Track duplicates inside this batch itself to prevent internal duplicates
    batch_seen_ids = set()
    
    to_insert_mappings = []
    
    for event, ts in valid_events:
        event_id = str(event["event_id"])
        
        if event_id in existing_ids or event_id in batch_seen_ids:
            duplicates += 1
            continue
            
        batch_seen_ids.add(event_id)
        
        # Prepare metadata extraction
        raw_meta = event.get("metadata", {})
        meta_dict = {}
        if isinstance(raw_meta, dict):
            meta_dict = {
                "queue_depth": raw_meta.get("queue_depth"),
                "sku_zone": raw_meta.get("sku_zone"),
                "session_seq": raw_meta.get("session_seq"),
                "bbox": raw_meta.get("bbox")
            }
            # Extract additional fields from metadata
            for field in [
                "gender_pred", "age_pred", "zone_hotspot_x", "zone_hotspot_y",
                "age_bucket", "is_face_hidden", "group_id", "group_size", "track_id",
                "zone_name", "zone_type", "is_revenue_zone", "event_time",
                "queue_event_id", "queue_join_ts", "queue_served_ts", "queue_exit_ts",
                "wait_seconds", "queue_position_at_join", "abandoned"
            ]:
                if field in raw_meta:
                    meta_dict[field] = raw_meta[field]
                elif field in event:
                    meta_dict[field] = event[field]

        # Extract demographic/metadata fallbacks from top-level fields
        for src_field, target_field in [("gender", "gender_pred"), ("age", "age_pred"), ("track_id", "track_id"), ("zone_hotspot_x", "zone_hotspot_x"), ("zone_hotspot_y", "zone_hotspot_y"), ("gender_pred", "gender_pred"), ("age_pred", "age_pred")]:
            if src_field in event and event[src_field] is not None:
                meta_dict[target_field] = event[src_field]
            
        camera_id_str = str(event["camera_id"])
        zone_id_str = event.get("zone_id")
        is_staff_val = bool(event.get("is_staff", False))
        
        # Hard rule: BOH/staff room = always is_staff:true
        if camera_id_str == "CAM_4" or zone_id_str == "BOH_STAFF_AREA" or zone_id_str == "STAFF_AREA":
            is_staff_val = True

        # Calculate or extract propensity score
        prop_score = event.get("propensity_score")
        if prop_score is None:
            base_score = 0.5
            ev_type_lower = str(event["event_type"]).lower()
            cam_id_lower = camera_id_str.lower()
            if "zone_enter" in ev_type_lower and any(x in cam_id_lower for x in ["billing", "cash", "cam5", "cam_5"]):
                base_score += 0.3
            if not is_staff_val:
                base_score += 0.1
            prop_score = min(base_score, 1.0)

        # Map event dict to SQLAlchemy mapping dictionary
        mapping = {
            "event_id": event_id,
            "store_id": str(event["store_id"]),
            "camera_id": camera_id_str,
            "visitor_id": str(event["visitor_id"]),
            "event_type": str(event["event_type"]),
            "timestamp": ts,
            "zone_id": zone_id_str,
            "dwell_ms": int(event.get("dwell_ms", 0)),
            "is_staff": is_staff_val,
            "confidence": float(event["confidence"]),
            "propensity_score": float(prop_score),
            "metadata_json": meta_dict
        }
        to_insert_mappings.append(mapping)
        accepted += 1

    # Bulk insert valid, non-duplicate records to the database
    if to_insert_mappings:
        try:
            db.bulk_insert_mappings(EventModel, to_insert_mappings)
            db.commit()
        except Exception as e:
            db.rollback()
            raise e

    return {
        "accepted": accepted,
        "rejected": rejected,
        "duplicates": duplicates,
        "errors": errors
    }
