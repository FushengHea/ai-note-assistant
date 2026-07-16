import asyncio
import time
import logging
from typing import Optional
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from app.utils.file_extractor import FileExtractor
from app.utils.ai_summarizer import AISummarizer
from app.utils.word_generator import WordGenerator
from app.utils.config_manager import get_config_manager
import os
import shutil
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

class GenerateDocxRequest(BaseModel):
    summary_data: dict
    filename: str = "summary.docx"

ALLOWED_EXTENSIONS = {
    "pptx", "pdf", "doc", "docx", "txt",
    "png", "jpg", "jpeg", "bmp", "tiff", "tif", "webp",
}


def _get_ext(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


@router.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """上传文件并提取文本

    限制：
    - 文件大小不超过 {MAX_FILE_SIZE // (1024*1024)} MB
    - 仅支持常见文档和图片格式
    - 提取完成后自动删除临时文件
    """
    if _get_ext(file.filename) not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型：.{_get_ext(file.filename)}",
        )

    # 先读内容，同时检查大小
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"文件过大（{len(content) / (1024*1024):.1f} MB）。最大支持 {MAX_FILE_SIZE // (1024*1024)} MB。",
        )

    # 写入临时文件
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    try:
        with open(file_path, "wb") as buffer:
            buffer.write(content)

        text = FileExtractor.extract_text(file_path)
        if not text or not text.strip():
            raise HTTPException(status_code=400, detail="文件内容为空，无法进行总结")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文本提取失败: {str(e)}")
    finally:
        # 提取完成后立刻删除临时文件
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except Exception:
            pass

    return {"filename": file.filename, "text": text}

@router.post("/summarize")
async def summarize_text(request: SummarizeRequest):
    """AI 总结文本"""
    summarizer = get_summarizer()
    try:
        # 在线程池中执行同步 AI 调用，避免阻塞事件循环
        summary = await asyncio.to_thread(
            summarizer.summarize_text, request.text, request.provider_id
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"总结失败: {str(e)}")

    return summary

@router.post("/generate-docx")
async def generate_docx(request: GenerateDocxRequest):
    """生成带颜色的 Word 文档并返回下载内容"""
    try:
        output_buffer = io.BytesIO()
        WordGenerator.generate_colored_docx(request.summary_data, output_buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文档生成失败: {str(e)}")

    output_buffer.seek(0)
    return StreamingResponse(
        output_buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(request.filename)}"}
    )