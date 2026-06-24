from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class Note(BaseModel):
    id: int
    title: str
    content: Optional[str] = None
    summary: Optional[str] = None
    file_path: Optional[str] = None
    created_at: datetime
    updated_at: datetime