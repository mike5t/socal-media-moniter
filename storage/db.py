"""
Database connection and session management.
"""

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
from contextlib import contextmanager
import yaml

from storage.models import Base


def get_database_path() -> str:
    """Get database path from settings."""
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "settings.yaml")
    
    with open(config_path, "r") as f:
        settings = yaml.safe_load(f)
    
    db_path = settings.get("database", {}).get("path", "data/social_listening.db")
    
    # Make path absolute relative to project root
    if not os.path.isabs(db_path):
        project_root = os.path.dirname(os.path.dirname(__file__))
        db_path = os.path.join(project_root, db_path)
    
    return db_path


def get_engine(db_path: str = None):
    """Create SQLAlchemy engine."""
    if db_path is None:
        db_path = get_database_path()
    
    # Ensure directory exists
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False
    )
    
    return engine


# Global engine and session factory
_engine = None
_SessionFactory = None


def init_db(db_path: str = None):
    """Initialize database and create tables."""
    global _engine, _SessionFactory
    
    _engine = get_engine(db_path)
    _SessionFactory = sessionmaker(bind=_engine)
    
    # Create all tables
    Base.metadata.create_all(_engine)
    
    print(f"Database initialized at: {db_path or get_database_path()}")
    return _engine


def get_session() -> Session:
    """Get a new database session."""
    global _SessionFactory
    
    if _SessionFactory is None:
        init_db()
    
    return _SessionFactory()


@contextmanager
def session_scope():
    """Provide a transactional scope around a series of operations."""
    session = get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
