from docx import Document
from docx.shared import RGBColor, Pt
from typing import Any, Dict, Union
import io
import logging
import re

logger = logging.getLogger(__name__)

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except Exception:
    plt = None

class WordGenerator:
    @staticmethod
    def generate_note_docx(note_text: str, output_path: Union[str, io.BytesIO]):
        """按编辑器中的正文顺序导出笔记。"""
        doc = Document()
        lines = [""]
        # 按换行分段，但保留跨行的块公式，以便交给现有公式渲染器。
        for segment in re.split(r"(\$\$[\s\S]*?\$\$|\r\n|\n|\r)", note_text):
            if segment in ("\r\n", "\n", "\r"):
                lines.append("")
            else:
                lines[-1] += segment

        for line in lines:
            heading = re.match(r"^(#{1,6})[ \t]+", line)
            if heading:
                paragraph = doc.add_heading("", level=len(heading.group(1)))
                line = line[heading.end():]
            elif line.startswith("- "):
                paragraph = doc.add_paragraph(style="List Bullet")
                line = line[2:]
            else:
                paragraph = doc.add_paragraph()
            WordGenerator._append_text_with_formula_images(paragraph, line)

        doc.save(output_path)

    @staticmethod
    def generate_colored_docx(summary_data: Dict[str, Any], output_path: Union[str, io.BytesIO]):
        """生成带颜色的 Word 文档"""
        doc = Document()
        doc.add_heading('AI 笔记总结', 0)

        # 添加总结
        doc.add_heading('总结', level=1)
        WordGenerator._add_rich_text_paragraph(doc, summary_data.get('summary', ''), text_color=None)

        # 添加知识点提炼
        doc.add_heading('知识点提炼', level=1)
        knowledge_points = summary_data.get('knowledge_points', summary_data.get('outline', ''))
        WordGenerator._add_outline(doc, knowledge_points)

        # 添加重点（高亮）
        doc.add_heading('重点', level=1)
        highlights = summary_data.get('highlights', [])
        for highlight in highlights:
            WordGenerator._add_rich_text_paragraph(doc, highlight, text_color=WordGenerator._get_highlight_color(highlight))

        # 添加易错点
        doc.add_heading('易错点', level=1)
        pitfalls = summary_data.get('pitfalls', [])
        for pitfall in pitfalls:
            WordGenerator._add_rich_text_paragraph(doc, pitfall, text_color=RGBColor(255, 215, 0))

        warnings = summary_data.get("extraction_warnings")
        if isinstance(warnings, list) and warnings:
            doc.add_heading("资料提取提示", level=1)
            for warning in warnings:
                doc.add_paragraph(WordGenerator._sanitize_xml_text(warning), style="List Bullet")

        doc.save(output_path)

    @staticmethod
    def _is_formula(text: str) -> bool:
        if not isinstance(text, str):
            return False
        formula_patterns = [
            r"\\[A-Za-z]+",  # LaTeX commands like \int, \sum, \prod, \lim, etc.
            r"\b(arg|max|min|lim|prod|sum|log|ln|exp|sin|cos|tan|Pr|P)\b",  # common math operators and functions
            r"[=<>±×÷√^∫∏∑ΠΣ∮∂∇∞≠≤≥≈≡∝∠⊥∥∩∪∈∉⊂⊃⊆⊇∪∩∅]",  # mathematical operators and symbols
            r"\|",  # conditional probability and set notation
            r"\d+\s*[=<>±×÷√^∫∏∑ΠΣ∮∂∇∞≠≤≥≈≡∝∠⊥∥∩∪∈∉⊂⊃⊆⊇∪∩∅]",
            r"[=<>±×÷√^∫∏∑ΠΣ∮∂∇∞≠≤≥≈≡∝∠⊥∥∩∪∈∉⊂⊃⊆⊇∪∩∅]\s*\d+",
            r"\$.*?\$",  # inline LaTeX
            r"\\frac\{.*?\}\{.*?\}",  # fractions
            r"\\sqrt\{.*?\}",  # square roots
            r"\\int",  # integrals
            r"\\sum",  # sums
            r"\\prod",  # products
            r"\\lim",  # limits
            r"\\log|\\ln",  # logarithms
            r"\\sin|\\cos|\\tan",  # trigonometric functions
            r"\\pi|\\alpha|\\beta|\\gamma|\\delta|\\epsilon|\\theta|\\lambda|\\mu|\\nu|\\xi|\\rho|\\sigma|\\tau|\\phi|\\chi|\\psi|\\omega",  # constants and Greek letters
            r"\barg\s*max\b",  # arg max
            r"\bP\([^\)]*\|[^\)]*\)",  # conditional probability P(X|Y)
            r"\bcount\([^\)]*\)",  # count function in formulas
            r"\balpha\b|\bbeta\b|\bgamma\b|\blambda\b|\btheta\b"  # greek names in plain text
        ]
        for pattern in formula_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    @staticmethod
    def _get_highlight_color(text: str) -> RGBColor:
        if WordGenerator._is_formula(text):
            return RGBColor(0, 112, 192)  # 蓝色
        if len(text.strip()) <= 8 or ' ' not in text.strip():
            return RGBColor(255, 0, 0)  # 红色，重点词
        return RGBColor(255, 165, 0)  # 橙色，重点语句

    @staticmethod
    def _add_rich_text_paragraph(doc: Document, text: str, text_color: RGBColor = None):
        if not text:
            return
        paragraph = doc.add_paragraph()
        WordGenerator._append_text_with_formula_images(paragraph, text, text_color=text_color)

    @staticmethod
    def _append_text_with_formula_images(paragraph, text: str, text_color: RGBColor = None):
        segments = re.split(r"(\$\$[\s\S]*?\$\$|\$[^\$\n]+\$)", text)
        for segment in segments:
            if not segment:
                continue
            if WordGenerator._looks_like_formula(segment):
                WordGenerator._append_formula_run(paragraph, segment)
            else:
                run = paragraph.add_run(WordGenerator._sanitize_xml_text(segment))
                if text_color is not None:
                    run.font.color.rgb = text_color

    @staticmethod
    def _looks_like_formula(text: str) -> bool:
        if not isinstance(text, str):
            return False
        stripped = text.strip()
        return (stripped.startswith("$$") and stripped.endswith("$$")) or (stripped.startswith("$") and stripped.endswith("$"))

    @staticmethod
    def _append_formula_run(paragraph, formula_text: str):
        image_stream = WordGenerator._render_formula_image(formula_text)
        if image_stream is not None:
            run = paragraph.add_run()
            run.add_picture(image_stream, height=Pt(16))
            return
        fallback = paragraph.add_run(WordGenerator._sanitize_xml_text(WordGenerator._strip_formula_delimiters(formula_text)))
        fallback.font.color.rgb = RGBColor(0, 112, 192)

    @staticmethod
    def _extract_markdown_formulas(text: str) -> list:
        if not isinstance(text, str):
            return []
        formulas = []
        formulas += re.findall(r"\$\$[\s\S]*?\$\$", text)
        formulas += re.findall(r"\$[^\$]+\$", text)
        return [f.strip() for f in formulas if f.strip()]

    @staticmethod
    def _render_formula_image(formula_text: str):
        if plt is None or not isinstance(formula_text, str):
            return None

        formula = WordGenerator._strip_formula_delimiters(formula_text)
        if not formula:
            return None

        try:
            fig = plt.figure(figsize=(0.01, 0.01))
            fig.patch.set_alpha(0)
            fig.text(0, 0, f"${formula}$", fontsize=18)
            buffer = io.BytesIO()
            fig.savefig(buffer, format='png', dpi=300, transparent=True, bbox_inches='tight', pad_inches=0.02)
            plt.close(fig)
            buffer.seek(0)
            return buffer
        except Exception:
            try:
                plt.close('all')
            except Exception:
                pass
            return None

    @staticmethod
    def _strip_formula_delimiters(text: str) -> str:
        if not isinstance(text, str):
            return ""
        stripped = text.strip()
        if stripped.startswith("$$") and stripped.endswith("$$"):
            return stripped[2:-2].strip()
        if stripped.startswith("$") and stripped.endswith("$"):
            return stripped[1:-1].strip()
        if stripped.startswith("\\[") and stripped.endswith("\\]"):
            return stripped[2:-2].strip()
        return stripped

    @staticmethod
    def _sanitize_xml_text(text: str) -> str:
        if not isinstance(text, str):
            return ""
        return re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]", " ", text)

    @staticmethod
    def _add_outline(doc: Document, outline: Any, prefix: list = None):
        if prefix is None:
            prefix = []

        if isinstance(outline, str):
            if outline.strip():
                indent = '    ' * len(prefix)
                paragraph = doc.add_paragraph()
                if indent:
                    paragraph.add_run(indent)
                WordGenerator._append_text_with_formula_images(paragraph, outline.strip())
        elif isinstance(outline, dict):
            for index, (key, value) in enumerate(outline.items(), start=1):
                current_prefix = prefix + [str(index)]
                indent = '    ' * len(prefix)
                paragraph = doc.add_paragraph()
                if indent:
                    paragraph.add_run(indent)
                paragraph.add_run(f"{'.'.join(current_prefix)} {key}")
                WordGenerator._add_outline(doc, value, current_prefix)
        elif isinstance(outline, list):
            for index, item in enumerate(outline, start=1):
                current_prefix = prefix + [str(index)]
                if isinstance(item, (dict, list)):
                    WordGenerator._add_outline(doc, item, current_prefix)
                else:
                    indent = '    ' * len(prefix)
                    paragraph = doc.add_paragraph()
                    if indent:
                        paragraph.add_run(indent)
                    paragraph.add_run(f"{'.'.join(current_prefix)} ")
                    WordGenerator._append_text_with_formula_images(paragraph, str(item))
        else:
            paragraph = doc.add_paragraph()
            WordGenerator._append_text_with_formula_images(paragraph, str(outline))
