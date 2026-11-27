import base64
import logging
import os
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.shapes.picture import Picture
from PyPDF2 import PdfReader
from docx import Document
import chardet

logger = logging.getLogger(__name__)

try:
    import fitz
except ImportError:
    fitz = None

try:
    import pytesseract
except ImportError:
    pytesseract = None

try:
    from PIL import Image
except ImportError:
    Image = None

try:
    import win32com.client as win32
except ImportError:
    win32 = None


class _LocalOCR:
    """Reuse the installed OCR languages and report failures per document."""

    def __init__(self, warnings: list[str]):
        self.warnings = warnings
        self._checked = False
        self._language = None
        self._windows_language = None
        self._unavailable = None

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def ready(self, location: str) -> bool:
        if not self._checked:
            self._checked = True
            installed = []
            if not Image:
                self._unavailable = "缺少 Pillow"
            elif not pytesseract:
                self._unavailable = "缺少 pytesseract"
            else:
                try:
                    installed = pytesseract.get_languages()
                except (OSError, RuntimeError):
                    self._unavailable = "未找到可用的 Tesseract OCR"
                else:
                    languages = [lang for lang in ("chi_sim", "chi_tra", "eng") if lang in installed]
                    if languages:
                        self._language = "+".join(languages)
                    else:
                        self._unavailable = "Tesseract 缺少中文或英文语言包"
            if "chi_sim" not in installed and Image and sys.platform == "win32":
                try:
                    windows_language = self._run_windows_ocr("")
                except (OSError, subprocess.SubprocessError):
                    windows_language = ""
                if windows_language and (windows_language.startswith("zh") or self._unavailable):
                    self._windows_language = windows_language
                    self._unavailable = None
                elif self._unavailable:
                    self._unavailable += "，Windows OCR 也没有可用语言"
            if not self._unavailable and "chi_sim" not in installed:
                if not self._windows_language or not self._windows_language.startswith("zh-Hans"):
                    self.warn("OCR 缺少简体中文语言包，中文识别可能不完整")
        if self._unavailable:
            self.warn(f"{location}的图像未识别：{self._unavailable}")
            return False
        return True

    def read(self, image_source, location: str, crop=None) -> str:
        if not self.ready(location):
            return ""
        try:
            with Image.open(image_source) as original:
                image = original.convert("RGB")
                if crop and any(crop):
                    left, top, right, bottom = crop
                    width, height = image.size
                    image = image.crop((
                        round(left * width), round(top * height),
                        round((1 - right) * width), round((1 - bottom) * height),
                    ))
                if self._windows_language:
                    image.thumbnail((3500, 3500))
                    png = BytesIO()
                    image.save(png, format="PNG")
                    text = self._run_windows_ocr(self._windows_language, png.getvalue())
                    # Windows OCR 常在相邻汉字间加空格。保留数字、拉丁文本和换行。
                    return re.sub(r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])", "", text)
                return pytesseract.image_to_string(
                    image, lang=self._language, timeout=25
                ).strip()
        except Exception as exc:
            logger.warning("%s OCR 失败: %s", location, exc)
            self.warn(f"{location}的图像 OCR 失败，请核对原文件")
            return ""

    @staticmethod
    def _run_windows_ocr(language: str, png: bytes = b"") -> str:
        system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        powershell = system_root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        script = Path(__file__).with_name("windows_ocr.ps1").read_text(encoding="utf-8")
        command = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        image = base64.b64encode(png)
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
            input=language.encode("ascii") + b"\n" + image + b"\n",
            capture_output=True,
            check=True,
            timeout=25,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return result.stdout.decode("utf-8").strip()


