from io import BytesIO

from docx import Document
import requests


def test_export_edited_note_keeps_formula_and_sources(api):
    note_text = (
        "## 知识点\n"
        "- 订正公式 F = A + B·C [S2]\n\n"
        "## 来源\n"
        "[S2] 组合逻辑.pptx · 第 3 页"
    )
    response = requests.post(
        f"{api}/generate-docx",
        json={"note_text": note_text, "filename": "课程笔记.docx"},
        timeout=15,
    )

    assert response.status_code == 200
    doc = Document(BytesIO(response.content))
    paragraphs = doc.paragraphs
    assert [paragraph.text for paragraph in paragraphs] == [
        "学习笔记", "知识点", "订正公式 F = A + B·C [S2]", "来源", "[S2] 组合逻辑.pptx · 第 3 页",
    ]
    assert paragraphs[0].style.name == "Title"
    assert paragraphs[1].style.name == "Heading 1"
    assert paragraphs[2].style.name == "List Bullet"
    assert doc.element.xpath(".//w:hyperlink/@w:anchor") == ["NoteSource_S2"]
    assert doc.element.xpath(".//w:bookmarkStart/@w:name") == ["NoteSource_S2"]


def test_export_legacy_structured_summary(api):
    response = requests.post(
        f"{api}/generate-docx",
        json={"summary_data": {
            "summary": "原有笔记摘要",
            "knowledge_points": [{"section": "公式", "points": ["第一条"]}],
        }},
        timeout=15,
    )

    assert response.status_code == 200
    paragraphs = Document(BytesIO(response.content)).paragraphs
    assert "原有笔记摘要" in [paragraph.text for paragraph in paragraphs]
    assert [(p.text, p.style.name) for p in paragraphs if p.style.name == "Heading 2"] == [("公式", "Heading 2")]
    assert not {"section", "points"} & {p.text for p in paragraphs}


def test_export_structured_summary_keeps_extraction_warnings(api):
    warning = "第 2 页未识别到文字"
    response = requests.post(
        f"{api}/generate-docx",
        json={"summary_data": {"summary": "课件摘要", "extraction_warnings": [warning]}},
        timeout=15,
    )

    assert response.status_code == 200
    paragraphs = Document(BytesIO(response.content)).paragraphs
    assert [paragraph.text for paragraph in paragraphs[1:3]] == ["资料提取提醒", warning]


def test_export_note_with_native_table_and_editable_formula(api):
    note_text = (
        "# 编码器\n"
        "## 公式\n"
        r"$$Y_1 = D_2 \lor D_3$$" + "\n"
        "## 真值表\n"
        "| D | Y |\n| --- | --- |\n| 0 | 0 |\n| 1 | 1 |"
    )
    response = requests.post(f"{api}/generate-docx", json={"note_text": note_text}, timeout=15)
    assert response.status_code == 200, response.text
    doc = Document(BytesIO(response.content))
    assert [[cell.text for cell in row.cells] for row in doc.tables[0].rows] == [
        ["D", "Y"], ["0", "0"], ["1", "1"],
    ]
    assert doc.element.xpath("count(.//m:oMath)") == 1
    assert doc.element.xpath("count(.//m:sSub)") == 3
    assert not doc.inline_shapes
    assert round(doc.sections[0].page_width.cm, 1) == 21.0
