"""从当前笔记正文生成排版一致的 Word 文档。"""

import re
from io import BytesIO

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from app.utils.note_markup import format_note
from app.utils.word_math import editable_math

try:
    from matplotlib.mathtext import math_to_image
except ImportError:
    math_to_image = None


FONT = "Microsoft YaHei"
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+)$")
LIST_ITEM = re.compile(r"^([ \t]*)([-+*]|\d+[.)])[ \t]+(.+)$")
SOURCE_REFERENCE = re.compile(r"\[(S\d+)\]")
SOURCE_LIST_HEADINGS = {"来源", "引用来源", "资料来源", "参考资料"}
INLINE_TEXT = re.compile(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+\$|\[S\d+\]|\x60[^\x60\n]+\x60|\*\*[^*\n]+\*\*)")


def _element(name, **attributes):
    element = OxmlElement(name)
    for key, value in attributes.items():
        element.set(qn(key.replace("_", ":")), value)
    return element


def _set_style_font(style, size):
    style.font.name = FONT
    style.font.size = Pt(size)
    style.font.color.rgb = RGBColor.from_string("000000")
    properties = style.element.get_or_add_rPr()
    fonts = properties.rFonts
    for key in list(fonts.attrib):
        del fonts.attrib[key]
    for name in ("ascii", "hAnsi", "eastAsia", "cs"):
        fonts.set(qn(f"w:{name}"), FONT)
    properties.append(_element("w:lang", w_val="zh-CN", w_eastAsia="zh-CN"))
    color = properties.find(qn("w:color"))
    for key in ("themeColor", "themeShade", "themeTint"):
        color.attrib.pop(qn(f"w:{key}"), None)


def _new_document():
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(2.1)
    section.left_margin = section.right_margin = Cm(2.25)

    normal = doc.styles["Normal"]
    _set_style_font(normal, 10.5)
    normal.paragraph_format.line_spacing = 1.27
    normal.paragraph_format.space_after = Pt(5)
    title = doc.styles["Title"]
    _set_style_font(title, 23)
    title.font.bold = True
    title.paragraph_format.space_after = Pt(13)
    title.paragraph_format.keep_with_next = True
    border = title.element.get_or_add_pPr().find(qn("w:pBdr"))
    if border is not None:
        border.getparent().remove(border)
    for level in range(1, 7):
        heading = doc.styles[f"Heading {level}"]
        _set_style_font(heading, 14 if level == 1 else 12)
        heading.font.bold = True
        heading.paragraph_format.space_before = Pt(10 if level == 1 else 7)
        heading.paragraph_format.space_after = Pt(4)
        heading.paragraph_format.keep_with_next = True
        heading.paragraph_format.keep_together = True
    for name in ("List Bullet", "List Number"):
        for suffix in ("", " 2", " 3"):
            style = doc.styles[name + suffix]
            _set_style_font(style, 10.5)
            style.paragraph_format.space_after = Pt(4)
    formula = doc.styles.add_style("Note Formula", WD_STYLE_TYPE.PARAGRAPH)
    formula.base_style = normal
    formula.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    formula.paragraph_format.keep_together = True
    sources = doc.styles.add_style("Note Source", WD_STYLE_TYPE.PARAGRAPH)
    sources.base_style = normal
    _set_style_font(sources, 9.5)
    sources.paragraph_format.space_after = Pt(2)
    sources.paragraph_format.line_spacing = 1.12
    sources.paragraph_format.keep_together = True
    return doc


def _clean_text(text):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)


def _append_formula(paragraph, token):
    delimiter = 2 if token.startswith("$$") else 1
    formula = _clean_text(token[delimiter:-delimiter].strip())
    equation = editable_math(formula)
    if equation is not None:
        paragraph._p.append(equation)
        return
    if math_to_image is not None:
        try:
            image = BytesIO()
            math_to_image("$" + formula + "$", image, dpi=220, format="png")
            image.seek(0)
            drawing = paragraph.add_run().add_picture(image, height=Pt(16))
            drawing._inline.docPr.set("descr", formula)
            return
        except (ValueError, RuntimeError):
            pass
    paragraph.add_run(token)


def _append_inline(paragraph, text, targets, *, link_references=True, bold=False):
    for token in INLINE_TEXT.split(_clean_text(text)):
        if not token:
            continue
        reference = SOURCE_REFERENCE.fullmatch(token)
        if token.startswith("$") and token.endswith("$") and len(token) > 2:
            _append_formula(paragraph, token)
        elif link_references and reference and reference[1] in targets:
            link = _element("w:hyperlink", w_anchor=f"NoteSource_{reference[1]}")
            run = _element("w:r")
            props = _element("w:rPr")
            props.append(_element("w:color", w_val="245A86"))
            props.append(_element("w:u", w_val="single"))
            run.append(props)
            label = _element("w:t")
            label.text = token
            run.append(label)
            link.append(run)
            paragraph._p.append(link)
        else:
            strong = token.startswith("**") and token.endswith("**") and len(token) > 4
            code = token.startswith("\x60") and token.endswith("\x60") and len(token) > 2
            content = token[2:-2] if strong else token[1:-1] if code else token
            run = paragraph.add_run(content)
            if strong or bold:
                run.bold = True