class FileExtractor:
    @staticmethod
    def _slide_shapes(shapes):
        for shape in shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                yield from FileExtractor._slide_shapes(shape.shapes)
            else:
                yield shape

    @staticmethod
    def _slide_table_rows(table):
        return [
            ["" if cell.is_spanned else cell.text for cell in row.cells]
            for row in table.rows
        ]

    @classmethod
    def extract_tables(cls, file_path) -> list[tuple[int | None, list[list[str]]]]:
        """读取原生表格的网格，供导出使用。"""
        suffix = Path(file_path).suffix.lower()
        if suffix == ".pptx":
            return [
                (index, cls._slide_table_rows(shape.table))
                for index, slide in enumerate(Presentation(file_path).slides, 1)
                for shape in cls._slide_shapes(slide.shapes) if shape.has_table
            ]
        if suffix == ".docx":
            return [
                (None, [[cell.text for cell in row.cells] for row in table.rows])
                for table in Document(file_path).tables
            ]
        return []

    @classmethod
    def extract_sections(
        cls, file_path: str, *, warnings: list[str] | None = None
    ) -> list[tuple[int | None, str]]:
        """按原始 PDF 页码或 PPTX 幻灯片编号提取，保留可用文本及 OCR 提示。"""
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in {".pdf", ".pptx"}:
            text = cls.extract_text(file_path, warnings=warnings)
            return [(None, text)] if text else []

        ocr = _LocalOCR(warnings if warnings is not None else [])
        if ext == ".pdf":
            sections = cls._extract_pdf_sections(file_path, ocr)
        else:
            sections = cls._extract_pptx_sections(file_path, ocr)
        sections = [(page, text) for page, text in sections if text]
        if not sections:
            detail = f"（{ocr.warnings[0]}）" if ocr.warnings else ""
            raise ValueError(f"{ext[1:].upper()} 未提取到可用文字{detail}")
        return sections

    @staticmethod
    def _extract_pptx_sections(file_path: str, ocr: _LocalOCR) -> list[tuple[int, str]]:
        presentation = Presentation(file_path)

        def shape_text(shapes, location: str):
            for shape in FileExtractor._slide_shapes(shapes):
                if shape.has_table:
                    rows = []
                    for row in FileExtractor._slide_table_rows(shape.table):
                        cells = [" ".join(cell.split()) for cell in row]
                        if any(cells):
                            rows.append("\t".join(cells))
                    yield "\n".join(rows)
                elif isinstance(shape, Picture):
                    try:
                        image = BytesIO(shape.image.blob)
                        crop = (shape.crop_left, shape.crop_top, shape.crop_right, shape.crop_bottom)
                    except (AttributeError, ValueError) as exc:
                        logger.warning("%s无法读取嵌入图片: %s", location, exc)
                        ocr.warn(f"{location}有嵌入图片无法读取，请核对原文件")
                    else:
                        yield ocr.read(image, location, crop=crop)
                elif shape.has_text_frame:
                    yield shape.text.strip()

        sections = []
        for index, slide in enumerate(presentation.slides, start=1):
            location = f"第 {index} 张幻灯片"
            parts = [part for part in shape_text(slide.shapes, location) if part]
            if not parts and len(slide.shapes):
                ocr.warn(f"{location}没有提取到文字，请核对原文件")
            sections.append((index, "\n".join(parts)))
        return sections

    @classmethod
    def _extract_pdf_sections(cls, file_path: str, ocr: _LocalOCR) -> list[tuple[int, str]]:
        if fitz:
            try:
                doc = fitz.open(file_path)
            except (OSError, RuntimeError, ValueError):
                logger.warning("PyMuPDF 无法打开 PDF，改用 PyPDF2")
            else:
                with doc:
                    if doc.needs_pass:
                        raise ValueError("PDF 文件已加密，请提供未加密的 PDF 文件")
                    return [
                        (index, cls._extract_pdf_page(page, index, ocr))
                        for index, page in enumerate(doc, start=1)
                    ]

        with open(file_path, "rb") as stream:
            reader = PdfReader(stream)
            if reader.is_encrypted:
                raise ValueError("PDF 文件已加密，请提供未加密的 PDF 文件")
            sections = []
            for index, page in enumerate(reader.pages, start=1):
                location = f"PDF 第 {index} 页"
                try:
                    native = (page.extract_text() or "").strip()
                except Exception as exc:
                    logger.warning("%s文字解析失败: %s", location, exc)
                    ocr.warn(f"{location}文字解析不完整，请核对原文件")
                    native = ""
                try:
                    images = page.images
                except Exception as exc:
                    logger.warning("%s图片读取失败: %s", location, exc)
                    ocr.warn(f"{location}图片读取不完整，请核对原文件")
                    images = []
                scanned = [ocr.read(BytesIO(image.data), location) for image in images]
                if not native and not any(scanned) and page.get_contents():
                    ocr.warn(f"{location}没有提取到文字，请核对原文件")
                sections.append((index, cls._merge_page_text(native, scanned)))
            return sections

    @classmethod
    def _extract_pdf_page(cls, page, index: int, ocr: _LocalOCR) -> str:
        location = f"PDF 第 {index} 页"
        native = ""
        try:
            native = page.get_text("text").strip()
            if native:
                # 文字页也可能含有题目截图，单独识别图片区域。
                regions = dict.fromkeys(tuple(image["bbox"]) for image in page.get_image_info())
                clips = [fitz.Rect(bbox) * page.rotation_matrix for bbox in regions]
            else:
                # 扫描页整页渲染，覆盖多张拼接的扫描图或矢量描边文字。
                clips = [page.rect] if page.get_bboxlog() else []
        except Exception as exc:
            logger.warning("%s文字或图片定位失败: %s", location, exc)
            ocr.warn(f"{location}解析不完整，请核对原文件")
            clips = [page.rect]

        scanned = []
        if clips and ocr.ready(location):
            for clip in clips:
                clip = clip & page.rect
                if clip.is_empty:
                    continue
                scale = min(200 / 72, 3500 / max(clip.width, clip.height))
                try:
                    rendered = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip)
                    image = BytesIO(rendered.tobytes("png"))
                except Exception as exc:
                    logger.warning("%s渲染失败: %s", location, exc)
                    ocr.warn(f"{location}的图像无法渲染，请核对原文件")
                    continue
                scanned.append(ocr.read(image, location))
            if not native and not any(scanned):
                ocr.warn(f"{location}没有提取到文字，请核对原文件")
        return cls._merge_page_text(native, scanned)

    @staticmethod
    def _merge_page_text(native: str, scanned: list[str]) -> str:
        # 可搜索扫描件的原生文字层可能和图片 OCR 重复。
        previous = {" ".join(line.split()) for line in native.splitlines()}
        parts = [native] if native else []
        for text in scanned:
            new_lines = [line for line in text.splitlines() if " ".join(line.split()) not in previous]
            extra = "\n".join(new_lines).strip()
            if extra:
                parts.append(extra)
                previous.update(" ".join(line.split()) for line in new_lines)
        return "\n".join(parts)

    @classmethod
    def extract_text_from_pptx(cls, file_path: str, *, warnings: list[str] | None = None) -> str:
        return "\n\n".join(text for _, text in cls.extract_sections(file_path, warnings=warnings))

    @classmethod
    def extract_text_from_pdf(cls, file_path: str, *, warnings: list[str] | None = None) -> str:
        return "\n\n".join(text for _, text in cls.extract_sections(file_path, warnings=warnings))

    @staticmethod
    def extract_text_from_docx(file_path: str) -> str:
        """从 DOCX 文件中提取文本"""
        try:
            doc = Document(file_path)
            text = ""
            for para in doc.paragraphs:
                if para.text.strip():
                    text += para.text + "\n"

            for table in doc.tables:
                for row in table.rows:
                    row_text = []
                    for cell in row.cells:
                        cell_text = cell.text.strip()
                        if cell_text:
                            row_text.append(cell_text)
                    if row_text:
                        text += "\t".join(row_text) + "\n"

            for section in doc.sections:
                header_text = section.header
                footer_text = section.footer
                for para in header_text.paragraphs:
                    if para.text.strip():
                        text += para.text + "\n"
                for para in footer_text.paragraphs:
                    if para.text.strip():
                        text += para.text + "\n"

            return text.strip()
        except Exception as e:
            raise Exception(f"DOCX 文件处理失败: {str(e)}")

    @staticmethod
    def extract_text_from_doc(file_path: str) -> str:
        """从旧版 DOC 文件中提取文本"""
        if not win32:
            raise Exception("读取 .doc 文件需要安装 pywin32，并且本机需要安装 Microsoft Word")

        word_app = None
        doc = None
        try:
            word_app = win32.DispatchEx("Word.Application")
            word_app.Visible = False
            word_app.DisplayAlerts = 0
            doc = word_app.Documents.Open(file_path, ReadOnly=True)
            text = doc.Content.Text or ""
            return text.strip()
        except Exception as e:
            raise Exception(f"DOC 文件处理失败: {str(e)}")
        finally:
            try:
                if doc is not None:
                    doc.Close(False)
            except Exception:
                pass
            try:
                if word_app is not None:
                    word_app.Quit()
            except Exception:
                pass

    @staticmethod
    def extract_text_from_image(file_path: str, *, warnings: list[str] | None = None) -> str:
        """从图片文件中提取文本"""
        ocr = _LocalOCR(warnings if warnings is not None else [])
        text = ocr.read(file_path, "上传图片")
        if text:
            return text
        detail = f"（{ocr.warnings[-1]}）" if ocr.warnings else ""
        raise ValueError(f"图片中未识别到文本{detail}")

    @staticmethod
    def extract_text_from_txt(file_path: str) -> str:
        """从 TXT 文件中提取文本"""
        try:
            # 检测文件编码
            with open(file_path, 'rb') as f:
                raw_data = f.read()
                detected = chardet.detect(raw_data)
                encoding = detected.get('encoding') or 'utf-8'

            # 尝试多种编码
            encodings_to_try = [encoding, 'utf-8', 'gbk', 'gb2312', 'utf-16', 'latin1']
            for enc in encodings_to_try:
                try:
                    text = raw_data.decode(enc)
                    return text.strip()
                except UnicodeDecodeError:
                    continue

            raise Exception("无法识别文件编码")
        except Exception as e:
            raise Exception(f"TXT 文件处理失败: {str(e)}")

    @classmethod
    def extract_text(cls, file_path: str, *, warnings: list[str] | None = None) -> str:
        """根据文件扩展名提取文本"""
        ext = os.path.splitext(file_path)[1].lower()
        if ext == '.pptx':
            return cls.extract_text_from_pptx(file_path, warnings=warnings)
        elif ext == '.pdf':
            return cls.extract_text_from_pdf(file_path, warnings=warnings)
        elif ext == '.doc':
            return cls.extract_text_from_doc(file_path)
        elif ext == '.docx':
            return cls.extract_text_from_docx(file_path)
        elif ext == '.txt':
            return cls.extract_text_from_txt(file_path)
        elif ext in ['.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif', '.webp']:
            return cls.extract_text_from_image(file_path, warnings=warnings)
        else:
            raise ValueError(f"不支持的文件类型: {ext}")
