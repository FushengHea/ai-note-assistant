"""Persistent knowledge bases, source citations, conversations and backup APIs."""

import asyncio
import io
import json
import os
import re
import shutil
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.routers.upload import ALLOWED_EXTENSIONS, MAX_FILE_SIZE, get_summarizer
from app.utils.ai_summarizer import SummaryGenerationError
from app.utils.config_manager import get_config_manager
from app.utils.file_extractor import FileExtractor

try:
    import fitz
except ImportError:
    fitz = None

router = APIRouter()
PROJECT_ROOT = Path(__file__).resolve().parents[3]
KNOWLEDGE_DIR = Path(
    os.getenv("AI_NOTE_KNOWLEDGE_DIR", str(PROJECT_ROOT / "uploads" / "knowledge"))
).resolve()
KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
MAX_BACKUP_SIZE = 250 * 1024 * 1024
EXTRACTION_VERSION = 1
_index_lock = Lock()


def _base_or_404(db: Session, base_id: int) -> models.KnowledgeBase:
    item = db.query(models.KnowledgeBase).filter(models.KnowledgeBase.id == base_id).first()
    if item is None:
        raise HTTPException(status_code=404, detail="知识库未找到")
    return item


def _document_or_404(db: Session, document_id: int) -> models.KnowledgeDocument:
    item = db.query(models.KnowledgeDocument).filter(
        models.KnowledgeDocument.id == document_id
    ).first()
    if item is None:
        raise HTTPException(status_code=404, detail="知识文件未找到")
    return item


def _split_sections(sections: list[tuple[int | None, str]]) -> list[dict]:
    result = []
    chunk_index = 0
    for page_number, text in sections:
        clean = text.strip()
        for start in range(0, len(clean), 1200):
            chunk = clean[start:start + 1400].strip()
            if chunk:
                result.append({
                    "chunk_index": chunk_index,
                    "page_number": page_number,
                    "content": chunk,
                })
                chunk_index += 1
    return result


def _index_document(
    db: Session, document: models.KnowledgeDocument, *, only_if_stale: bool = False
) -> None:
    with _index_lock:
        # A concurrent retry may already have rebuilt this document.
        db.refresh(document)
        if only_if_stale and document.extraction_version >= EXTRACTION_VERSION:
            return
        warnings: list[str] = []
        sections = FileExtractor.extract_sections(document.stored_path, warnings=warnings)
        chunks = _split_sections(sections)
        if not chunks:
            raise ValueError("未提取到可索引文本")
        document.content = "\n\n".join(text for _, text in sections)
        document.chunks = [models.KnowledgeChunk(**chunk) for chunk in chunks]
        document.status = "ready"
        document.error = None
        document.indexed_at = datetime.now(timezone.utc)
        document.extraction_version = EXTRACTION_VERSION
        document.extraction_warnings = warnings
        db.commit()
        db.refresh(document)


@router.get("/knowledge-bases", response_model=list[schemas.KnowledgeBase])
def list_knowledge_bases(db: Session = Depends(get_db)):
    return db.query(models.KnowledgeBase).order_by(models.KnowledgeBase.updated_at.desc()).all()


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    bases = db.query(models.KnowledgeBase).order_by(models.KnowledgeBase.updated_at.desc()).all()
    documents = db.query(models.KnowledgeDocument).all()
    conversations = db.query(models.Conversation).order_by(models.Conversation.updated_at.desc()).all()
    return {
        "notes": db.query(models.Note).count(),
        "knowledge_bases": len(bases),
        "documents": len(documents),
        "ready_documents": sum(1 for item in documents if item.status in (None, "ready")),
        "failed_documents": sum(1 for item in documents if item.status == "failed"),
        "review_due": 0,
        "storage_bytes": sum(item.size or 0 for item in documents),
        "recent_courses": [
            {
                "id": item.id,
                "name": item.name,
                "documents": len(item.documents),
                "updated_at": item.updated_at,
            }
            for item in bases[:5]
        ],
        "recent_conversations": [
            {
                "id": item.id,
                "title": item.title,
                "knowledge_base_id": item.knowledge_base_id,
                "updated_at": item.updated_at,
            }
            for item in conversations[:5]
        ],
    }


