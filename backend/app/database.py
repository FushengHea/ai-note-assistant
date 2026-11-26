import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

SQLALCHEMY_DATABASE_URL = os.getenv("AI_NOTE_DATABASE_URL", "sqlite:///./notes.db")

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def migrate_schema():
    """Lightweight SQLite migration for installations created before knowledge v2."""
    inspector = inspect(engine)
    if "knowledge_documents" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("knowledge_documents")}
    statements = []
    if "status" not in columns:
        statements.append("ALTER TABLE knowledge_documents ADD COLUMN status VARCHAR(32) NOT NULL DEFAULT 'ready'")
    if "error" not in columns:
        statements.append("ALTER TABLE knowledge_documents ADD COLUMN error TEXT")
    if "indexed_at" not in columns:
        statements.append("ALTER TABLE knowledge_documents ADD COLUMN indexed_at DATETIME")
    if "extraction_version" not in columns:
        statements.append("ALTER TABLE knowledge_documents ADD COLUMN extraction_version INTEGER NOT NULL DEFAULT 0")
    if "extraction_warnings" not in columns:
        statements.append("ALTER TABLE knowledge_documents ADD COLUMN extraction_warnings TEXT NOT NULL DEFAULT '[]'")
    if statements:
        with engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
