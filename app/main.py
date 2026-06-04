import os
import time
import uuid
import structlog
from fastapi import FastAPI, Request, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError
from sqlalchemy import text

from app.database import get_db, init_db
from app.models import IngestionRequest, IngestionResponse

# Configure structured logging with structlog to output pure JSON in production
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
)
logger = structlog.get_logger()

app = FastAPI(
    title="Store Intelligence API",
    description="REST API for real-time offline retail metrics at Apex Retail Store ST1008",
    version="1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup event to initialize DB schema
@app.on_event("startup")
def on_startup():
    init_db()
    # Trigger historical average and POS transactions seeding if possible
    try:
        from app.seed import seed_historical_averages, seed_pos_transactions
        db = next(get_db())
        seed_historical_averages(db)
        seed_pos_transactions(db)
    except Exception as e:
        logger.error("Seeding warning", error=str(e))

# Database connection recovery middleware (operational error handler)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    if isinstance(exc, (OperationalError, ConnectionRefusedError)):
        logger.error("database_unavailable", error=str(exc))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "error": "service_unavailable",
                "message": "Database connection failed, trying to reconnect",
                "retry_after": 30
            }
        )
    logger.error("internal_server_error", error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"error": "internal_server_error", "message": "An unexpected error occurred."}
    )

# Structured Logging Middleware
@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    trace_id = str(uuid.uuid4())
    start_time = time.time()
    
    # Store ID extraction from path or query if present
    store_id = request.path_params.get("id") or request.query_params.get("store_id")
    
    # Process request
    response = await call_next(request)
    
    latency_ms = round((time.time() - start_time) * 1000)
    
    # Capture events count for ingestion logs if relevant
    event_count = getattr(request.state, "event_count", None)

    logger.info(
        "request",
        trace_id=trace_id,
        store_id=store_id or "STORE_BLR_002",
        endpoint=request.url.path,
        latency_ms=latency_ms,
        event_count=event_count,
        status_code=response.status_code
    )
    
    return response

# Main Entrypoint test route
@app.get("/")
def read_root():
    return {"message": "Apex Store Intelligence System API - Store ST1008 (Brigade Road)"}

# /health endpoint incorporating feed staleness checks
@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    try:
        # Check database connection state
        db.execute(text("SELECT 1"))
        db_status = "OK"
    except Exception as e:
        logger.error("db_health_failed", error=str(e))
        db_status = "UNAVAILABLE"
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is offline."
        )

    # Core feed staleness validation for all stores
    from app.health import check_feed_status
    st1008_report = check_feed_status(db, "ST1008")
    blr001_report = check_feed_status(db, "STORE_BLR_001")
    blr002_report = check_feed_status(db, "STORE_BLR_002")

    reports = {
        "ST1008": st1008_report,
        "STORE_BLR_001": blr001_report,
        "STORE_BLR_002": blr002_report
    }

    latest_event_at = None
    overall_feed_status = "OK"
    for r in reports.values():
        if r.get("last_event_at"):
            if not latest_event_at or r["last_event_at"] > latest_event_at:
                latest_event_at = r["last_event_at"]
        if r.get("feed_status") == "STALE_FEED":
            overall_feed_status = "STALE_FEED"

    return {
        "status": "OK" if db_status == "OK" else "DEGRADED",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "stores": reports,
        "db_status": db_status,
        "feed_status": overall_feed_status,
        "last_event_at": latest_event_at
    }

# POST /events/ingest
@app.post("/events/ingest")
async def ingest_events(request: Request, payload: dict, db: Session = Depends(get_db)):
    from app.ingestion import process_ingestion
    events_list = payload.get("events", [])
    request.state.event_count = len(events_list)
    return await process_ingestion(payload, db)


# GET /stores/{id}/metrics endpoint
@app.get("/stores/{id}/metrics")
def get_store_metrics(id: str, db: Session = Depends(get_db)):
    from app.metrics import compute_metrics
    if id not in ["ST1008", "STORE_BLR_002", "STORE_BLR_001", "ST1076"]:
        raise HTTPException(status_code=404, detail=f"Store ID {id} not found.")
    return compute_metrics(id, db)

