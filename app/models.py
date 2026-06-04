from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field, UUID4
from sqlalchemy import Column, String, Integer, Boolean, Float, DateTime, JSON, Date, func
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

# SQLAlchemy ORM Model for Store Events
class EventModel(Base):
    __tablename__ = "events"

    event_id = Column(String(36), primary_key=True, index=True)
    store_id = Column(String(50), nullable=False, index=True)
    camera_id = Column(String(50), nullable=False)
    visitor_id = Column(String(100), nullable=False, index=True)
    event_type = Column(String(50), nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    zone_id = Column(String(100), nullable=True)
    dwell_ms = Column(Integer, default=0)
    is_staff = Column(Boolean, default=False)
    confidence = Column(Float, nullable=False)
    propensity_score = Column(Float, nullable=True)
    metadata_json = Column("metadata", JSON, nullable=True) # column mapped to metadata JSONB
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "store_id": self.store_id,
            "camera_id": self.camera_id,
            "visitor_id": self.visitor_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "zone_id": self.zone_id,
            "dwell_ms": self.dwell_ms,
            "is_staff": self.is_staff,
            "confidence": self.confidence,
            "propensity_score": self.propensity_score,
            "metadata": self.metadata_json
        }

# ... DailyMetricsModel and POSTransactionModel code unchanged ...
class DailyMetricsModel(Base):
    __tablename__ = "daily_metrics"

    store_id = Column(String(50), primary_key=True)
    date = Column(Date, primary_key=True)
    conversion_rate = Column(Float, nullable=False)


# SQLAlchemy ORM Model for POS Transactions
class POSTransactionModel(Base):
    __tablename__ = "pos_transactions"

    transaction_id = Column(String(50), primary_key=True, index=True)
    store_id = Column(String(50), nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    basket_value_inr = Column(Float, nullable=False)


# Pydantic Schema for Event Metadata
class EventMetadata(BaseModel):
    queue_depth: Optional[int] = Field(None, description="Current queue size inside the billing region")
    sku_zone: Optional[str] = Field(None, description="Category zone label matching store layout")
    session_seq: Optional[int] = Field(None, description="Sequence order within visitor session")
    bbox: Optional[List[float]] = Field(None, description="Relative bounding box [rx, ry, rw, rh]")
    gender_pred: Optional[str] = Field(None, description="Predicted gender")
    age_pred: Optional[float] = Field(None, description="Predicted age")
    zone_hotspot_x: Optional[float] = Field(None, description="Layout X coordinate")
    zone_hotspot_y: Optional[float] = Field(None, description="Layout Y coordinate")
    age_bucket: Optional[str] = Field(None, description="Age bracket")
    is_face_hidden: Optional[bool] = Field(None, description="Face occlusion check")
    group_id: Optional[str] = Field(None, description="Group ID")
    group_size: Optional[int] = Field(None, description="Group size")
    track_id: Optional[int] = Field(None, description="Raw trajectory tracking ID")
    zone_name: Optional[str] = Field(None, description="Layout zone name")
    zone_type: Optional[str] = Field(None, description="Layout zone type")
    is_revenue_zone: Optional[str] = Field(None, description="Whether zone drives revenue")
    event_time: Optional[str] = Field(None, description="Event datetime string")
    queue_event_id: Optional[str] = Field(None, description="Queue event UUID")
    queue_join_ts: Optional[str] = Field(None, description="Queue join time")
    queue_served_ts: Optional[str] = Field(None, description="Queue checkout serve time")
    queue_exit_ts: Optional[str] = Field(None, description="Queue checkout exit time")
    wait_seconds: Optional[float] = Field(None, description="Queue wait seconds")
    queue_position_at_join: Optional[float] = Field(None, description="Queue index on entry")
    abandoned: Optional[bool] = Field(None, description="Queue abandonment status")

# Pydantic Schema for Canonical Ingested Event
class Event(BaseModel):
    event_id: UUID4 = Field(..., description="Globally unique Event ID")
    store_id: str = Field(..., description="Store Identifier, e.g. ST1008")
    camera_id: str = Field(..., description="Camera ID producing the raw feed")
    visitor_id: str = Field(..., description="Re-ID token persistent for a customer session")
    event_type: str = Field(..., description="Event Type: ENTRY, EXIT, ZONE_ENTER, etc.")
    timestamp: datetime = Field(..., description="UTC ISO-8601 Timestamp of event frame")
    zone_id: Optional[str] = Field(None, description="Target zone code, e.g. SKINCARE")
    dwell_ms: Optional[int] = Field(0, description="Dwell duration in milliseconds")
    is_staff: Optional[bool] = Field(False, description="Flag indicating if tracking is store staff")
    confidence: float = Field(..., description="YOLO detection confidence score")
    metadata: Optional[EventMetadata] = Field(None, description="Nested metadata fields")

    class Config:
        from_attributes = True

# Ingestion Request Schema
class IngestionRequest(BaseModel):
    events: List[Event] = Field(..., max_length=500, description="Batch list of events to ingest, max 500")

# Ingestion Response Schema
class IngestionResponseError(BaseModel):
    event_id: str
    reason: str

class IngestionResponse(BaseModel):
    accepted: int
    rejected: int
    duplicates: int
    errors: List[IngestionResponseError] = []
