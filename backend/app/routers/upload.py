import asyncio
from typing import Optional
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from app.utils.file_extractor import FileExtractor
from app.utils.ai_summarizer import AISummarizer
from app.utils.word_generator import WordGenerator
from app.utils.config_manager import ConfigManager, get_config_manager
import os
import shutil
import io
import urllib.parse

router = APIRouter()

# 全局单例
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

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """上传文件并提取文本"""
    if file.filename.split('.')[-1].lower() not in ['pptx', 'pdf', 'doc', 'docx', 'txt', 'png', 'jpg', 'jpeg', 'bmp', 'tiff', 'tif', 'webp']:
        raise HTTPException(status_code=400, detail="不支持的文件类型")

    file_path = os.path.join(UPLOAD_DIR, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # 提取文本
    try:
        text = FileExtractor.extract_text(file_path)
        if not text or not text.strip():
            raise HTTPException(status_code=400, detail="文件内容为空，无法进行总结")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文本提取失败: {str(e)}")

    return {"filename": file.filename, "text": text, "file_path": file_path}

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