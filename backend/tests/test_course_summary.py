import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models, schemas
from app.routers import knowledge
from app.routers import upload
from app.utils import ai_summarizer


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    models.Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def model(monkeypatch):
    summarizer = ai_summarizer.AISummarizer(Mock())
    client = Mock()
    monkeypatch.setattr(summarizer, "_get_client", lambda _: (client, "test-model"))
    monkeypatch.setattr(knowledge, "get_summarizer", lambda: summarizer)
    monkeypatch.setattr(ai_summarizer, "RETRY_DELAY", 0)
    return client.chat.completions.create


def reply(source, suggestions=None, text="与门在输入全为 1 时才输出 1"):
    row = {"text": text, "sources": [source]}
    content = json.dumps({
        "summary": [row],
        "knowledge_points": [row],
        "pitfalls": [],
        "model_supplements": suggestions or [],
    })
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def add_document(db, course, filename, body, page_number):
    document = models.KnowledgeDocument(
        knowledge_base=course, filename=filename, stored_path="missing",
        content=body, extraction_version=knowledge.EXTRACTION_VERSION,
    )
    document.chunks.append(models.KnowledgeChunk(
        chunk_index=0, page_number=page_number, content=body,
    ))
    db.add(document)
    db.commit()
    return document


def test_citations_match_selected_file_and_original_slide(db, model):
    course = models.KnowledgeBase(name="数字逻辑")
    selected = add_document(db, course, "电路.pptx", "A | B | Y\n1 | 1 | 1", 5)
    add_document(db, course, "其他.pdf", "UNSELECTED", 6)
    foreign = add_document(db, models.KnowledgeBase(name="另一门课"), "其他.pdf", "FOREIGN", 8)
    request = schemas.CourseSummaryRequest(document_ids=[selected.id, foreign.id], provider_id="mock")

    with pytest.raises(HTTPException) as exc:
        knowledge.summarize_course(course.id, request, db)
    assert exc.value.status_code == 400
    model.assert_not_called()

    model.return_value = reply("S1", ["试着手写一遍真值表"])
    request.document_ids = [selected.id]
    result = knowledge.summarize_course(course.id, request, db)
    schemas.CourseSummaryResponse.model_validate(result)
    assert result["knowledge_points"] == ["与门在输入全为 1 时才输出 1 [S1]"]
    assert result["pitfalls"] == []
    assert result["model_supplements"] == ["试着手写一遍真值表"]
    assert result["citations"] == [{
        "id": "S1", "document_id": request.document_ids[0], "filename": "电路.pptx",
        "page_number": 5, "chunk_index": 0, "excerpt": "A | B | Y\n1 | 1 | 1",
    }]
    prompt = model.call_args.kwargs["messages"][1]["content"]
    assert "第 5 张幻灯片" in prompt and "UNSELECTED" not in prompt


def test_merge_cannot_invent_source_or_use_unseen_ids(db, model):
    course = models.KnowledgeBase(name="数字逻辑")
    document = add_document(db, course, "原文.txt", "正文", None)
    for i in range(1, 5):
        document.chunks.append(models.KnowledgeChunk(
            chunk_index=i, page_number=None, content=f"原文片段 {i + 1}",
        ))
    db.commit()
    request = schemas.CourseSummaryRequest(document_ids=[document.id], provider_id="mock")
    # S5 exists in the document, but not in the first batch.
    model.side_effect = [
        reply("S5"), reply("S1"), reply("S5"),
        reply("S2"), reply("S99"), reply("S5"),
    ]
    result = knowledge.summarize_course(course.id, request, db)
    assert model.call_count == 6
    assert [c["id"] for c in result["citations"]] == ["S5"]
    assert result["citations"][0]["excerpt"] == "原文片段 5"


def test_local_upload_summary_preserves_page_citations_and_table(model, monkeypatch):
    monkeypatch.setattr(upload, "get_summarizer", knowledge.get_summarizer)
    model.return_value = reply("S3", text="当编号 2 和 1 同时有效时，优先编码器输出 10。")
    request = upload.DocumentSummaryRequest(
        filename="数字逻辑.pptx",
        sections=[(1, "编码器定义"), (2, "真值表"), (3, "优先编码器选择编号 2，输出 10。")],
        tables=[(2, [["D", "Y"], ["1", "1"]])],
        provider_id="mock",
        extraction_warnings=[],
    )
    result = upload.summarize_document(request)
    assert [citation["page_number"] for citation in result["citations"]] == [3, 2]
    assert result["citations"][0]["document_id"] is None
    assert result["tables"] == [{"source_id": "S4", "rows": [["D", "Y"], ["1", "1"]]}]
    assert "# 数字逻辑" in result["note_text"]
    assert "[S3] 数字逻辑.pptx · 第 3 张幻灯片" in result["note_text"]


def test_legacy_file_is_reindexed_with_warnings_once(db, model, monkeypatch, tmp_path):
    course = models.KnowledgeBase(name="数字逻辑")
    document = add_document(db, course, "扫描.pdf", "之前的索引", None)
    old_file = tmp_path / "legacy.pdf"
    old_file.touch()
    document.stored_path = str(old_file)
    document.extraction_version = 0
    db.commit()

    def extract(_, *, warnings):
        warnings.append("第 3 页未能完成 OCR")
        return [(2, "新版逐页提取内容")]

    method = Mock(side_effect=extract)
    monkeypatch.setattr(knowledge.FileExtractor, "extract_sections", method)
    model.return_value = reply("S1")
    course_id = course.id
    request = schemas.CourseSummaryRequest(document_ids=[document.id], provider_id="mock")

    for _ in range(2):
        result = knowledge.summarize_course(course_id, request, db)
        assert result["citations"][0]["page_number"] == 2
        assert result["citations"][0]["excerpt"] == "新版逐页提取内容"
        assert result["extraction_warnings"] == ["扫描.pdf：第 3 页未能完成 OCR"]
    method.assert_called_once()
    document_id = request.document_ids[0]
    expected = ["第 3 页未能完成 OCR"]
    assert knowledge.read_document_content(document_id, db)["extraction_warnings"] == expected
    course = schemas.KnowledgeBase.model_validate(knowledge.list_knowledge_bases(db)[0])
    assert course.documents[0].extraction_warnings == expected
