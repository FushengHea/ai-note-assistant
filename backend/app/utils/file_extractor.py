import logging
import os
from io import BytesIO
from pptx import Presentation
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
    from PIL import Image
except ImportError:
    pytesseract = None
    Image = None

try:
    import win32com.client as win32
except ImportError:
    win32 = None

class FileExtractor:
    @staticmethod
    def extract_text_from_pptx(file_path: str) -> str:
        """从 PPTX 文件中提取文本"""
        try:
            prs = Presentation(file_path)
            text = ""
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        text += shape.text + "\n"
            return text.strip()
        except Exception as e:
            raise Exception(f"PPTX 文件处理失败: {str(e)}")

    @staticmethod
    def extract_text_from_pdf(file_path: str) -> str:
        """从 PDF 文件中提取文本"""
        try:
            text = ""

            if fitz:
                try:
                    doc = fitz.open(file_path)
                    for page in doc:
                        page_text = page.get_text("text")
                        if page_text:
                            text += page_text + "\n"
                    doc.close()
                except Exception:
                    text = ""

            if not text.strip():
                reader = PdfReader(file_path)
                if reader.is_encrypted:
                    raise Exception("PDF 文件已加密，请提供未加密的 PDF 文件")
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"

            ocr_text = ""
            if pytesseract and Image:
                ocr_text = FileExtractor._extract_text_from_pdf_images(file_path)
                if ocr_text:
                    text += "\n" + ocr_text

            if not text.strip():
                raise Exception("PDF 文本和图像内容均无法提取，请检查文件是否为扫描件或图片公式。")

            return text.strip()
        except Exception as e:
            raise Exception(f"PDF 文件处理失败: {str(e)}")

    @staticmethod
    def _extract_text_from_pdf_images(file_path: str) -> str:
        if not pytesseract or not Image:
            return ""

        try:
            reader = PdfReader(file_path)
            text = ""
            for page in reader.pages:
                images = FileExtractor._extract_images_from_page(page)
                for image_bytes in images:
                    try:
                        image = Image.open(BytesIO(image_bytes))
                        if image.mode != "RGB":
                            image = image.convert("RGB")
                        page_text = pytesseract.image_to_string(image)
                        if page_text:
                            text += page_text + "\n"
                    except Exception:
                        continue
            return text.strip()
        except Exception:
            return ""

    @staticmethod
    def _extract_images_from_page(page) -> list:
        images = []
        try:
            if hasattr(page, "images"):
                for image_obj in page.images:
                    if hasattr(image_obj, "data"):
                        images.append(image_obj.data)
                    elif isinstance(image_obj, dict) and image_obj.get("data"):
                        images.append(image_obj.get("data"))
            elif "/Resources" in page and "/XObject" in page["/Resources"]:
                xobjects = page["/Resources"]["/XObject"]
                for obj in xobjects.values():
                    obj = obj.get_object()
                    if obj.get("/Subtype") == "/Image":
                        images.append(obj.get_data())
        except Exception:
            pass
        return images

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
    def extract_text_from_image(file_path: str) -> str:
        """从图片文件中提取文本"""
        if not pytesseract or not Image:
            raise Exception("图片 OCR 依赖未安装，请先安装 pytesseract 和 pillow")

        try:
            image = Image.open(file_path)
            if image.mode != "RGB":
                image = image.convert("RGB")

            text = pytesseract.image_to_string(image)
            if not text or not text.strip():
                raise Exception("图片中未识别到文本")
            return text.strip()
        except Exception as e:
            raise Exception(f"图片文件处理失败: {str(e)}")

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
    def extract_text(cls, file_path: str) -> str:
        """根据文件扩展名提取文本"""
        ext = os.path.splitext(file_path)[1].lower()
        if ext == '.pptx':
            return cls.extract_text_from_pptx(file_path)
        elif ext == '.pdf':
            return cls.extract_text_from_pdf(file_path)
        elif ext == '.doc':
            return cls.extract_text_from_doc(file_path)
        elif ext == '.docx':
            return cls.extract_text_from_docx(file_path)
        elif ext == '.txt':
            return cls.extract_text_from_txt(file_path)
        elif ext in ['.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif', '.webp']:
            return cls.extract_text_from_image(file_path)
        else:
            raise ValueError(f"不支持的文件类型: {ext}")