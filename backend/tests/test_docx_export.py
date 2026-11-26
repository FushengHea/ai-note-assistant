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
    paragraphs = Document(BytesIO(response.content)).paragraphs
    assert [paragraph.text for paragraph in paragraphs] == [
        "知识点", "订正公式 F = A + B·C [S2]", "", "来源", "[S2] 组合逻辑.pptx · 第 3 页",
    ]
    assert paragraphs[0].style.name == "Heading 2"
    assert paragraphs[1].style.name == "List Bullet"


def test_export_legacy_structured_summary(api):
    response = requests.post(
        f"{api}/generate-docx",
        json={"summary_data": {"summary": "原有笔记摘要"}},
        timeout=15,
    )

    assert response.status_code == 200
    paragraphs = Document(BytesIO(response.content)).paragraphs
    assert "原有笔记摘要" in [paragraph.text for paragraph in paragraphs]


def test_export_structured_summary_keeps_extraction_warnings(api):
    warning = "第 2 页未识别到文字"
    response = requests.post(
        f"{api}/generate-docx",
        json={"summary_data": {"summary": "课件摘要", "extraction_warnings": [warning]}},
        timeout=15,
    )

    assert response.status_code == 200
    paragraphs = Document(BytesIO(response.content)).paragraphs
    assert [paragraph.text for paragraph in paragraphs[-2:]] == ["资料提取提示", warning]
