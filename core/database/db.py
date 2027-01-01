"""Database connection and session management."""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from core.config import settings, get_database_path
from core.logging_manager import logger

Base = declarative_base()


def _resolve_database_url() -> str:
    """Resolve SQLite URLs to an absolute path so the engine is CWD-independent."""
    if settings.DATABASE_URL.startswith("sqlite:///"):
        return f"sqlite:///{get_database_path().as_posix()}"
    return settings.DATABASE_URL


DATABASE_URL = _resolve_database_url()

# Ensure database directory exists
if DATABASE_URL.startswith("sqlite:///"):
    get_database_path().parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {},
    echo=False,
)

# Enable foreign keys for SQLite
if "sqlite" in DATABASE_URL:
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """Dependency for FastAPI to get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Initialize database tables."""
    from core.database import models  # noqa: F401 - registers ORM models on Base.metadata
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created/verified successfully.")


def verify_db():
    """Verify database connection."""
    try:
        with engine.connect() as conn:
            conn.execute(__import__("sqlalchemy").text("SELECT 1"))
        logger.info("Database connection verified.")
        return True
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
        return False
