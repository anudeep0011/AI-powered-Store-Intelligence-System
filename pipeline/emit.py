import os
import uuid
import json
from datetime import datetime
import httpx

API_URL = os.getenv("API_URL", "http://localhost:8000")
EVENTS_FILE = "events.jsonl"

def emit_event(
    event_type: str,
    visitor_id: str,
    camera_id: str,
    zone_id: str = None,
    is_staff: bool = False,
    confidence: float = 1.0,
    dwell_ms: int = 0,
    queue_depth: int = None,
    sku_zone: str = None,
    session_seq: int = 1,
    timestamp: datetime = None,
    bbox: list = None
) -> dict:
    """
    Formulates a canonical event, writes it to events.jsonl, and posts it asynchronously to the backend API.
    """
    if timestamp is None:
        timestamp = datetime.now()

    # Form timestamp string exactly in ISO-8601 format matching UTC Z representation
    timestamp_str = timestamp.isoformat()
    if timestamp_str.endswith("+00:00"):
        timestamp_str = timestamp_str.replace("+00:00", "Z")
    elif not timestamp_str.endswith("Z"):
        # If naive or offset-less, assume UTC and append Z
        timestamp_str += "Z"

    store_id = os.getenv("STORE_ID", "ST1008")
    event = {
        "event_id": str(uuid.uuid4()),
        "store_id": store_id,
        "camera_id": camera_id,
        "visitor_id": visitor_id,
        "event_type": event_type,
        "timestamp": timestamp_str,
        "zone_id": zone_id,
        "dwell_ms": int(dwell_ms),
        "is_staff": bool(is_staff),
        "confidence": round(float(confidence), 4),
        "metadata": {
            "queue_depth": queue_depth,
            "sku_zone": sku_zone,
            "session_seq": int(session_seq),
            "bbox": bbox
        }
    }

    # Write to local events.jsonl
    try:
        with open(EVENTS_FILE, "a") as f:
            f.write(json.dumps(event) + "\n")
    except Exception as e:
        print(f"Error writing to events.jsonl: {e}")

    # Async POST to API (fire-and-forget, never block pipeline)
    try:
        # We use standard synchronous client with short timeout for quick emission
        with httpx.Client(timeout=0.5) as client:
            client.post(f"{API_URL}/events/ingest", json={"events": [event]})
    except Exception:
        # Gracefully handle API down without crashing detection loop
        pass

    return event
