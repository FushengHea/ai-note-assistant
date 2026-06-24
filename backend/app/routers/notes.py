from fastapi import APIRouter, HTTPException
from app import crud
from app.schemas import Note, NoteCreate, NoteUpdate

router = APIRouter()

@router.get("/notes", response_model=list[Note])
def read_notes(skip: int = 0, limit: int = 100):
    notes = crud.get_notes(skip=skip, limit=limit)
    return notes

@router.get("/notes/{note_id}", response_model=Note)
def read_note(note_id: int):
    db_note = crud.get_note(note_id=note_id)
    if db_note is None:
        raise HTTPException(status_code=404, detail="笔记未找到")
    return db_note

@router.post("/notes", response_model=Note)
def create_note(note: NoteCreate):
    return crud.create_note(note=note)

@router.put("/notes/{note_id}", response_model=Note)
def update_note(note_id: int, note: NoteUpdate):
    db_note = crud.update_note(note_id=note_id, note=note)
    if db_note is None:
        raise HTTPException(status_code=404, detail="笔记未找到")
    return db_note

@router.delete("/notes/{note_id}")
def delete_note(note_id: int):
    db_note = crud.delete_note(note_id=note_id)
    if db_note is None:
        raise HTTPException(status_code=404, detail="笔记未找到")
    return {"message": "笔记删除成功"}