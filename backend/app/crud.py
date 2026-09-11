"""笔记 CRUD —— 基于 SQLAlchemy + SQLite"""

from typing import Optional

from sqlalchemy.orm import Session

from app import models
from app.schemas import NoteCreate, NoteUpdate


def get_notes(db: Session, skip: int = 0, limit: int = 100) -> list[models.Note]:
    return (
        db.query(models.Note)
        .order_by(models.Note.updated_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_note(db: Session, note_id: int) -> Optional[models.Note]:
    return db.query(models.Note).filter(models.Note.id == note_id).first()


def create_note(db: Session, note: NoteCreate) -> models.Note:
    db_note = models.Note(
        title=note.title,
        content=note.content,
        summary=note.summary,
    )
    db.add(db_note)
    db.commit()
    db.refresh(db_note)
    return db_note


def update_note(db: Session, note_id: int, note: NoteUpdate) -> Optional[models.Note]:
    db_note = get_note(db, note_id)
    if db_note is None:
        return None
    update_data = note.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_note, key, value)
    db.commit()
    db.refresh(db_note)
    return db_note


def delete_note(db: Session, note_id: int) -> Optional[models.Note]:
    db_note = get_note(db, note_id)
    if db_note is None:
        return None
    db.delete(db_note)
    db.commit()
    return db_note
