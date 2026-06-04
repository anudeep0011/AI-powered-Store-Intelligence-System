from datetime import timedelta
from sqlalchemy.orm import Session
from app.models import EventModel, POSTransactionModel
from app.metrics import get_pos_transaction_times

def compute_funnel(store_id: str, db: Session):
    """
    Computes a session-based conversion funnel for ST1008:
    ENTRY -> ZONE_VISIT -> BILLING_QUEUE -> PURCHASE.
    Ensures re-entries do not double count sessions.
    """
    # Exclude staff
    # 1. ENTRY stage: count unique visitor_ids
    unique_visitors = db.query(EventModel.visitor_id).filter(
        EventModel.store_id == store_id,
        EventModel.is_staff == False
    ).distinct().all()
    
    visitor_ids = {row[0] for row in unique_visitors}
    total_sessions = len(visitor_ids)
    
    # 2. ZONE_VISIT stage: visitors who visited at least one product floor zone
    product_zones = [
        "SKINCARE", "KOREAN_BEAUTY", "CLEAN_BEAUTY", 
        "MAKEUP", "FACES_CANADA", "LAKME", "MAYBELLINE",
        "WALL_UNITS_LEFT", "WALL_UNITS_RIGHT", "MAKEUP_CENTER", 
        "BACK_WALL", "FRONT_WALL", "MAKEUP_UNIT", "NAIL_FRAGRANCE", "ACCESSORIES"
    ]
    zone_visit_query = db.query(EventModel.visitor_id).filter(
        EventModel.store_id == store_id,
        EventModel.zone_id.in_(product_zones),
        EventModel.event_type.in_(["ZONE_ENTER", "ZONE_DWELL"]),
        EventModel.is_staff == False
    ).distinct().all()
    
    zone_visitors = {row[0] for row in zone_visit_query}
    
    # 3. BILLING_QUEUE stage: visitors who entered the billing queue
    billing_query = db.query(EventModel.visitor_id).filter(
        EventModel.store_id == store_id,
        EventModel.is_staff == False,
        EventModel.zone_id.in_(["BILLING_COUNTER", "CASH_COUNTER"]),
        EventModel.event_type.in_(["ZONE_ENTER", "BILLING_QUEUE_JOIN"])
    ).distinct().all()
    
    billing_visitors = {row[0] for row in billing_query}
    
    # 4. PURCHASE stage: visitors who joined the queue AND had a POS transaction follow in the 5 min window
    db_txns = db.query(POSTransactionModel).filter(
        POSTransactionModel.store_id == store_id
    ).all()
    
    if db_txns:
        pos_txns = [txn.timestamp for txn in db_txns]
    else:
        pos_txns = get_pos_transaction_times()

    purchase_visitors = set()
    
    # Query all billing joins to match against transactions
    billing_joins = db.query(EventModel.visitor_id, EventModel.timestamp).filter(
        EventModel.store_id == store_id,
        EventModel.is_staff == False,
        EventModel.zone_id.in_(["BILLING_COUNTER", "CASH_COUNTER"]),
        EventModel.event_type.in_(["ZONE_ENTER", "BILLING_QUEUE_JOIN"])
    ).all()
    
    for vis_id, timestamp in billing_joins:
        # Check if there is any POS transaction in [timestamp, timestamp + 5 minutes]
        window_end = timestamp + timedelta(minutes=5)
        for txn in pos_txns:
            if timestamp <= txn <= window_end:
                purchase_visitors.add(vis_id)
                break
                
    # Core drop-off counting
    entry_count = total_sessions
    zone_count = len(zone_visitors)
    billing_count = len(billing_visitors)
    purchase_count = len(purchase_visitors)
    
    # If empty store, return zero counts directly (empty_store returns 0 not null)
    if entry_count == 0:
        return {
            "store_id": store_id,
            "funnel": [
                { "stage": "ENTRY",         "count": 0, "dropoff_pct": 0.0 },
                { "stage": "ZONE_VISIT",    "count": 0, "dropoff_pct": 0.0 },
                { "stage": "BILLING_QUEUE", "count": 0, "dropoff_pct": 0.0 },
                { "stage": "PURCHASE",      "count": 0, "dropoff_pct": 0.0 }
            ],
            "total_sessions": 0,
            "reentry_count": 0
        }

    # Calculate drop-off rates (previous - current) / previous
    zone_dropoff = round((entry_count - zone_count) / max(entry_count, 1), 4)
    billing_dropoff = round((zone_count - billing_count) / max(zone_count, 1), 4)
    purchase_dropoff = round((billing_count - purchase_count) / max(billing_count, 1), 4)
    
    # Total Re-entry counts
    reentry_count = db.query(EventModel.event_id).filter(
        EventModel.store_id == store_id,
        EventModel.event_type == "REENTRY"
    ).count()

    return {
        "store_id": store_id,
        "funnel": [
            { "stage": "ENTRY",         "count": entry_count, "dropoff_pct": 0.0 },
            { "stage": "ZONE_VISIT",    "count": zone_count,  "dropoff_pct": zone_dropoff },
            { "stage": "BILLING_QUEUE", "count": billing_count, "dropoff_pct": billing_dropoff },
            { "stage": "PURCHASE",      "count": purchase_count, "dropoff_pct": purchase_dropoff }
        ],
        "total_sessions": total_sessions,
        "reentry_count": reentry_count
    }

