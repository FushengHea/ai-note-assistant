"""将本地提取器或 OXR 的结果交给上传、索引和笔记生成流程。"""

import os
import re
from dataclasses import dataclass
from pathlib import Path

import httpx
from dotenv import dotenv_values

from app.utils.file_extractor import FileExtractor


class OXRParseError(RuntimeError):
    pass


@dataclass
class ParsedDocument:
    text: str
    sections: list[tuple[int | None, str]]
    parser: str


# 表格图片可能内嵌在 Markdown 或 HTML 中，模型只需要可读内容。
_IMAGE_DATA = re.compile(r"data:image/[\w.+-]+;base64,[A-Za-z0-9+/=]+", re.I)
_MEDIA_TYPES = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
_OXR_CONFIG = Path(__file__).resolve().parents[2] / "oxr.env"


def _page_sections(pages, warnings):
    sections = []
    for index, page in enumerate(pages):
        if not isinstance(page, dict) or page.get("page_num") != index or not isinstance(page.get("blocks"), list):
            return None
        parts = []
        for block in page["blocks"]:
            if not isinstance(block, dict) or not isinstance(block.get("content"), str):
                return None
            kind = block.get("type")
            content = block["content"].strip()
            if kind == "Picture" or not content:
                continue
            if kind == "Title":
                content = "# " + content
            elif kind in {"Formula", "Chemical Equation"} and not content.startswith("$$"):
                content = f"$$\n{content}\n$$"
            elif kind == "Footnote":
                content = f"[^{block['idx']}]: {content}" if "idx" in block else content
            parts.append(_IMAGE_DATA.sub("[内嵌图片]", content))
        if parts:
            sections.append((index + 1, "\n\n".join(parts)))
        else:
            warnings.append(f"OXR 在第 {index + 1} 页未返回可引用的文字，请核对原页。")
    return sections


def _parse_oxr(path, base_url, settings, warnings):
    username = settings.get("AI_NOTE_OXR_BASIC_USERNAME")
    password = settings.get("AI_NOTE_OXR_BASIC_PASSWORD")
    if bool(username) != bool(password):
        raise OXRParseError("OXR 网关认证需要同时配置用户名和密码。")
    try:
        with path.open("rb") as stream:
            response = httpx.post(
                base_url.rstrip("/") + "/parse/sync",
                auth=(username, password) if username else None,
                data={"api_key": settings.get("AI_NOTE_OXR_API_KEY") or "dummy",
                      "output_formats": ["markdown", "json"], "element_formats": '{"table":"markdown"}'},
                files={"file": (path.name, stream, _MEDIA_TYPES[path.suffix.lower()])},
                timeout=httpx.Timeout(180, connect=8),
            )
        response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise OXRParseError("OXR 连接或解析超时，请检查服务或用较短的文档重试。") from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 401:
            raise OXRParseError("OXR 返回 HTTP 401，请核对网关用户名和密码。") from exc
        raise OXRParseError(f"OXR 返回 HTTP {exc.response.status_code}，请核对解析 API 地址及服务状态。") from exc
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise OXRParseError("无法连接 OXR，请检查 AI_NOTE_OXR_BASE_URL 和解析服务。") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise OXRParseError("OXR 返回了无效 JSON，请检查服务地址。") from exc
    if not isinstance(payload, dict) or "code" not in payload:
        raise OXRParseError("OXR 返回格式异常，缺少业务状态码。")
    if payload["code"] != 0:
        raise OXRParseError(f"OXR 解析失败（{payload['code']}）：{payload.get('message', '')}")

    try:
        outputs = payload["data"]["result"]["outputs"]
        markdown = outputs["markdown"]
    except (KeyError, TypeError) as exc:
        raise OXRParseError("OXR 成功响应缺少 Markdown。") from exc
    if not isinstance(markdown, str) or not markdown.strip():
        raise OXRParseError("OXR 未提取到 Markdown 正文。")
    markdown = _IMAGE_DATA.sub("[内嵌图片]", markdown.strip())
    if isinstance(payload.get("warnings"), list):
        warnings.extend(w for w in payload["warnings"] if isinstance(w, str))
    page_data = outputs.get("json")
    pages = page_data.get("pages") if isinstance(page_data, dict) else None
    if isinstance(pages, list) and pages:
        page_warnings = []
        sections = _page_sections(pages, page_warnings)
        if sections is not None:
            if not sections:
                raise OXRParseError("OXR 只返回空页或图片，缺少可生成笔记的文字。")
            warnings.extend(page_warnings)
            return ParsedDocument(markdown, sections, "oxr")
    warnings.append("OXR 未返回可用的分页结构，笔记将引用全文片段。")
    return ParsedDocument(markdown, [(None, markdown)], "oxr")


def parse_document(file_path, warnings: list[str]) -> ParsedDocument:
    path = Path(file_path)
    if path.suffix.lower() in _MEDIA_TYPES:
        # An endpoint override must never inherit credentials belonging to another endpoint.
        settings = os.environ if "AI_NOTE_OXR_BASE_URL" in os.environ else dotenv_values(_OXR_CONFIG, interpolate=False)
        base_url = (settings.get("AI_NOTE_OXR_BASE_URL") or "").strip()
        if base_url:
            return _parse_oxr(path, base_url, settings, warnings)
    sections = FileExtractor.extract_sections(file_path, warnings=warnings)
    return ParsedDocument("\n\n".join(text for _, text in sections), sections, "local")