# GET /stores/{id}/funnel endpoint
@app.get("/stores/{id}/funnel")
def get_store_funnel(id: str, db: Session = Depends(get_db)):
    from app.funnel import compute_funnel
    if id not in ["ST1008", "STORE_BLR_002", "STORE_BLR_001", "ST1076"]:
        raise HTTPException(status_code=404, detail=f"Store ID {id} not found.")
    return compute_funnel(id, db)

# GET /stores/{id}/heatmap endpoint
@app.get("/stores/{id}/heatmap")
def get_store_heatmap(id: str, db: Session = Depends(get_db)):
    from app.metrics import compute_heatmap
    if id not in ["ST1008", "STORE_BLR_002", "STORE_BLR_001", "ST1076"]:
        raise HTTPException(status_code=404, detail=f"Store ID {id} not found.")
    return compute_heatmap(id, db)

# GET /stores/{id}/anomalies endpoint
@app.get("/stores/{id}/anomalies")
def get_store_anomalies(id: str, db: Session = Depends(get_db)):
    from app.anomalies import check_anomalies
    if id not in ["ST1008", "STORE_BLR_002", "STORE_BLR_001", "ST1076"]:
        raise HTTPException(status_code=404, detail=f"Store ID {id} not found.")
    return {"store_id": id, "anomalies": check_anomalies(id, db)}

# GET /stores/{id}/predictive-analytics endpoint
@app.get("/stores/{id}/predictive-analytics")
def get_store_predictive_analytics(id: str, db: Session = Depends(get_db)):
    from app.predictive_analytics import train_predictive_model
    if id not in ["ST1008", "STORE_BLR_002", "STORE_BLR_001", "ST1076"]:
        raise HTTPException(status_code=404, detail=f"Store ID {id} not found.")
    return train_predictive_model(id, db)

# GET /stores/{id}/hotspots endpoint
@app.get("/stores/{id}/hotspots")
def get_store_hotspots(id: str, db: Session = Depends(get_db)):
    if id not in ["ST1008", "STORE_BLR_002", "STORE_BLR_001", "ST1076"]:
        raise HTTPException(status_code=404, detail=f"Store ID {id} not found.")
        
    from app.models import EventModel
    # Query all events for the store
    events = db.query(EventModel).filter(
        EventModel.store_id == id,
        EventModel.is_staff == False
    ).all()
    
    hotspots = []
    for ev in events:
        meta = ev.metadata_json or {}
        hx = meta.get("zone_hotspot_x")
        hy = meta.get("zone_hotspot_y")
        
        # If coordinates aren't in metadata, try to extract from bbox
        if (hx is None or hy is None) and meta.get("bbox"):
            bbox = meta["bbox"]
            if len(bbox) == 4:
                hx = (bbox[0] + bbox[2] / 2.0) * 320.0
                hy = (bbox[1] + bbox[3] / 2.0) * 320.0
                
        # If still None, map using representative zone coordinates
        if hx is None or hy is None:
            zone_coords = {
                "WALL_UNITS_LEFT": (60.0, 140.0),
                "CLEAN_BEAUTY": (60.0, 140.0),
                "WALL_UNITS_RIGHT": (60.0, 160.0),
                "MAKEUP_CENTER": (160.0, 150.0),
                "CASH_COUNTER": (260.0, 145.0),
                "BILLING_COUNTER": (260.0, 145.0),
                "ENTRY_THRESHOLD": (160.0, 270.0),
                "BACK_WALL": (60.0, 100.0),
                "FRONT_WALL": (260.0, 100.0),
                "MAKEUP_UNIT": (160.0, 120.0),
                "NAIL_FRAGRANCE": (160.0, 170.0),
                "ACCESSORIES": (160.0, 190.0)
            }
            if ev.zone_id in zone_coords:
                hx, hy = zone_coords[ev.zone_id]
                import random
                hx += random.uniform(-15, 15)
                hy += random.uniform(-15, 15)
                
        if hx is not None and hy is not None:
            hotspots.append({
                "x": round(float(hx), 1),
                "y": round(float(hy), 1),
                "zone_id": ev.zone_id,
                "visitor_id": ev.visitor_id
            })
            
    return {"store_id": id, "hotspots": hotspots}


