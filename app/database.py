import os
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import OperationalError
from app.models import Base

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/store_intel")

# Auto-fallback to SQLite if psycopg2 is not installed or if DATABASE_URL indicates sqlite
use_sqlite = "sqlite" in DATABASE_URL
if not use_sqlite:
    try:
        import psycopg2
    except ImportError:
        print("psycopg2 is not installed. Falling back to local SQLite database: sqlite:///store_intel.db")
        DATABASE_URL = "sqlite:///store_intel.db"
        use_sqlite = True

if use_sqlite:
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    # PostgreSQL settings with robust connection pooling
    engine = create_engine(
        DATABASE_URL,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True
    )


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    try:
        Base.metadata.create_all(bind=engine)
        print("Database tables initialized successfully.")
        
        # Check and perform lightweight schema migration for propensity_score
        inspector = inspect(engine)
        if "events" in inspector.get_table_names():
            columns = [col["name"] for col in inspector.get_columns("events")]
            if "propensity_score" not in columns:
                print("Upgrading database schema: Adding propensity_score column...")
                with engine.begin() as conn:
                    conn.execute(text("ALTER TABLE events ADD COLUMN propensity_score FLOAT"))
                print("Database schema upgraded successfully.")
    except Exception as e:
        print(f"Error initializing database: {e}")
        # In a real environment, we don't crash, we let health check report failure
