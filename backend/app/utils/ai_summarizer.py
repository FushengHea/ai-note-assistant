"""AI 摘要生成器 —— 支持多 AI 提供商动态切换"""

import hashlib
import json
import logging
import re
import time
from collections import OrderedDict
from typing import Any, Optional

from openai import OpenAI

from app.utils.config_manager import ConfigManager

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
RETRY_DELAY = 2
MAX_CACHE_SIZE = 100


class AISummarizer:
    """AI 摘要生成器，支持运行时切换提供商"""

    def __init__(self, config_manager: ConfigManager):
        self._config = config_manager
        self._clients: dict[str, tuple[OpenAI, str]] = {}
        self._cache: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def _get_client(self, provider_id: str) -> tuple[OpenAI, str]:
        """获取或缓存 (OpenAI 客户端, 模型名)"""
        if provider_id not in self._clients:
            provider = self._config.get_provider(provider_id, mask=False)
            if not provider:
                raise ValueError(f"AI 提供商 '{provider_id}' 未找到")
            self._clients[provider_id] = (
                OpenAI(
                    api_key=provider["api_key"],
                    base_url=provider["base_url"],
                ),
                provider["model"],
            )
        return self._clients[provider_id]

    def invalidate_cache(self, provider_id: str) -> None:
        """提供商变更后清理对应客户端缓存和摘要缓存"""
        self._clients.pop(provider_id, None)
        # 清理与该提供商相关的摘要缓存
        keys_to_remove = [
            k for k in self._cache
            if k.endswith(f":{provider_id}")
        ]
        for k in keys_to_remove:
            del self._cache[k]
        if keys_to_remove:
            logger.info("已清理 %d 条摘要缓存 (provider=%s)", len(keys_to_remove), provider_id)

    # ── 缓存 ────────────────────────────────────────────

    @staticmethod
    def _cache_key(text: str, provider_id: str) -> str:
        """生成缓存键"""
        return hashlib.sha256(
            (text + ":" + provider_id).encode("utf-8")
        ).hexdigest()

    # ── 公共入口 ────────────────────────────────────────

    def summarize_text(
        self, text: str, provider_id: Optional[str] = None
    ) -> dict[str, Any]:
        """使用指定 AI 提供商生成文本总结（带缓存）"""
        # 解析提供商
        if provider_id is None:
            provider_id = self._config.get_active_provider_id()
        if provider_id is None:
            return {
                "summary": "未配置 AI 提供商。请在设置中添加至少一个 AI 配置。",
                "knowledge_points": "",
                "highlights": [],
                "pitfalls": [],
            }

        if not text or len(text.strip()) < 20:
            return {
                "summary": "文本内容过短，无法生成有效总结。请提供更详细的内容。",
                "knowledge_points": "",
                "highlights": [],
                "pitfalls": [],
            }

        # 检查缓存
        key = self._cache_key(text, provider_id)
        if key in self._cache:
            self._cache.move_to_end(key)
            logger.info("摘要缓存命中 (provider=%s)", provider_id)
            return self._cache[key]

        client, model = self._get_client(provider_id)

        if len(text) > 3000:
            result = self._summarize_long_text(text, 3000, client, model)
        else:
            result = self._summarize_chunk(text, client, model)

        # 写入缓存（FIFO 淘汰）
        while len(self._cache) >= MAX_CACHE_SIZE:
            self._cache.popitem(last=False)
        self._cache[key] = result

        return result

    def answer_question(
        self,
        question: str,
        context: str = "",
        provider_id: Optional[str] = None,
    ) -> str:
        """Answer a question using retrieved knowledge-base context when available."""
        if provider_id is None:
            provider_id = self._config.get_active_provider_id()
        if provider_id is None:
            raise ValueError("未配置 AI 提供商。请先在设置中添加并启用一个 AI 配置。")

        client, model = self._get_client(provider_id)
        system_prompt = (
            "你是 AI 学习助手。优先依据提供的知识库资料回答，并清楚区分资料中的事实与推断。"
            "如果资料不足，请明确说明，再给出通用解释；不要编造资料来源。回答使用简洁、易读的中文。"
        )
        material = context.strip() or "（未选择知识库或没有检索到相关资料，请基于通用知识回答。）"
        user_prompt = f"知识库资料：\n{material}\n\n用户问题：{question}"

        last_error = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    max_tokens=3000,
                    temperature=0.25,
                )
                return (response.choices[0].message.content or "").strip()
            except Exception as exc:
                last_error = exc
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAY * attempt)
        raise RuntimeError(f"AI 回答失败（已重试 {MAX_RETRIES} 次）：{last_error}")

    # ── 长文本分块 ──────────────────────────────────────

    @staticmethod
    def _split_into_chunks(text: str, max_chunk: int) -> list[str]:
        """按句子边界分块，避免在句子中间截断"""
        sentences = re.split(r"(?<=[。！？.!?\n])\s*", text)
        chunks: list[str] = []
        current = ""
        for sent in sentences:
            if not sent:
                continue
            if len(current) + len(sent) <= max_chunk:
                current += sent
            else:
                if current:
                    chunks.append(current)
                # 单个句子超过上限，强制按字符切分
                if len(sent) > max_chunk:
                    for i in range(0, len(sent), max_chunk):
                        chunks.append(sent[i:i + max_chunk])
                    current = ""
                else:
                    current = sent
        if current:
            chunks.append(current)
        return chunks

    def _summarize_long_text(
        self, text: str, max_chunk: int, client: OpenAI, model: str
    ) -> dict[str, Any]:
        chunks = self._split_into_chunks(text, max_chunk)
        logger.info(
            "长文本分块: 总长度=%d, 分块数=%d, 每块上限=%d",
            len(text), len(chunks), max_chunk
        )
        chunk_summaries = []
        for index, chunk in enumerate(chunks, start=1):
            chunk_summaries.append(
                self._summarize_chunk(chunk, client, model, chunk_id=index)
            )

        parts = []
        for index, cs in enumerate(chunk_summaries, start=1):
            parts.append(
                f"段落 {index} 总结：\n"
                f"summary:\n{cs['summary']}\n"
                f"knowledge_points:\n{cs.get('knowledge_points', cs.get('outline', ''))}\n"
                f"highlights:\n{json.dumps(cs['highlights'], ensure_ascii=False)}\n"
                f"pitfalls:\n{json.dumps(cs['pitfalls'], ensure_ascii=False)}"
            )

        combined = "\n\n".join(parts)
        return self._summarize_chunk(
            f"以下是多个文本块的总结结果，请按原文出现顺序综合成一个最终总结。"
            f"注意：summary 部分要高度概括全文，knowledge_points 部分要按知识点结构化整理，"
            f"highlights 和 pitfalls 保留要点，公式和代码片段请自然融入对应知识点中。\n\n{combined}",
            client,
            model,
            chunk_id="汇总",
        )

    # ── 单块 API 调用 ────────────────────────────────────

    def _summarize_chunk(
        self,
        text: str,
        client: OpenAI,
        model: str,
        chunk_id: Optional[Any] = None,
    ) -> dict[str, Any]:
        prefix = f"这是文档的第 {chunk_id} 部分。\n" if chunk_id is not None else ""

        system_prompt = (
            "你是一个专业的文档总结助手。请对用户提供的文本进行结构化总结，"
            "始终返回严格的 JSON 格式，不要添加任何额外说明或 markdown 代码块标记。"
        )

        user_prompt = f"""\
{prefix}
请对以下文本进行总结，要求：
1. summary 高度概括文档主要内容和核心要点，控制在 300 字以内。
2. knowledge_points 以"知识点提炼"方式给出文档核心知识点，按章节分组，逐条列出重点内容。
   每个知识点请尽量包含：定义/背景、核心要点、关键公式（若有）、示例/伪代码（若有）、
   以及常见陷阱或注意事项。公式与代码块请自然嵌入对应知识点内，不要作为独立章节输出。
3. highlights 列出 3-5 个关键要点（字符串数组）。
4. pitfalls 列出 2-3 个容易混淆的地方（字符串数组）。
5. 如果输入文本中存在 Markdown 公式或代码，请在输出中保持这些 Markdown 格式。

文本内容：
{text}

请仅返回纯 JSON，Keys: summary, knowledge_points, highlights, pitfalls"""

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    max_tokens=8000,
                    temperature=0.2,
                )
                content = response.choices[0].message.content
                parsed = self._parse_json_response(content)
                if not parsed.get("knowledge_points"):
                    parsed["knowledge_points"] = parsed.get("outline", "")
                return parsed
            except Exception as e:
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAY * attempt)
                    continue
                logger.error(
                    "AI 总结失败（已重试 %d 次, model=%s）: %s",
                    MAX_RETRIES, model, str(e)
                )
                return {
                    "summary": f"文本总结失败（已重试 {MAX_RETRIES} 次）: {str(e)}",
                    "knowledge_points": "",
                    "highlights": [],
                    "pitfalls": [],
                }

        logger.error("AI 总结失败：未知错误（不应到达此处）")
        return {
            "summary": "文本总结失败：未知错误",
            "knowledge_points": "",
            "highlights": [],
            "pitfalls": [],
        }

    # ── JSON 解析 ───────────────────────────────────────

    def _parse_json_response(self, content: str) -> dict[str, Any]:
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, re.S)
            if not match:
                return {
                    "summary": f"JSON 解析失败：未找到有效 JSON。原始: {content[:500]}...",
                    "knowledge_points": "",
                    "highlights": [],
                    "pitfalls": [],
                }
            try:
                data = json.loads(match.group(0))
            except json.JSONDecodeError as e:
                return {
                    "summary": f"JSON 解析失败: {e}。原始: {content[:500]}...",
                    "knowledge_points": "",
                    "highlights": [],
                    "pitfalls": [],
                }

        return {
            "summary": data.get("summary", ""),
            "knowledge_points": data.get("knowledge_points", data.get("outline", "")),
            "highlights": data.get("highlights", []),
            "pitfalls": data.get("pitfalls", []),
        }