@router.get("/search")
def global_search(q: str, db: Session = Depends(get_db)):
    keyword = q.strip().lower()
    if not keyword:
        return []
    results = []
    for note in db.query(models.Note).all():
        haystack = f"{note.title}\n{note.content or ''}\n{note.summary or ''}".lower()
        if keyword in haystack:
            results.append({
                "type": "note", "id": note.id, "title": note.title,
                "subtitle": "笔记", "workspace": "notes",
            })
    for base in db.query(models.KnowledgeBase).all():
        if keyword in f"{base.name}\n{base.description or ''}".lower():
            results.append({
                "type": "knowledge_base", "id": base.id, "title": base.name,
                "subtitle": f"课程 · {len(base.documents)} 份资料", "workspace": "knowledge",
            })
        for document in base.documents:
            if keyword in document.filename.lower():
                results.append({
                    "type": "document", "id": document.id, "title": document.filename,
                    "subtitle": f"课程资料 · {base.name}", "workspace": "knowledge",
                })
    for conversation in db.query(models.Conversation).all():
        message_text = "\n".join(item.content for item in conversation.messages)
        if keyword in f"{conversation.title}\n{message_text}".lower():
            results.append({
                "type": "conversation", "id": conversation.id,
                "title": conversation.title, "subtitle": "AI 会话", "workspace": "qa",
                "knowledge_base_id": conversation.knowledge_base_id,
            })
    return results[:50]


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
    document = models.KnowledgeDocument(
        knowledge_base_id=base_id,
        filename=filename,
        stored_path=str(stored_path),
        content="",
        size=len(content),
        status="processing",
    )
    db.add(document)
    base.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(document)
    try:
        stored_path.write_bytes(content)
        await asyncio.to_thread(_index_document, db, document)
        return document
    except Exception as exc:
        db.rollback()
        document.status = "failed"
        document.error = str(exc)[:1000]
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"文件已保存，但解析/索引失败：{exc}。可在文件列表中重试。",
        ) from exc


@router.post("/knowledge-documents/{document_id}/retry", response_model=schemas.KnowledgeDocument)
async def retry_document(document_id: int, db: Session = Depends(get_db)):
    document = _document_or_404(db, document_id)
    has_existing_index = document.status == "ready" and bool(document.content.strip())
    document.status = "processing"
    document.error = None
    db.commit()
    try:
        await asyncio.to_thread(_index_document, db, document)
        return document
    except Exception as exc:
        db.rollback()
        document.status = "ready" if has_existing_index else "failed"
        document.error = str(exc)[:1000]
        db.commit()
        raise HTTPException(status_code=400, detail=f"重新索引失败：{exc}") from exc


@router.get("/knowledge-documents/{document_id}/file")
def read_document_file(document_id: int, db: Session = Depends(get_db)):
    document = _document_or_404(db, document_id)
    path = Path(document.stored_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="原文件不存在")
    return FileResponse(path, filename=document.filename, content_disposition_type="inline")


@router.get("/knowledge-documents/{document_id}/content")
def read_document_content(document_id: int, db: Session = Depends(get_db)):
    document = _document_or_404(db, document_id)
    return {
        "id": document.id,
        "knowledge_base_id": document.knowledge_base_id,
        "filename": document.filename,
        "status": document.status,
        "extraction_warnings": document.extraction_warnings,
        "content": document.content or "",
    }


@router.get("/knowledge-documents/{document_id}/pages/{page_number}/preview")
def preview_document_page(document_id: int, page_number: int, db: Session = Depends(get_db)):
    document = _document_or_404(db, document_id)
    path = Path(document.stored_path)
    if path.suffix.lower() != ".pdf" or fitz is None:
        raise HTTPException(status_code=400, detail="只有 PDF 文件支持内嵌页面预览")
    try:
        pdf = fitz.open(path)
        if page_number < 1 or page_number > len(pdf):
            pdf.close()
            raise HTTPException(status_code=404, detail="PDF 页码不存在")
        pixmap = pdf[page_number - 1].get_pixmap(matrix=fitz.Matrix(1.35, 1.35), alpha=False)
        image = pixmap.tobytes("png")
        pdf.close()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF 页面渲染失败：{exc}") from exc
    return StreamingResponse(io.BytesIO(image), media_type="image/png")


