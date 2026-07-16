import os
import re
import json
import time
from typing import Dict, Any, Optional
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

# 从 backend/.env 加载配置（显式指定路径，避免工作目录问题）
_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(_ENV_PATH)

# 最大重试次数
MAX_RETRIES = 3
# 重试间隔（秒）
RETRY_DELAY = 2


class AISummarizer:
    """AI 摘要生成器 —— 对接 DeepSeek API"""

    def __init__(self):
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError(
                "DeepSeek API Key 未配置。请在 backend/.env 中设置 DEEPSEEK_API_KEY。"
            )

        self.base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        self.model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

        self.client = OpenAI(
            api_key=api_key,
            base_url=self.base_url,
        )

    def summarize_text(self, text: str) -> Dict[str, Any]:
        """使用 DeepSeek 生成文本总结"""
        if not text or len(text.strip()) < 20:
            return {
                "summary": "文本内容过短，无法生成有效总结。请提供更详细的内容。",
                "knowledge_points": "",
                "highlights": [],
                "pitfalls": [],
            }

        max_chunk_length = 3000  # 字符
        if len(text) > max_chunk_length:
            return self._summarize_long_text(text, max_chunk_length)

        return self._summarize_chunk(text)

    def _summarize_long_text(self, text: str, max_chunk_length: int) -> Dict[str, Any]:
        """对长文本分块总结后合并"""
        chunks = [
            text[i : i + max_chunk_length]
            for i in range(0, len(text), max_chunk_length)
        ]

        chunk_summaries = []
        for index, chunk in enumerate(chunks, start=1):
            chunk_summary = self._summarize_chunk(chunk, chunk_id=index)
            chunk_summaries.append(chunk_summary)

        # 拼接各段摘要
        parts = []
        for index, cs in enumerate(chunk_summaries, start=1):
            parts.append(
                f"段落 {index} 总结：\n"
                f"summary:\n{cs['summary']}\n"
                f"knowledge_points:\n{cs.get('knowledge_points', cs.get('outline', ''))}\n"
                f"highlights:\n{json.dumps(cs['highlights'], ensure_ascii=False)}\n"
                f"pitfalls:\n{json.dumps(cs['pitfalls'], ensure_ascii=False)}"
            )

        combined_text = "\n\n".join(parts)
        return self._summarize_chunk(
            f"以下是多个文本块的总结结果，请按原文出现顺序将这些内容综合成一个最终总结。"
            f"注意：summary 部分要高度概括全文，knowledge_points 部分要按知识点结构化整理，"
            f"highlights 和 pitfalls 保留要点，公式和代码片段请自然融入 knowledge_points、"
            f"highlights 或 pitfalls 中，不要单独输出 code_blocks 或 formulas 字段。\n\n{combined_text}",
            chunk_id="汇总",
        )

    def _summarize_chunk(
        self, text: str, chunk_id: Optional[Any] = None
    ) -> Dict[str, Any]:
        """对单个文本块调用 DeepSeek API 生成总结"""
        prefix = (
            f"这是文档的第 {chunk_id} 部分。\n" if chunk_id is not None else ""
        )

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
5. 如果输入文本中存在 Markdown 公式或代码，请在输出中保持这些 Markdown 格式，
   不要将它们转换为纯文本。

文本内容：
{text}

请仅返回纯 JSON，Keys: summary, knowledge_points, highlights, pitfalls"""

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    max_tokens=8000,
                    temperature=0.2,
                )

                content = response.choices[0].message.content
                parsed = self._parse_json_response(content)
                # 兼容旧字段名 outline → knowledge_points
                if not parsed.get("knowledge_points"):
                    parsed["knowledge_points"] = parsed.get("outline", "")
                return parsed

            except Exception as e:
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAY * attempt)
                    continue
                # 重试耗尽，返回错误信息
                return {
                    "summary": f"文本总结失败（已重试 {MAX_RETRIES} 次）: {str(e)}",
                    "knowledge_points": "",
                    "highlights": [],
                    "pitfalls": [],
                }

        # 不应到达这里
        return {
            "summary": "文本总结失败：未知错误",
            "knowledge_points": "",
            "highlights": [],
            "pitfalls": [],
        }

    def _parse_json_response(self, content: str) -> Dict[str, Any]:
        """解析 API 返回的 JSON 内容"""
        try:
            # 尝试直接解析
            data = json.loads(content)
        except json.JSONDecodeError:
            # 尝试用正则提取 JSON 块
            match = re.search(r"\{.*\}", content, re.S)
            if not match:
                return {
                    "summary": f"JSON 解析失败：未找到有效 JSON。原始响应: {content[:500]}...",
                    "knowledge_points": "",
                    "highlights": [],
                    "pitfalls": [],
                }
            try:
                data = json.loads(match.group(0))
            except json.JSONDecodeError as e:
                return {
                    "summary": f"JSON 解析失败: {str(e)}。原始响应: {content[:500]}...",
                    "knowledge_points": "",
                    "highlights": [],
                    "pitfalls": [],
                }

        return {
            "summary": data.get("summary", ""),
            "knowledge_points": data.get(
                "knowledge_points", data.get("outline", "")
            ),
            "highlights": data.get("highlights", []),
            "pitfalls": data.get("pitfalls", []),
        }
