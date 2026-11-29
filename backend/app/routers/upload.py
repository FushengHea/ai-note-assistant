import asyncio
import time
import logging
from typing import Optional
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, model_validator
from app.utils.file_extractor import FileExtractor
from app.utils.document_parser import OXRParseError, parse_document
from app.utils.ai_summarizer import AISummarizer, SummaryGenerationError
from app.utils.word_generator import WordGenerator
from app.utils.config_manager import get_config_manager
from app.schemas import CourseSummaryResponse
from app.utils.note_markup import NoteSources, split_sections
import os
import tempfile
import io
import urllib.parse

logger = logging.getLogger(__name__)

router = APIRouter()

# ── 上传限制 ────────────────────────────────────────────

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# 启动时清理超过 24 小时的残留文件
_cleanup_done = False


def _cleanup_old_uploads():
    """清理超过 24 小时的旧上传文件"""
    global _cleanup_done
    if _cleanup_done:
        return
    _cleanup_done = True
    now = time.time()
    try:
        for name in os.listdir(UPLOAD_DIR):
            path = os.path.join(UPLOAD_DIR, name)
            if os.path.isfile(path) and (now - os.path.getmtime(path)) > 86400:
                os.remove(path)
                logger.info("清理旧上传文件: %s", name)
    except Exception:
        pass  # 清理失败不影响主流程


_cleanup_old_uploads()

# ── 全局单例 ────────────────────────────────────────────

_summarizer: AISummarizer | None = None


def get_summarizer() -> AISummarizer:
    global _summarizer
    if _summarizer is None:
        _summarizer = AISummarizer(get_config_manager())
    return _summarizer


class SummarizeRequest(BaseModel):
    text: str
    provider_id: Optional[str] = None  # 不传则使用当前活跃的 AI


class DocumentSummaryRequest(BaseModel):
    filename: str
    sections: list[tuple[int | None, str]]
    tables: list[tuple[int | None, list[list[str]]]]
    extraction_warnings: list[str]
    provider_id: str | None = None

class GenerateDocxRequest(BaseModel):
    summary_data: dict | None = None
    note_text: str | None = None
    filename: str = "summary.docx"

    @model_validator(mode="after")
    def validate_content(self):
        if (self.summary_data is None) == (self.note_text is None):
            raise ValueError("请提供笔记正文或结构化摘要中的一项")
        if self.note_text is not None and not self.note_text.strip():
            raise ValueError("笔记正文不能为空")
        return self

ALLOWED_EXTENSIONS = {
    "pptx", "pdf", "doc", "docx", "txt",
    "png", "jpg", "jpeg", "bmp", "tiff", "tif", "webp",
}


def _get_ext(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def _extract_upload(content: bytes, extension: str, warnings: list[str]):
    file_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=UPLOAD_DIR, suffix=f".{extension}", delete=False) as buffer:
            file_path = buffer.name
            buffer.write(content)
        return parse_document(file_path, warnings), FileExtractor.extract_tables(file_path)
    finally:
        if file_path is not None:
            try:
                os.remove(file_path)
            except OSError:
                logger.warning("无法删除临时上传文件: %s", file_path)


@router.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """上传文件并提取文本

    限制：
    - 文件大小不超过 {MAX_FILE_SIZE // (1024*1024)} MB
    - 仅支持常见文档和图片格式
    - 提取完成后自动删除临时文件
    """
    extension = _get_ext(file.filename or "")
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型：.{extension}",
        )

    # 先读内容，同时检查大小
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件为空，无法进行总结")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"文件过大（{len(content) / (1024*1024):.1f} MB）。最大支持 {MAX_FILE_SIZE // (1024*1024)} MB。",
        )

    warnings: list[str] = []
    try:
        if extension == "doc":
            # 旧版 DOC 依赖 Word COM，保留原有调用线程。
            document, tables = _extract_upload(content, extension, warnings)
        else:
            document, tables = await asyncio.to_thread(_extract_upload, content, extension, warnings)
    except OXRParseError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文本提取失败: {str(e)}")

    if not document.sections:
        raise HTTPException(status_code=400, detail="文件内容为空，无法进行总结")
    return {"filename": file.filename, "text": document.text, "parser": document.parser,
            "extraction_warnings": warnings, "sections": document.sections, "tables": tables}


@router.post("/summarize-document", response_model=CourseSummaryResponse)
def summarize_document(request: DocumentSummaryRequest):
    summarizer = get_summarizer()
    sources = NoteSources()
    sources.add_document(request.filename, split_sections(request.sections), request.tables)
    try:
        return sources.summarize(summarizer, request.provider_id, request.extraction_warnings, request.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SummaryGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@router.post("/summarize")
async def summarize_text(request: SummarizeRequest):
    """AI 总结文本"""
    summarizer = get_summarizer()
    try:
        # 在线程池中执行同步 AI 调用，避免阻塞事件循环
        summary = await asyncio.to_thread(
            summarizer.summarize_text, request.text, request.provider_id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except SummaryGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"总结失败: {str(e)}")

    return summary

@router.post("/generate-docx")
async def generate_docx(request: GenerateDocxRequest):
    """将编辑后的笔记或结构化摘要导出为 Word 文档。"""
    try:
        output_buffer = io.BytesIO()
        if request.note_text is not None:
            WordGenerator.generate_note_docx(request.note_text, output_buffer)
        else:
            WordGenerator.generate_colored_docx(request.summary_data, output_buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文档生成失败: {str(e)}")

    output_buffer.seek(0)
    return StreamingResponse(
        output_buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(request.filename)}"}
    )
