from io import BytesIO
from types import SimpleNamespace

import fitz
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from app.utils import file_extractor
from app.utils.file_extractor import FileExtractor


def make_image():
    image = BytesIO()
    Image.new("RGB", (400, 200), "white").save(image, "PNG")
    return image.getvalue()


def make_mixed_pdf(path):
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), "Text on page one")
        doc.new_page().insert_image(fitz.Rect(30, 30, 510, 710), stream=make_image())
        doc.new_page()  # An intentionally empty page must not renumber the next page.
        doc.new_page().insert_text((72, 72), "Text on page four")
        doc.save(path)


def mock_ocr(monkeypatch, recognize):
    monkeypatch.setattr(file_extractor, "pytesseract", SimpleNamespace(
        get_languages=lambda: ["eng", "chi_sim"],
        image_to_string=recognize,
    ))


def test_pptx_extracts_grouped_table_and_visible_picture(tmp_path, monkeypatch):
    path = tmp_path / "课件.pptx"
    presentation = Presentation()
    presentation.slides.add_slide(presentation.slide_layouts[6])
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    group = slide.shapes.add_group_shape()
    group.shapes.add_textbox(0, 0, Inches(3), Inches(1)).text = "编码器真值表"
    table = slide.shapes.add_table(2, 3, 0, Inches(1), Inches(4), Inches(2)).table
    for col, value in enumerate(("输入 A", "输入 B", "输出 Y")):
        table.cell(0, col).text = value
    table.cell(1, 0).text = "0"
    table.cell(1, 2).text = "1"
    picture = slide.shapes.add_picture(BytesIO(make_image()), 0, Inches(3))
    picture.crop_right = 0.5
    presentation.save(path)

    def recognize(image, *, lang, timeout):
        assert image.size == (200, 200)
        assert lang == "chi_sim+eng"
        return "课件截图里的补充说明"

    mock_ocr(monkeypatch, recognize)
    warnings = []
    expected = (
        "编码器真值表\n输入 A\t输入 B\t输出 Y\n0\t\t1\n课件截图里的补充说明"
    )
    assert FileExtractor.extract_sections(path, warnings=warnings) == [(2, expected)]
    assert FileExtractor.extract_text(path) == expected
    assert warnings == []


def test_mixed_pdf_retains_scan_page_and_original_numbers(tmp_path, monkeypatch):
    path = tmp_path / "讲义.pdf"
    make_mixed_pdf(path)
    mock_ocr(monkeypatch, lambda image, **kwargs: "第二页的扫描文字")
    warnings = []

    assert FileExtractor.extract_sections(path, warnings=warnings) == [
        (1, "Text on page one"),
        (2, "第二页的扫描文字"),
        (4, "Text on page four"),
    ]
    assert "第二页的扫描文字" in FileExtractor.extract_text(path)
    assert warnings == []


def test_mixed_pdf_warns_about_lost_scan_and_preserves_native_text(tmp_path, monkeypatch):
    path = tmp_path / "讲义.pdf"
    make_mixed_pdf(path)

    def missing_engine():
        raise FileNotFoundError

    monkeypatch.setattr(file_extractor, "pytesseract", SimpleNamespace(get_languages=missing_engine))
    monkeypatch.setattr(file_extractor._LocalOCR, "_run_windows_ocr", staticmethod(lambda *_: ""))
    warnings = []
    assert FileExtractor.extract_sections(path, warnings=warnings) == [
        (1, "Text on page one"), (4, "Text on page four"),
    ]
    assert len(warnings) == 1
    assert "第 2 页" in warnings[0]
    assert "Tesseract" in warnings[0]


def test_pdf_text_page_keeps_embedded_screenshot_text(tmp_path, monkeypatch):
    path = tmp_path / "图文混排.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "Native text")
        page.insert_image(fitz.Rect(72, 96, 216, 168), stream=make_image())
        doc.save(path)

    def recognize(image, **kwargs):
        assert 399 <= image.width <= 401
        assert 199 <= image.height <= 201
        return "Native text\n截图内容"

    mock_ocr(monkeypatch, recognize)
    assert FileExtractor.extract_sections(path) == [(1, "Native text\n截图内容")]
