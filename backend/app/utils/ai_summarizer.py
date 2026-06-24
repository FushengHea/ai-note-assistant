import os
import re
import json
from typing import Dict, Any
from dotenv import load_dotenv
import dashscope

load_dotenv()

class AISummarizer:
    def __init__(self):
        api_key = os.getenv("DASHSCOPE_API_KEY")
        if not api_key:
            raise ValueError(
                "DashScope API Key 未配置。请在 backend/.env 中设置 DASHSCOPE_API_KEY。"
            )
        dashscope.api_key = api_key

    def summarize_text(self, text: str) -> Dict[str, Any]:
        """使用通义千问生成文本总结"""
        if not text or len(text.strip()) < 20:
            return {
                "summary": "文本内容过短，无法生成有效总结。请提供更详细的内容。",
                "knowledge_points": "",
                "highlights": [],
                "pitfalls": []
            }

        max_chunk_length = 3000  # 字符
        if len(text) > max_chunk_length:
            chunks = [text[i:i+max_chunk_length] for i in range(0, len(text), max_chunk_length)]
            chunk_summaries = []
            for index, chunk in enumerate(chunks, start=1):
                chunk_summary = self._summarize_chunk(chunk, chunk_id=index)
                chunk_summaries.append(chunk_summary)

            combined_text = []
            for index, chunk_summary in enumerate(chunk_summaries, start=1):
                combined_text.append(
                    f"段落 {index} 总结：\nsummary:\n{chunk_summary['summary']}\nknowledge_points:\n{chunk_summary.get('knowledge_points', chunk_summary.get('outline', ''))}\nhighlights:\n{json.dumps(chunk_summary['highlights'], ensure_ascii=False)}\npitfalls:\n{json.dumps(chunk_summary['pitfalls'], ensure_ascii=False)}"
                )
            combined_text = "\n\n".join(combined_text)

            return self._summarize_chunk(
                f"以下是多个文本块的总结结果，请按原文出现顺序将这些内容综合成一个最终总结。注意：summary 部分要高度概括全文，knowledge_points 部分要按知识点结构化整理，highlights 和 pitfalls 保留要点，公式和代码片段请自然融入 knowledge_points、highlights 或 pitfalls 中，不要单独输出 code_blocks 或 formulas 字段。\n\n{combined_text}",
                chunk_id='汇总'
            )

        return self._summarize_chunk(text)

    def _summarize_chunk(self, text: str, chunk_id: Any = None) -> Dict[str, Any]:
        prefix = f"这是文档的第 {chunk_id} 部分。\n" if chunk_id is not None else ""
        prompt = f"""
{prefix}
请对以下文本进行总结，要求：
1. summary 高度概括文档主要内容和核心要点，控制在 300 字以内。
    2. knowledge_points 以“知识点提炼”方式给出文档核心知识点，按章节分组，逐条列出重点内容。每个知识点请尽量包含：定义/背景、核心要点、关键公式（若有）、示例/伪代码（若有）、以及常见陷阱或注意事项。公式与代码块请自然嵌入对应知识点内，不要作为独立章节输出。
3. highlights 列出3-5个关键要点。
4. pitfalls 列出2-3个容易混淆的地方。
    5. 如果输入文本中存在 Markdown 公式或代码，请在输出中保持这些 Markdown 格式，不要将它们转换为纯文本，但不要输出 code_blocks 或 formulas 两个独立字段。

文本内容：
{text}

请仅返回纯 JSON，不要添加额外说明。JSON keys: summary, outline, highlights, pitfalls, code_blocks, formulas
"""

        try:
            response = dashscope.Generation.call(
                model='qwen-turbo',
                prompt=prompt,
                max_tokens=8000,
                temperature=0.2
            )

            if response.status_code == 200:
                content = response.output.text
                parsed = self._parse_json_response(content)
                if not parsed.get("knowledge_points"):
                    parsed["knowledge_points"] = parsed.get("outline", "")
                return parsed
            else:
                raise Exception(f"API 调用失败: {response.message}")
        except Exception as e:
            # 如果失败，返回简单总结
            return {
                "summary": f"文本总结失败: {str(e)}",
                "knowledge_points": "",
                "highlights": [],
                "pitfalls": []
            }

    def _parse_json_response(self, content: str) -> Dict[str, Any]:
        try:
            match = re.search(r"\{.*\}", content, re.S)
            if not match:
                raise ValueError("未找到 JSON 内容")
            data = json.loads(match.group(0))
            return {
                "summary": data.get("summary", ""),
                "knowledge_points": data.get("knowledge_points", data.get("outline", "")),
                "highlights": data.get("highlights", []),
                "pitfalls": data.get("pitfalls", [])
            }
        except (json.JSONDecodeError, ValueError) as e:
            # 返回包含原始响应的错误信息，便于调试
            return {
                "summary": f"JSON 解析失败: {str(e)}。原始响应: {content[:500]}...",
                "knowledge_points": "",
                "highlights": [],
                "pitfalls": []
            }
        except Exception as e:
            return {
                "summary": f"JSON 解析失败: {str(e)}\n原始输出：{content}",
                "knowledge_points": "",
                "highlights": [],
                "pitfalls": []
            }