from app.models import Note
from app.schemas import NoteCreate, NoteUpdate
from typing import List, Optional
from datetime import datetime

# 内存存储
notes_db: List[Note] = []
note_id_counter = 1

def get_notes(skip: int = 0, limit: int = 100) -> List[Note]:
    return notes_db[skip:skip + limit]

def get_note(note_id: int) -> Optional[Note]:
    for note in notes_db:
        if note.id == note_id:
            return note
    return None

def create_note(note: NoteCreate) -> Note:
    global note_id_counter
    db_note = Note(
        id=note_id_counter,
        title=note.title,
        content=note.content,
        summary=note.summary,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    notes_db.append(db_note)
    note_id_counter += 1
    return db_note

def update_note(note_id: int, note: NoteUpdate) -> Optional[Note]:
    db_note = get_note(note_id)
    if db_note:
        update_data = note.dict(exclude_unset=True)
        for key, value in update_data.items():
            setattr(db_note, key, value)
        db_note.updated_at = datetime.utcnow()
    return db_note

def delete_note(note_id: int) -> Optional[Note]:
    db_note = get_note(note_id)
    if db_note:
        notes_db.remove(db_note)
    return db_note