def _note_lines(note_text):
    # Newlines within display math belong to the same block.
    tokens = re.split(r"(\$\$[\s\S]*?\$\$|\r\n|\n|\r)", note_text)
    lines = [""]
    for token in tokens:
        if token in ("\r\n", "\n", "\r"):
            lines.append("")
        else:
            lines[-1] += token
    return lines


def _table_row(line):
    line = line.strip()
    if not line.startswith("|") or not line.endswith("|"):
        return []
    parts = re.findall(r"(?:\\.|[^|\\])*\|", line[1:])
    if "".join(parts) != line[1:]:
        return []
    return [re.sub(r"\\([\\|])", r"\1", part[:-1]).strip() for part in parts]


def _read_table(lines, start):
    first = _table_row(lines[start])
    divider = _table_row(lines[start + 1]) if first and start + 1 < len(lines) else []
    if not first or len(first) != len(divider) or not all(re.fullmatch(r":?-{3,}:?", cell) for cell in divider):
        return [], start + 1
    rows = [first]
    end = start + 2
    while end < len(lines):
        row = _table_row(lines[end])
        if len(row) != len(first):
            break
        rows.append(row)
        end += 1
    return rows, end


def _add_table(doc, rows, targets):
    table = doc.add_table(rows=0, cols=len(rows[0]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    borders = _element("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(_element(f"w:{edge}", w_val="single", w_sz="4", w_color="D9D9D9"))
    table._tbl.tblPr.append(borders)
    for index, values in enumerate(rows):
        row = table.add_row()
        properties = row._tr.get_or_add_trPr()
        properties.append(_element("w:cantSplit"))
        if index == 0:
            properties.append(_element("w:tblHeader"))
        for cell, value in zip(row.cells, values):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(2)
            paragraph.paragraph_format.space_before = Pt(2)
            if len(value) < 13:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if index == 0:
                cell._tc.get_or_add_tcPr().append(_element("w:shd", w_fill="EAF0F5"))
            _append_inline(paragraph, value, targets, bold=index == 0)


def _source_entries(lines):
    entries = {}
    in_sources = False
    for index, line in enumerate(lines):
        heading = HEADING.fullmatch(line)
        if heading:
            in_sources = heading[2].strip() in SOURCE_LIST_HEADINGS
        if in_sources:
            marker = SOURCE_REFERENCE.match(line.strip().removeprefix("- ").lstrip())
            if marker and marker[1] not in entries.values():
                entries[index] = marker[1]
    return entries


class WordGenerator:
    @staticmethod
    def generate_note_docx(note_text, output_path):
        doc = _new_document()
        lines = _note_lines(note_text.strip())
        first = HEADING.fullmatch(lines[0])
        if first and first[1] == "#":
            title = first[2]
            lines = lines[1:]
        else:
            title = "学习笔记"
        doc.core_properties.title = _clean_text(title)
        doc.add_paragraph(_clean_text(title), "Title")
        entries = _source_entries(lines)
        targets = set(entries.values())
        index = 0
        in_code = False
        while index < len(lines):
            line = lines[index]
            if line.lstrip().startswith("\x60\x60\x60"):
                in_code = not in_code
            elif in_code:
                doc.add_paragraph(_clean_text(line))
            elif line.strip():
                rows, after = _read_table(lines, index)
                if rows:
                    _add_table(doc, rows, targets)
                    index = after
                    continue
                heading = HEADING.fullmatch(line)
                item = LIST_ITEM.fullmatch(line)
                if heading:
                    paragraph = doc.add_heading("", level=max(1, len(heading[1]) - 1))
                    body = heading[2]
                elif item:
                    level = min(3, 1 + len(item[1].expandtabs(2)) // 2)
                    style = "List Number" if item[2][0].isdigit() else "List Bullet"
                    paragraph = doc.add_paragraph(style=f"{style} {level}" if level > 1 else style)
                    body = item[3]
                else:
                    style = "Note Formula" if line.lstrip().startswith("$$") else None
                    paragraph = doc.add_paragraph(style=style)
                    body = line
                anchor = entries.get(index)
                if anchor:
                    paragraph.style = doc.styles["Note Source"]
                    next_is_source = index + 1 in entries
                    paragraph.paragraph_format.keep_with_next = next_is_source and (
                        len(entries) <= 4 or index + 2 not in entries
                    )
                    paragraph._p.append(_element("w:bookmarkStart", w_id=str(index + 1), w_name=f"NoteSource_{anchor}"))
                _append_inline(paragraph, body, targets, link_references=not anchor)
                if anchor:
                    paragraph._p.append(_element("w:bookmarkEnd", w_id=str(index + 1)))
            index += 1
        doc.save(output_path)

    @staticmethod
    def generate_colored_docx(summary_data, output_path):
        WordGenerator.generate_note_docx(format_note(summary_data), output_path)
