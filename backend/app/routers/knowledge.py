"""Persistent subject knowledge bases and retrieval-augmented Q&A."""

import asyncio
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.routers.upload import ALLOWED_EXTENSIONS, MAX_FILE_SIZE, get_summarizer
from app.utils.file_extractor import FileExtractor

router = APIRouter()
PROJECT_ROOT = Path(__file__).resolve().parents[3]
KNOWLEDGE_DIR = PROJECT_ROOT / "uploads" / "knowledge"
KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)


def _base_or_404(db: Session, base_id: int) -> models.KnowledgeBase:
    item = db.query(models.KnowledgeBase).filter(models.KnowledgeBase.id == base_id).first()
    if item is None:
        raise HTTPException(status_code=404, detail="知识库未找到")
    return item


@router.get("/knowledge-bases", response_model=list[schemas.KnowledgeBase])
def list_knowledge_bases(db: Session = Depends(get_db)):
    return db.query(models.KnowledgeBase).order_by(models.KnowledgeBase.updated_at.desc()).all()


@router.post("/knowledge-bases", response_model=schemas.KnowledgeBase, status_code=201)
def create_knowledge_base(payload: schemas.KnowledgeBaseCreate, db: Session = Depends(get_db)):
    item = models.KnowledgeBase(name=payload.name.strip(), description=payload.description)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/knowledge-bases/{base_id}")
def delete_knowledge_base(base_id: int, db: Session = Depends(get_db)):
    item = _base_or_404(db, base_id)
    directory = KNOWLEDGE_DIR / str(base_id)
    db.delete(item)
    db.commit()
    if directory.exists():
        shutil.rmtree(directory, ignore_errors=True)
    return {"message": "知识库已删除"}


@router.post(
    "/knowledge-bases/{base_id}/documents",
    response_model=schemas.KnowledgeDocument,
    status_code=201,
)
async def add_document(
    base_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)
):
    base = _base_or_404(db, base_id)
    filename = Path(file.filename or "未命名文件").name
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型：.{ext}")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="文件过大，最大支持 50 MB")

    directory = KNOWLEDGE_DIR / str(base_id)
    directory.mkdir(parents=True, exist_ok=True)
    stored_path = directory / f"{uuid.uuid4().hex}.{ext}"
    try:
        stored_path.write_bytes(content)
        text = await asyncio.to_thread(FileExtractor.extract_text, str(stored_path))
        if not text.strip():
            raise ValueError("未提取到文本")
        document = models.KnowledgeDocument(
            knowledge_base_id=base_id,
            filename=filename,
            stored_path=str(stored_path),
            content=text,
            size=len(content),
        )
        db.add(document)
        base.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(document)
        return document
    except Exception as exc:
        stored_path.unlink(missing_ok=True)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=400, detail=f"文件入库失败：{exc}") from exc


@router.delete("/knowledge-documents/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    document = db.query(models.KnowledgeDocument).filter(
        models.KnowledgeDocument.id == document_id
    ).first()
    if document is None:
        raise HTTPException(status_code=404, detail="知识文件未找到")
    path = Path(document.stored_path)
    db.delete(document)
    db.commit()
    path.unlink(missing_ok=True)
    return {"message": "文件已移出知识库"}


def _terms(question: str) -> list[str]:
    latin = re.findall(r"[a-zA-Z0-9_]{2,}", question.lower())
    chinese = [c for c in re.findall(r"[\u4e00-\u9fff]", question)]
    pairs = ["".join(chinese[i:i + 2]) for i in range(max(0, len(chinese) - 1))]
    return list(dict.fromkeys(latin + pairs))


def _retrieve(documents: list[models.KnowledgeDocument], question: str) -> tuple[str, list[str]]:
    terms = _terms(question)
    ranked = []
    for document in documents:
        text = document.content or ""
        chunks = [text[i:i + 1800] for i in range(0, len(text), 1600)]
        for index, chunk in enumerate(chunks):
            lowered = chunk.lower()
            score = sum(lowered.count(term) for term in terms)
            ranked.append((score, document.filename, index, chunk))
    ranked.sort(key=lambda row: (row[0], -row[2]), reverse=True)
    selected = ranked[:6]
    sources = list(dict.fromkeys(row[1] for row in selected if row[3].strip()))
    context = "\n\n".join(
        f"【来源：{filename}】\n{chunk}" for _, filename, _, chunk in selected if chunk.strip()
    )
    return context[:10000], sources


@router.post("/questions", response_model=schemas.QuestionResponse)
async def ask_question(payload: schemas.QuestionRequest, db: Session = Depends(get_db)):
    documents = []
    if payload.knowledge_base_id is not None:
        base = _base_or_404(db, payload.knowledge_base_id)
        documents = list(base.documents)
    context, sources = _retrieve(documents, payload.question)
    try:
        answer = await asyncio.to_thread(
            get_summarizer().answer_question,
            payload.question,
            context,
            payload.provider_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"answer": answer, "sources": sources}
