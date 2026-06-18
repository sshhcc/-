"""
多格式文档解析器
支持 PDF / DOCX / TXT 解析，通过 asyncio.to_thread 异步解耦
"""
import os
import io
from pathlib import Path
from typing import Optional, Union

from loguru import logger


def parse_docx(file_path: str) -> str:
    """解析 .docx 文件"""
    try:
        from docx import Document
        doc = Document(file_path)
        paragraphs = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                paragraphs.append(text)

        # 也解析表格中的文本
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    paragraphs.append(row_text)

        return "\n\n".join(paragraphs)
    except ImportError:
        logger.error("python-docx 未安装，无法解析 docx")
        raise
    except Exception as e:
        logger.error(f"解析 docx 失败: {e}")
        raise


def parse_pdf(file_path: str) -> str:
    """解析 .pdf 文件"""
    try:
        # 优先使用 pdfplumber (效果好)
        try:
            import pdfplumber
            text_parts = []
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        text_parts.append(text)
            if text_parts:
                return "\n\n".join(text_parts)
        except ImportError:
            pass
        except Exception:
            pass

        # 降级使用 PyPDF2
        from PyPDF2 import PdfReader
        reader = PdfReader(file_path)
        text_parts = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
        return "\n\n".join(text_parts)
    except ImportError:
        logger.error("pdfplumber/PyPDF2 未安装，无法解析 pdf")
        raise
    except Exception as e:
        logger.error(f"解析 pdf 失败: {e}")
        raise


def parse_txt(file_path: str) -> str:
    """解析 .txt 文件(含编码检测)"""
    try:
        # 尝试多种编码
        import chardet
        with open(file_path, "rb") as f:
            raw = f.read()
        detected = chardet.detect(raw)
        encoding = detected.get("encoding", "utf-8") if detected else "utf-8"
        return raw.decode(encoding)
    except ImportError:
        # 无 chardet 时尝试常见编码
        for enc in ["utf-8", "gbk", "gb2312", "latin-1"]:
            try:
                with open(file_path, "r", encoding=enc) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码")
    except Exception as e:
        logger.error(f"解析 txt 失败: {e}")
        raise


def parse_resume(file_path_or_bytes: Union[str, bytes, io.BytesIO]) -> str:
    """
    统一简历解析入口
    支持文件路径(str)、字节数据(bytes)或BytesIO对象
    自动识别 PDF/DOCX/TXT 格式
    """
    # 确定文件路径和内容
    if isinstance(file_path_or_bytes, str):
        path = Path(file_path_or_bytes)
        ext = path.suffix.lower()
        file_path = str(path)
    elif isinstance(file_path_or_bytes, (bytes, io.BytesIO)):
        if isinstance(file_path_or_bytes, bytes):
            data = file_path_or_bytes
            ext = _detect_format_from_bytes(data)
            file_path = None
        else:
            data = file_path_or_bytes.read()
            ext = _detect_format_from_bytes(data)
            file_path = None
    else:
        raise ValueError(f"不支持的文件类型: {type(file_path_or_bytes)}")

    logger.info(f"解析文档: 格式={ext}")

    if ext in [".docx", ".doc", "docx", "doc"]:
        if file_path:
            return parse_docx(file_path)
        # 对于 bytes，写入临时文件
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name
        try:
            return parse_docx(tmp_path)
        finally:
            os.unlink(tmp_path)

    elif ext in [".pdf", "pdf"]:
        if file_path:
            return parse_pdf(file_path)
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name
        try:
            return parse_pdf(tmp_path)
        finally:
            os.unlink(tmp_path)

    elif ext in [".txt", ".md", "txt", "md"]:
        if file_path:
            return parse_txt(file_path)
        return data.decode("utf-8")

    else:
        # 尝试作为纯文本处理
        if file_path:
            return parse_txt(file_path)
        return data.decode("utf-8")


def _detect_format_from_bytes(data: bytes) -> str:
    """从字节数据检测文档格式"""
    if data[:4] == b"%PDF":
        return "pdf"
    if data[:2] == b"PK":
        return "docx"
    return "txt"


async def parse_resume_async(file_path_or_bytes: Union[str, bytes, io.BytesIO]) -> str:
    """异步解析简历文档(在线程中执行，避免阻塞事件循环)"""
    import asyncio
    return await asyncio.to_thread(parse_resume, file_path_or_bytes)