@router.delete("/knowledge-documents/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    document = _document_or_404(db, document_id)
    path = Path(document.stored_path)
    db.delete(document)
    db.commit()
    path.unlink(missing_ok=True)
    return {"message": "文件已移出知识库"}


def _terms(question: str) -> list[str]:
    latin = re.findall(r"[a-zA-Z0-9_]{2,}", question.lower())
    chinese = re.findall(r"[\u4e00-\u9fff]", question)
    pairs = ["".join(chinese[i:i + 2]) for i in range(max(0, len(chinese) - 1))]
    return list(dict.fromkeys(latin + pairs))


def _ensure_chunks(db: Session, document: models.KnowledgeDocument) -> None:
    if document.chunks or not document.content.strip():
        return
    for chunk in _split_sections([(None, document.content)]):
        document.chunks.append(models.KnowledgeChunk(**chunk))
    document.status = "ready"
    document.indexed_at = document.indexed_at or document.created_at
    db.commit()


@router.post("/knowledge-bases/{base_id}/summarize", response_model=schemas.CourseSummaryResponse)
def summarize_course(base_id: int, payload: schemas.CourseSummaryRequest, db: Session = Depends(get_db)):
    documents = {item.id: item for item in _base_or_404(db, base_id).documents}
    document_ids = list(dict.fromkeys(payload.document_ids))
    if any(document_id not in documents for document_id in document_ids):
        raise HTTPException(status_code=400, detail="部分所选资料不属于当前课程")

    sources = []
    citations = []
    warnings = []
    for document_id in document_ids:
        document = documents[document_id]
        suffix = Path(document.filename).suffix.lower()
        if document.extraction_version < EXTRACTION_VERSION and suffix in (".pdf", ".pptx"):
            if Path(document.stored_path).is_file():
                try:
                    _index_document(db, document, only_if_stale=True)
                except Exception as exc:
                    db.rollback()
                    warnings.append(f"{document.filename}：重新解析失败，已使用现有索引。{exc}")
            else:
                warnings.append(f"{document.filename}：原文件缺失，已使用现有索引。")
        if document.status not in (None, "ready"):
            raise HTTPException(status_code=400, detail=f"《{document.filename}》尚未完成解析，请先重新解析。")
        if document.error:
            warnings.append(f"{document.filename}：最近一次重新解析失败。{document.error}")

        _ensure_chunks(db, document)
        chunks = sorted(document.chunks, key=lambda item: item.chunk_index)
        if not any(chunk.content.strip() for chunk in chunks):
            raise HTTPException(status_code=400, detail=f"《{document.filename}》没有可用于生成摘要的正文。")
        warnings.extend(f"{document.filename}：{message}" for message in document.extraction_warnings)
        for chunk in chunks:
            if not chunk.content.strip():
                continue
            source_id = f"S{len(sources) + 1}"
            if chunk.page_number is None:
                location = f"片段 {chunk.chunk_index + 1}"
            elif suffix == ".pptx":
                location = f"第 {chunk.page_number} 张幻灯片"
            else:
                location = f"第 {chunk.page_number} 页"
            sources.append((source_id, f"[{source_id}] {document.filename}，{location}\n{chunk.content}"))
            citations.append({
                "id": source_id,
                "document_id": document.id,
                "filename": document.filename,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "excerpt": chunk.content[:280],
            })

    db.close()
    try:
        result = get_summarizer().summarize_course(sources, payload.provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SummaryGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    cited_ids = result.pop("citation_ids")
    result["citations"] = [citation for citation in citations if citation["id"] in cited_ids]
    result["extraction_warnings"] = warnings
    return result


def _retrieve(db: Session, documents: list[models.KnowledgeDocument], question: str):
    terms = _terms(question)
    ranked = []
    for document in documents:
        if document.status not in (None, "ready"):
            continue
        _ensure_chunks(db, document)
        for chunk in document.chunks:
            score = sum(chunk.content.lower().count(term) for term in terms)
            ranked.append((score, document, chunk))
    ranked.sort(key=lambda row: (row[0], -row[2].chunk_index), reverse=True)
    citations = []
    context_parts = []
    for index, (_, document, chunk) in enumerate(ranked[:6], start=1):
        citation = {
            "document_id": document.id,
            "filename": document.filename,
            "page_number": chunk.page_number,
            "chunk_index": chunk.chunk_index,
            "excerpt": chunk.content[:280].replace("\n", " "),
        }
        citations.append(citation)
        location = f"第 {chunk.page_number} 页" if chunk.page_number else f"片段 {chunk.chunk_index + 1}"
        context_parts.append(f"[S{index}] {document.filename}，{location}\n{chunk.content}")
    return "\n\n".join(context_parts)[:12000], citations


def _message_dict(message: models.ChatMessage) -> dict:
    try:
        citations = json.loads(message.citations_json or "[]")
    except json.JSONDecodeError:
        citations = []
    return {
        "id": message.id,
        "role": message.role,
        "content": message.content,
        "citations": citations,
        "created_at": message.created_at,
    }


def _conversation_dict(conversation: models.Conversation, include_messages: bool = True) -> dict:
    return {
        "id": conversation.id,
        "knowledge_base_id": conversation.knowledge_base_id,
        "title": conversation.title,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
        "messages": [_message_dict(item) for item in conversation.messages] if include_messages else [],
    }


@router.get("/conversations", response_model=list[schemas.Conversation])
def list_conversations(knowledge_base_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(models.Conversation)
    query = query.filter(
        models.Conversation.knowledge_base_id.is_(None)
        if knowledge_base_id is None
        else models.Conversation.knowledge_base_id == knowledge_base_id
    )
    items = query.order_by(models.Conversation.updated_at.desc()).all()
    return [_conversation_dict(item, include_messages=False) for item in items]


@router.post("/conversations", response_model=schemas.Conversation, status_code=201)
def create_conversation(payload: schemas.ConversationCreate, db: Session = Depends(get_db)):
    if payload.knowledge_base_id is not None:
        _base_or_404(db, payload.knowledge_base_id)
    item = models.Conversation(
        knowledge_base_id=payload.knowledge_base_id, title=payload.title.strip()
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _conversation_dict(item)


@router.get("/conversations/{conversation_id}", response_model=schemas.Conversation)
def read_conversation(conversation_id: int, db: Session = Depends(get_db)):
    item = db.query(models.Conversation).filter(models.Conversation.id == conversation_id).first()
    if item is None:
        raise HTTPException(status_code=404, detail="会话未找到")
    return _conversation_dict(item)


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)):
    item = db.query(models.Conversation).filter(models.Conversation.id == conversation_id).first()
    if item is None:
        raise HTTPException(status_code=404, detail="会话未找到")
    db.delete(item)
    db.commit()
    return {"message": "会话已删除"}


@router.post("/questions", response_model=schemas.QuestionResponse)
async def ask_question(payload: schemas.QuestionRequest, db: Session = Depends(get_db)):
    documents = []
    if payload.knowledge_base_id is not None:
        documents = list(_base_or_404(db, payload.knowledge_base_id).documents)
        if payload.document_ids is not None:
            requested_ids = set(payload.document_ids)
            documents = [item for item in documents if item.id in requested_ids]
            if len(documents) != len(requested_ids):
                raise HTTPException(status_code=400, detail="部分所选资料不属于当前课程")
    conversation = None
    if payload.conversation_id is not None:
        conversation = db.query(models.Conversation).filter(
            models.Conversation.id == payload.conversation_id
        ).first()
        if conversation is None:
            raise HTTPException(status_code=404, detail="会话未找到")
        if conversation.knowledge_base_id != payload.knowledge_base_id:
            raise HTTPException(status_code=400, detail="会话与所选知识库不匹配")
    if conversation is None:
        conversation = models.Conversation(
            knowledge_base_id=payload.knowledge_base_id, title=payload.question.strip()[:40]
        )
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    history = [{"role": item.role, "content": item.content} for item in conversation.messages[-8:]]
    context, citations = _retrieve(db, documents, payload.question)
    try:
        answer = await asyncio.to_thread(
            get_summarizer().answer_question,
            payload.question,
            context,
            payload.provider_id,
            history,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    conversation.messages.extend([
        models.ChatMessage(role="user", content=payload.question),
        models.ChatMessage(
            role="assistant", content=answer,
            citations_json=json.dumps(citations, ensure_ascii=False),
        ),
    ])
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "answer": answer,
        "sources": list(dict.fromkeys(item["filename"] for item in citations)),
        "citations": citations,
        "conversation_id": conversation.id,
    }


@router.get("/backup")
def export_backup(include_api_keys: bool = False, db: Session = Depends(get_db)):
    manifest = {
        "version": 2,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "notes": [
            {"title": item.title, "content": item.content, "summary": item.summary}
            for item in db.query(models.Note).all()
        ],
    }
    if include_api_keys:
        manifest["providers"] = get_config_manager().list_providers(mask=False)
    bases = []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for base in db.query(models.KnowledgeBase).all():
            base_data = {"name": base.name, "description": base.description, "documents": []}
            for document in base.documents:
                archive_name = None
                source = Path(document.stored_path)
                if source.is_file():
                    archive_name = f"files/{uuid.uuid4().hex}{source.suffix.lower()}"
                    archive.write(source, archive_name)
                base_data["documents"].append({
                    "filename": document.filename,
                    "size": document.size,
                    "status": document.status,
                    "error": document.error,
                    "extraction_version": document.extraction_version,
                    "extraction_warnings": document.extraction_warnings,
                    "content": document.content,
                    "archive_name": archive_name,
                    "chunks": [
                        {"chunk_index": c.chunk_index, "page_number": c.page_number, "content": c.content}
                        for c in document.chunks
                    ],
                })
            bases.append(base_data)
        manifest["knowledge_bases"] = bases
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    buffer.seek(0)
    filename = f"ai-learning-backup-{datetime.now().strftime('%Y%m%d-%H%M')}.zip"
    return StreamingResponse(
        buffer, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/restore")
async def restore_backup(file: UploadFile = File(...), db: Session = Depends(get_db)):
    payload = await file.read()
    if len(payload) > MAX_BACKUP_SIZE:
        raise HTTPException(status_code=413, detail="备份文件过大")
    try:
        with zipfile.ZipFile(io.BytesIO(payload), "r") as archive:
            manifest = json.loads(archive.read("manifest.json"))
            restored_notes = 0
            restored_bases = 0
            for note in manifest.get("notes", []):
                db.add(models.Note(
                    title=note.get("title") or "恢复的笔记",
                    content=note.get("content"), summary=note.get("summary"),
                ))
                restored_notes += 1
            restored_providers = 0
            manager = get_config_manager()
            existing = {
                (item.get("name"), item.get("base_url"), item.get("model"))
                for item in manager.list_providers(mask=False)
            }
            for provider in manifest.get("providers", []):
                identity = (provider.get("name"), provider.get("base_url"), provider.get("model"))
                if identity in existing or not provider.get("api_key"):
                    continue
                manager.add_provider(
                    name=provider.get("name") or "恢复的模型",
                    api_key=provider["api_key"],
                    base_url=provider.get("base_url") or "https://api.deepseek.com",
                    model=provider.get("model") or "deepseek-chat",
                )
                restored_providers += 1
            for base_data in manifest.get("knowledge_bases", []):
                base = models.KnowledgeBase(
                    name=base_data.get("name") or "恢复的知识库",
                    description=base_data.get("description"),
                )
                db.add(base)
                db.flush()
                directory = KNOWLEDGE_DIR / str(base.id)
                directory.mkdir(parents=True, exist_ok=True)
                for doc_data in base_data.get("documents", []):
                    archive_name = doc_data.get("archive_name")
                    suffix = Path(doc_data.get("filename") or "source.txt").suffix
                    stored = directory / f"{uuid.uuid4().hex}{suffix}"
                    if archive_name and archive_name in archive.namelist():
                        stored.write_bytes(archive.read(archive_name))
                    document = models.KnowledgeDocument(
                        filename=doc_data.get("filename") or "source",
                        stored_path=str(stored), content=doc_data.get("content") or "",
                        size=doc_data.get("size") or 0,
                        status=doc_data.get("status") or "ready",
                        error=doc_data.get("error"), indexed_at=datetime.now(timezone.utc),
                        extraction_version=doc_data.get("extraction_version", 0),
                        extraction_warnings=doc_data.get("extraction_warnings") or [],
                    )
                    for chunk in doc_data.get("chunks", []):
                        document.chunks.append(models.KnowledgeChunk(
                            chunk_index=chunk.get("chunk_index", 0),
                            page_number=chunk.get("page_number"),
                            content=chunk.get("content") or "",
                        ))
                    base.documents.append(document)
                restored_bases += 1
            db.commit()
    except (KeyError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail="无效或损坏的备份文件") from exc
    except Exception:
        db.rollback()
        raise
    return {
        "message": "恢复完成", "notes": restored_notes,
        "knowledge_bases": restored_bases, "providers": restored_providers,
    }
