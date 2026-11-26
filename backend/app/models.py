"""SQLAlchemy ORM 模型"""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.database import Base


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(256), nullable=False)
    content = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)
    file_path = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class KnowledgeBase(Base):
    """A user-owned subject knowledge base."""

    __tablename__ = "knowledge_bases"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    documents = relationship(
        "KnowledgeDocument", cascade="all, delete-orphan", back_populates="knowledge_base"
    )
    conversations = relationship(
        "Conversation", cascade="all, delete-orphan", back_populates="knowledge_base"
    )


class KnowledgeDocument(Base):
    """A persisted source file and its extracted text."""

    __tablename__ = "knowledge_documents"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    knowledge_base_id = Column(
        Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename = Column(String(256), nullable=False)
    stored_path = Column(String(512), nullable=False)
    content = Column(Text, nullable=False, default="")
    size = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="ready")
    error = Column(Text, nullable=True)
    indexed_at = Column(DateTime, nullable=True)
    extraction_version = Column(Integer, nullable=False, default=0)
    extraction_warnings = Column(JSON, nullable=False, default=list, server_default="[]")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    knowledge_base = relationship("KnowledgeBase", back_populates="documents")
    chunks = relationship(
        "KnowledgeChunk", cascade="all, delete-orphan", back_populates="document"
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    document_id = Column(
        Integer, ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index = Column(Integer, nullable=False)
    page_number = Column(Integer, nullable=True)
    content = Column(Text, nullable=False)
    document = relationship("KnowledgeDocument", back_populates="chunks")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    knowledge_base_id = Column(
        Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title = Column(String(200), nullable=False, default="新会话")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    knowledge_base = relationship("KnowledgeBase", back_populates="conversations")
    messages = relationship(
        "ChatMessage", cascade="all, delete-orphan", back_populates="conversation",
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    conversation_id = Column(
        Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=False)
    citations_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    conversation = relationship("Conversation", back_populates="messages")
