import os
import json
import time
from datetime import datetime
import httpx

API_URL = os.getenv("API_URL", "http://localhost:8000")
EVENTS_FILE = "events.jsonl"

def parse_ts(ts_str: str) -> datetime:
    # Standardize and parse ISO format
    if ts_str.endswith("Z"):
        return datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    return datetime.fromisoformat(ts_str)

def replay_events(events_file: str, api_url: str, speed_factor: float = 10.0):
    """
    Simulates real-time event ingestion by streaming sorting events from events.jsonl
    to the FastAPI events ingestion endpoint.
    """
    if not os.path.exists(events_file):
        print(f"Events file not found: {events_file}. Run the detection pipeline first!")
        return

    print(f"Reading events from {events_file}...")
    with open(events_file, "r") as f:
        events = [json.loads(line) for line in f if line.strip()]

    if not events:
        print("No events found in the events file.")
        return

    # Sort events by timestamp to ensure chronological playback
    events.sort(key=lambda e: parse_ts(e["timestamp"]))
    total_events = len(events)
    print(f"Loaded {total_events} events. Replaying at {speed_factor}x speed factor...")

    start_real = time.time()
    start_event = parse_ts(events[0]["timestamp"])

    batch = []
    
    for event in events:
        event_time = parse_ts(event["timestamp"])
        event_offset = (event_time - start_event).total_seconds()
        
        # Calculate when this event should fire in real-world time at speed_factor
        real_offset = event_offset / speed_factor
        sleep_until = start_real + real_offset

        # Bounded sleep
        now = time.time()
        if now < sleep_until:
            if batch:
                # Flush batch before sleeping to update metrics
                send_batch(batch, api_url)
                batch = []
            time.sleep(max(0, sleep_until - now))

        batch.append(event)
        
        # Ingest in small batches of 20 for smooth visual updates
        if len(batch) >= 20:
            send_batch(batch, api_url)
            batch = []

    # Final flush
    if batch:
        send_batch(batch, api_url)

    print("Replay simulation completed successfully.")

def send_batch(batch: list, api_url: str):
    print(f"Streaming batch of {len(batch)} events to {api_url}/events/ingest...")
    try:
        res = httpx.post(f"{api_url}/events/ingest", json={"events": batch}, timeout=2.0)
        if res.status_code == 200:
            data = res.json()
            print(f" -> Success! Accepted: {data['accepted']}, Duplicates: {data['duplicates']}, Errors: {len(data['errors'])}")
        else:
            print(f" -> Failed with HTTP {res.status_code}: {res.text}")
    except Exception as e:
        print(f" -> Network error posting batch: {e}")

if __name__ == "__main__":
    import sys
    speed = 10.0
    if len(sys.argv) > 1:
        try:
            speed = float(sys.argv[1])
        except ValueError:
            pass
            
    replay_events(EVENTS_FILE, API_URL, speed)
