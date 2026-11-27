"""可保存、可编辑的笔记正文及其资料出处。"""

from pathlib import Path


def split_sections(sections):
    """把每一页独立分段，保留少量重叠以维持上下文。"""
    result = []
    for page_number, text in sections:
        clean = text.strip()
        for start in range(0, len(clean), 1200):
            if chunk := clean[start:start + 1400].strip():
                result.append({"chunk_index": len(result), "page_number": page_number, "content": chunk})
    return result


def source_label(source):
    page = source.get("page_number")
    if page:
        unit = "张幻灯片" if source["filename"].lower().endswith(".pptx") else "页"
        location = f"第 {page} {unit}"
    else:
        location = f"片段 {source['chunk_index'] + 1}"
    return f"[{source['id']}] {source['filename']} · {location}"


def _note_lines(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, str) and item.strip():
                text = item.strip()
                lines.append(text if text.startswith("$$") else f"- {text}")
            elif item:
                lines.append(_note_lines(item))
        return "\n".join(lines)
    if isinstance(value, dict):
        title = value.get("section") or value.get("title") or value.get("章节")
        if title and "points" in value:
            return f"### {title}\n{_note_lines(value['points'])}"
        return "\n".join(f"### {key}\n{_note_lines(item)}" for key, item in value.items() if item)
    return str(value) if value is not None else ""


def _markdown_table(rows):
    def row(values):
        cells = [" ".join(str(value).split()).replace("\\", "\\\\").replace("|", "\\|") for value in values]
        return "| " + " | ".join(cells) + " |"

    return "\n".join([row(rows[0]), row(["---"] * len(rows[0])), *(row(values) for values in rows[1:])])


def format_note(summary, title="学习笔记"):
    """生成编辑器、笔记存储和 Word 共用的正文。"""
    heading = " ".join(str(summary.get("title") or title).split())
    blocks = [f"# {heading or '学习笔记'}"]
    sections = (
        ("资料提取提醒", summary.get("extraction_warnings")),
        ("概览", summary.get("summary")),
        ("知识点", summary.get("knowledge_points") or summary.get("outline")),
        ("重点", summary.get("highlights")),
        ("易错点", summary.get("pitfalls")),
        ("AI 补充建议", summary.get("model_supplements")),
    )
    for label, value in sections:
        if body := _note_lines(value):
            blocks.append(f"## {label}\n{body}")
    tables = summary.get("tables", [])
    if tables:
        blocks.append("## 原文表格\n" + "\n\n".join(
            f"### 表 {index} [{table['source_id']}]\n{_markdown_table(table['rows'])}"
            for index, table in enumerate(tables, 1)
        ))
    if citations := summary.get("citations"):
        blocks.append("## 引用来源\n" + "\n".join(source_label(item) for item in citations))
    return "\n\n".join(blocks)


class NoteSources:
    def __init__(self):
        self.material = []
        self.citations = []
        self.tables = []

    def _add_source(self, filename, document_id, index, page, text):
        source_id = f"S{len(self.citations) + 1}"
        source = {
            "id": source_id, "document_id": document_id, "filename": filename,
            "page_number": page, "chunk_index": index, "excerpt": text[:1400],
        }
        self.citations.append(source)
        return source

    def add_document(self, filename, chunks, tables, document_id=None):
        for chunk in chunks:
            index, page, text = chunk["chunk_index"], chunk["page_number"], chunk["content"]
            if text.strip():
                source = self._add_source(filename, document_id, index, page, text)
                self.material.append((source["id"], f"{source_label(source)}\n{text}"))
        for index, (page, rows) in enumerate(tables):
            if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
                continue
            source = self._add_source(filename, document_id, index, page, _markdown_table(rows))
            self.tables.append({"source_id": source["id"], "rows": rows})

    def summarize(self, summarizer, provider_id, warnings, title):
        result = summarizer.summarize_course(self.material, provider_id)
        table_ids = {table["source_id"] for table in self.tables}
        cited_ids = result.pop("citation_ids") | table_ids
        result.update({
            "tables": self.tables,
            "citations": [source for source in self.citations if source["id"] in cited_ids],
            "extraction_warnings": warnings,
        })
        result["title"] = result.get("title") or (Path(title).stem if title.lower().endswith((".pdf", ".pptx", ".docx", ".doc", ".txt")) else title)
        result["note_text"] = format_note(result, result["title"])
        return result
