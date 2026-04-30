#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
格式转换管理器模块

功能说明：
    - 电子书格式转换
    - 支持PDF/TXT/EPUB/MOBI格式互转
    - 批量格式转换
    - 转换进度跟踪

依赖说明：
    - ebooklib: EPUB处理
    - PyPDF2/pypdf: PDF处理
    - calibre（可选）: 完整的电子书转换工具

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from sqlalchemy.orm import Session

from config import config
from database.models import Book


class ConvertStatus(Enum):
    """转换状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ConvertResult:
    """
    格式转换结果数据类
    
    属性:
        success: 是否成功
        source_path: 源文件路径
        output_path: 输出文件路径
        source_format: 源格式
        target_format: 目标格式
        error_message: 错误信息
        file_size: 输出文件大小
    """
    success: bool = True
    source_path: str = ""
    output_path: str = ""
    source_format: str = ""
    target_format: str = ""
    error_message: Optional[str] = None
    file_size: int = 0


@dataclass
class ConvertTask:
    """
    格式转换任务数据类
    
    属性:
        task_id: 任务ID
        source_book_id: 源书籍ID
        source_path: 源文件路径
        target_format: 目标格式
        status: 转换状态
        progress: 进度（0-100）
        result: 转换结果
        created_at: 创建时间
        completed_at: 完成时间
    """
    task_id: str = ""
    source_book_id: Optional[int] = None
    source_path: str = ""
    target_format: str = ""
    status: ConvertStatus = ConvertStatus.PENDING
    progress: int = 0
    result: Optional[ConvertResult] = None
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None


class ConvertManager:
    """
    格式转换器类
    
    负责电子书格式转换功能。
    
    支持的转换：
    - PDF -> TXT
    - TXT -> EPUB
    - EPUB -> TXT
    - 其他格式需要依赖外部工具
    
    属性:
        session: 数据库会话
        _calibre_available: Calibre是否可用
    """
    
    # 支持的转换映射
    # 键: 源格式, 值: 支持的目标格式列表
    SUPPORTED_CONVERSIONS = {
        'pdf': ['txt'],
        'txt': ['epub', 'pdf'],
        'epub': ['txt', 'pdf'],
    }
    
    def __init__(self, session: Session):
        """
        初始化格式转换器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
        self._calibre_available = self._check_calibre()
        self._tasks: Dict[str, ConvertTask] = {}
    
    def _check_calibre(self) -> bool:
        """
        检查Calibre的ebook-convert工具是否可用
        
        Calibre提供了强大的电子书格式转换功能。
        
        返回:
            布尔值
        """
        try:
            result = subprocess.run(
                ['ebook-convert', '--version'],
                capture_output=True,
                text=True,
                timeout=10
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False
    
    # ========== 格式转换能力查询 ==========
    
    def get_supported_source_formats(self) -> List[str]:
        """
        获取支持的源格式列表
        
        返回:
            格式列表
        """
        return list(self.SUPPORTED_CONVERSIONS.keys())
    
    def get_supported_target_formats(self, source_format: str) -> List[str]:
        """
        获取指定源格式支持的目标格式
        
        参数:
            source_format: 源格式（不带点，如 'pdf'）
            
        返回:
            目标格式列表
        """
        source_format = source_format.lower().lstrip('.')
        return self.SUPPORTED_CONVERSIONS.get(source_format, [])
    
    def can_convert(self, source_format: str, target_format: str) -> bool:
        """
        检查是否可以从源格式转换到目标格式
        
        参数:
            source_format: 源格式
            target_format: 目标格式
            
        返回:
            布尔值
        """
        source_format = source_format.lower().lstrip('.')
        target_format = target_format.lower().lstrip('.')
        
        # 相同格式不需要转换
        if source_format == target_format:
            return False
        
        # 检查是否在支持的转换列表中
        supported = self.get_supported_target_formats(source_format)
        return target_format in supported
    
    # ========== 核心转换方法 ==========
    
    def convert_book(self, book_id: int, target_format: str,
                     output_dir: str = None) -> ConvertResult:
        """
        转换指定书籍的格式
        
        参数:
            book_id: 书籍ID
            target_format: 目标格式
            output_dir: 输出目录（None表示使用默认导出目录）
            
        返回:
            ConvertResult对象
        """
        # 获取书籍信息
        book = self.session.query(Book).filter_by(id=book_id).first()
        if not book:
            return ConvertResult(
                success=False,
                error_message=f"书籍不存在: ID={book_id}"
            )
        
        # 检查是否可以转换
        source_format = book.file_format.lower()
        target_format = target_format.lower().lstrip('.')
        
        if not self.can_convert(source_format, target_format):
            return ConvertResult(
                success=False,
                source_format=source_format,
                target_format=target_format,
                error_message=f"不支持从 {source_format} 转换到 {target_format}"
            )
        
        # 确定输出目录
        if output_dir is None:
            output_dir = config.EXPORT_DIR
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # 生成输出文件名
        source_path = Path(book.file_path)
        output_filename = f"{source_path.stem}.{target_format}"
        output_file = output_path / output_filename
        
        # 执行转换
        return self._convert_file(
            source_path=str(source_path),
            output_path=str(output_file),
            source_format=source_format,
            target_format=target_format,
            book_title=book.title,
            book_author=book.author
        )
    
    def convert_file(self, source_path: str, target_format: str,
                     output_path: str = None,
                     title: str = None, author: str = None) -> ConvertResult:
        """
        转换单个文件（不依赖数据库）
        
        参数:
            source_path: 源文件路径
            target_format: 目标格式
            output_path: 输出文件路径（None表示自动生成）
            title: 书籍标题（用于元数据）
            author: 书籍作者（用于元数据）
            
        返回:
            ConvertResult对象
        """
        source = Path(source_path)
        if not source.exists():
            return ConvertResult(
                success=False,
                error_message=f"源文件不存在: {source_path}"
            )
        
        # 获取源格式
        source_format = source.suffix.lower().lstrip('.')
        target_format = target_format.lower().lstrip('.')
        
        # 检查转换支持
        if not self.can_convert(source_format, target_format):
            return ConvertResult(
                success=False,
                source_format=source_format,
                target_format=target_format,
                error_message=f"不支持从 {source_format} 转换到 {target_format}"
            )
        
        # 生成输出路径
        if output_path is None:
            output_dir = config.EXPORT_DIR
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = str(output_dir / f"{source.stem}.{target_format}")
        
        # 执行转换
        return self._convert_file(
            source_path=str(source),
            output_path=output_path,
            source_format=source_format,
            target_format=target_format,
            book_title=title,
            book_author=author
        )
    
    def _convert_file(self, source_path: str, output_path: str,
                      source_format: str, target_format: str,
                      book_title: str = None, book_author: str = None) -> ConvertResult:
        """
        执行实际的格式转换
        
        根据源格式和目标格式选择合适的转换方法。
        
        参数:
            source_path: 源文件路径
            output_path: 输出文件路径
            source_format: 源格式
            target_format: 目标格式
            book_title: 书籍标题
            book_author: 书籍作者
            
        返回:
            ConvertResult对象
        """
        result = ConvertResult(
            source_path=source_path,
            output_path=output_path,
            source_format=source_format,
            target_format=target_format
        )
        
        try:
            # 优先使用Calibre（如果可用）
            if self._calibre_available:
                return self._convert_with_calibre(
                    source_path, output_path, target_format,
                    book_title, book_author
                )
            
            # 使用内置转换方法
            conversion_key = f"{source_format}_to_{target_format}"
            
            conversion_methods = {
                'pdf_to_txt': self._pdf_to_txt,
                'txt_to_epub': self._txt_to_epub,
                'txt_to_pdf': self._txt_to_pdf,
                'epub_to_txt': self._epub_to_txt,
                'epub_to_pdf': self._epub_to_pdf,
            }
            
            method = conversion_methods.get(conversion_key)
            if method:
                success = method(source_path, output_path, book_title, book_author)
                if success:
                    # 获取输出文件大小
                    output = Path(output_path)
                    if output.exists():
                        result.file_size = output.stat().st_size
                        result.success = True
                    else:
                        result.success = False
                        result.error_message = "转换完成但输出文件不存在"
                else:
                    result.success = False
                    result.error_message = f"转换失败: {conversion_key}"
            else:
                result.success = False
                result.error_message = f"不支持的转换: {source_format} -> {target_format}"
                
        except Exception as e:
            result.success = False
            result.error_message = f"转换异常: {str(e)}"
        
        return result
    
    # ========== Calibre转换（推荐） ==========
    
    def _convert_with_calibre(self, source_path: str, output_path: str,
                               target_format: str, title: str = None,
                               author: str = None) -> ConvertResult:
        """
        使用Calibre的ebook-convert工具进行转换
        
        Calibre支持几乎所有主流电子书格式的互转。
        
        参数:
            source_path: 源文件路径
            output_path: 输出文件路径
            target_format: 目标格式
            title: 书籍标题
            author: 书籍作者
            
        返回:
            ConvertResult对象
        """
        result = ConvertResult(
            source_path=source_path,
            output_path=output_path,
            target_format=target_format
        )
        
        try:
            # 构建命令
            cmd = ['ebook-convert', source_path, output_path]
            
            # 添加元数据参数
            if title:
                cmd.extend(['--title', title])
            if author:
                cmd.extend(['--authors', author])
            
            # 执行转换
            process = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=config.CONVERT_TIMEOUT
            )
            
            if process.returncode == 0:
                # 转换成功
                output = Path(output_path)
                if output.exists():
                    result.success = True
                    result.file_size = output.stat().st_size
                else:
                    result.success = False
                    result.error_message = "Calibre转换完成但输出文件不存在"
            else:
                result.success = False
                result.error_message = f"Calibre转换失败: {process.stderr}"
                
        except subprocess.TimeoutExpired:
            result.success = False
            result.error_message = f"转换超时（超过{config.CONVERT_TIMEOUT}秒）"
        except Exception as e:
            result.success = False
            result.error_message = f"Calibre转换异常: {str(e)}"
        
        return result
    
    # ========== 内置转换方法 ==========
    
    def _pdf_to_txt(self, source_path: str, output_path: str,
                     title: str = None, author: str = None) -> bool:
        """
        PDF转TXT（内置实现）
        
        参数:
            source_path: 源PDF路径
            output_path: 输出TXT路径
            title: 标题（可选）
            author: 作者（可选）
            
        返回:
            布尔值，表示是否成功
        """
        try:
            # 尝试使用pdfplumber
            try:
                import pdfplumber
                
                with pdfplumber.open(source_path) as pdf:
                    all_text = []
                    
                    # 添加标题信息
                    if title:
                        all_text.append(f"标题: {title}")
                    if author:
                        all_text.append(f"作者: {author}")
                    if title or author:
                        all_text.append("=" * 50)
                        all_text.append("")
                    
                    # 提取每页文本
                    for i, page in enumerate(pdf.pages):
                        text = page.extract_text()
                        if text:
                            all_text.append(f"\n--- 第 {i+1} 页 ---\n")
                            all_text.append(text)
                    
                    # 写入文件
                    with open(output_path, 'w', encoding='utf-8') as f:
                        f.write('\n'.join(all_text))
                    
                    return True
                    
            except ImportError:
                pass
            
            # 尝试使用PyMuPDF (fitz)
            try:
                import fitz
                
                doc = fitz.open(source_path)
                all_text = []
                
                if title:
                    all_text.append(f"标题: {title}")
                if author:
                    all_text.append(f"作者: {author}")
                if title or author:
                    all_text.append("=" * 50)
                    all_text.append("")
                
                for i, page in enumerate(doc):
                    text = page.get_text()
                    if text:
                        all_text.append(f"\n--- 第 {i+1} 页 ---\n")
                        all_text.append(text)
                
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write('\n'.join(all_text))
                
                doc.close()
                return True
                
            except ImportError:
                pass
            
            return False
            
        except Exception:
            return False
    
    def _txt_to_epub(self, source_path: str, output_path: str,
                      title: str = None, author: str = None) -> bool:
        """
        TXT转EPUB（内置实现）
        
        参数:
            source_path: 源TXT路径
            output_path: 输出EPUB路径
            title: 标题
            author: 作者
            
        返回:
            布尔值
        """
        try:
            # 尝试使用ebooklib
            try:
                from ebooklib import epub
                
                # 读取TXT内容
                with open(source_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 创建EPUB书籍
                book = epub.EpubBook()
                
                # 设置元数据
                book.set_identifier('id123456')
                book.set_title(title or 'Untitled')
                book.set_language('zh')
                
                if author:
                    book.add_author(author)
                
                # 简单的章节分割（按空行或标题）
                chapters = self._split_txt_to_chapters(content)
                
                # 创建章节
                spine = ['nav']
                toc = []
                
                for i, (chapter_title, chapter_content) in enumerate(chapters):
                    # 创建XHTML章节
                    xhtml_content = f'''<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head>
    <title>{chapter_title}</title>
</head>
<body>
    <h1>{chapter_title}</h1>
    <p>{chapter_content.replace(chr(10), '</p><p>')}</p>
</body>
</html>'''
                    
                    chapter_file = f'chapter_{i+1}.xhtml'
                    c = epub.EpubHtml(
                        title=chapter_title,
                        file_name=chapter_file,
                        content=xhtml_content
                    )
                    
                    book.add_item(c)
                    spine.append(c)
                    toc.append(epub.Link(chapter_file, chapter_title, f'chapter_{i+1}'))
                
                # 添加导航
                book.toc = tuple(toc)
                book.spine = spine
                
                book.add_item(epub.EpubNcx())
                book.add_item(epub.EpubNav())
                
                # 写入EPUB文件
                epub.write_epub(output_path, book, {})
                
                return True
                
            except ImportError:
                pass
            
            return False
            
        except Exception:
            return False
    
    def _split_txt_to_chapters(self, content: str) -> List[Tuple[str, str]]:
        """
        将TXT内容分割为章节
        
        参数:
            content: 文本内容
            
        返回:
            章节列表，每个元素为(章节标题, 章节内容)
        """
        # 简单的章节分割逻辑
        # 查找类似 "第X章"、"Chapter X" 等标题
        
        import re
        
        # 章节标题模式
        patterns = [
            r'^第[一二三四五六七八九十零百千万\d]+[章节回]',  # 第X章/回
            r'^Chapter\s+\d+',  # Chapter X
            r'^[一二三四五六七八九十]+、',  # 一、二、
        ]
        
        lines = content.split('\n')
        
        chapters = []
        current_title = "正文"
        current_content = []
        
        for line in lines:
            # 检查是否是章节标题
            is_chapter_title = False
            for pattern in patterns:
                if re.match(pattern, line.strip()):
                    is_chapter_title = True
                    break
            
            if is_chapter_title and len(line.strip()) < 50:
                # 保存当前章节
                if current_content:
                    chapters.append((current_title, '\n'.join(current_content)))
                    current_content = []
                
                # 开始新章节
                current_title = line.strip()
            else:
                current_content.append(line)
        
        # 保存最后一章
        if current_content:
            chapters.append((current_title, '\n'.join(current_content)))
        
        # 如果没有检测到章节，创建一个默认章节
        if not chapters:
            chapters = [("正文", content)]
        
        return chapters
    
    def _txt_to_pdf(self, source_path: str, output_path: str,
                     title: str = None, author: str = None) -> bool:
        """
        TXT转PDF（内置实现）
        
        参数:
            source_path: 源TXT路径
            output_path: 输出PDF路径
            title: 标题
            author: 作者
            
        返回:
            布尔值
        """
        try:
            # 尝试使用reportlab
            try:
                from reportlab.lib.pagesizes import A4
                from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
                from reportlab.lib.units import inch
                from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
                from reportlab.lib.fonts import addMapping
                from reportlab.pdfbase import pdfmetrics
                from reportlab.pdfbase.ttfonts import TTFont
                
                # 读取TXT内容
                with open(source_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 创建PDF文档
                doc = SimpleDocTemplate(
                    output_path,
                    pagesize=A4,
                    rightMargin=72,
                    leftMargin=72,
                    topMargin=72,
                    bottomMargin=72
                )
                
                # 样式
                styles = getSampleStyleSheet()
                
                # 构建内容
                story = []
                
                # 添加标题
                if title:
                    title_style = ParagraphStyle(
                        'CustomTitle',
                        parent=styles['Title'],
                        fontSize=24,
                        spaceAfter=30,
                        alignment=1  # 居中
                    )
                    story.append(Paragraph(title, title_style))
                
                if author:
                    author_style = ParagraphStyle(
                        'CustomAuthor',
                        parent=styles['Normal'],
                        fontSize=14,
                        spaceAfter=30,
                        alignment=1
                    )
                    story.append(Paragraph(f"作者: {author}", author_style))
                
                if title or author:
                    story.append(Spacer(1, 30))
                
                # 添加正文
                # 将换行转换为段落
                paragraphs = content.split('\n')
                
                body_style = ParagraphStyle(
                    'CustomBody',
                    parent=styles['Normal'],
                    fontSize=12,
                    leading=18,
                    firstLineIndent=24,
                    spaceBefore=6,
                    spaceAfter=6
                )
                
                for para in paragraphs:
                    if para.strip():
                        # 转义特殊字符
                        para = para.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                        story.append(Paragraph(para, body_style))
                    else:
                        story.append(Spacer(1, 12))
                
                # 生成PDF
                doc.build(story)
                
                return True
                
            except ImportError:
                pass
            
            return False
            
        except Exception:
            return False
    
    def _epub_to_txt(self, source_path: str, output_path: str,
                     title: str = None, author: str = None) -> bool:
        """
        EPUB转TXT（内置实现）
        
        参数:
            source_path: 源EPUB路径
            output_path: 输出TXT路径
            title: 标题（可选）
            author: 作者（可选）
            
        返回:
            布尔值
        """
        try:
            # 尝试使用ebooklib
            try:
                from ebooklib import epub
                from ebooklib.utils import parse_html_string
                
                # 读取EPUB
                book = epub.read_epub(source_path)
                
                all_text = []
                
                # 添加元数据
                if title:
                    all_text.append(f"标题: {title}")
                elif book.title:
                    all_text.append(f"标题: {book.title}")
                
                if author:
                    all_text.append(f"作者: {author}")
                else:
                    # 尝试从元数据获取作者
                    creators = book.get_metadata('DC', 'creator')
                    if creators:
                        all_text.append(f"作者: {creators[0][0]}")
                
                if all_text:
                    all_text.append("=" * 50)
                    all_text.append("")
                
                # 提取所有文档内容
                for item in book.get_items():
                    if item.get_type() == ebooklib.ITEM_DOCUMENT:
                        try:
                            # 解析HTML并提取文本
                            html_content = item.get_content().decode('utf-8', errors='ignore')
                            text = self._extract_text_from_html(html_content)
                            
                            if text.strip():
                                all_text.append(text)
                                all_text.append("\n\n")
                        except Exception:
                            continue
                
                # 写入文件
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(''.join(all_text))
                
                return True
                
            except ImportError:
                pass
            
            return False
            
        except Exception:
            return False
    
    def _extract_text_from_html(self, html_content: str) -> str:
        """
        从HTML中提取纯文本
        
        参数:
            html_content: HTML字符串
            
        返回:
            纯文本
        """
        try:
            from html.parser import HTMLParser
            
            class TextExtractor(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self.text_parts = []
                    self.in_script = False
                    self.in_style = False
                
                def handle_starttag(self, tag, attrs):
                    tag_lower = tag.lower()
                    if tag_lower == 'script':
                        self.in_script = True
                    elif tag_lower == 'style':
                        self.in_style = True
                    elif tag_lower in ['p', 'div', 'br', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li']:
                        self.text_parts.append('\n')
                
                def handle_endtag(self, tag):
                    tag_lower = tag.lower()
                    if tag_lower == 'script':
                        self.in_script = False
                    elif tag_lower == 'style':
                        self.in_style = False
                
                def handle_data(self, data):
                    if not self.in_script and not self.in_style:
                        self.text_parts.append(data)
                
                def get_text(self):
                    import re
                    text = ''.join(self.text_parts)
                    # 清理多余的空白
                    text = re.sub(r' +', ' ', text)
                    text = re.sub(r'\n\s*\n', '\n\n', text)
                    return text.strip()
            
            extractor = TextExtractor()
            extractor.feed(html_content)
            extractor.close()
            
            return extractor.get_text()
            
        except Exception:
            return html_content
    
    def _epub_to_pdf(self, source_path: str, output_path: str,
                      title: str = None, author: str = None) -> bool:
        """
        EPUB转PDF
        
        参数:
            source_path: 源EPUB路径
            output_path: 输出PDF路径
            title: 标题
            author: 作者
            
        返回:
            布尔值
        """
        # 简单实现：先转TXT，再转PDF
        with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as tmp:
            tmp_path = tmp.name
        
        try:
            # 第一步：EPUB转TXT
            if not self._epub_to_txt(source_path, tmp_path, title, author):
                return False
            
            # 第二步：TXT转PDF
            return self._txt_to_pdf(tmp_path, output_path, title, author)
            
        finally:
            # 清理临时文件
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
    
    # ========== 批量转换 ==========
    
    def batch_convert(self, book_ids: List[int], target_format: str,
                      output_dir: str = None) -> Dict[int, ConvertResult]:
        """
        批量转换书籍格式
        
        参数:
            book_ids: 书籍ID列表
            target_format: 目标格式
            output_dir: 输出目录
            
        返回:
            字典，键为书籍ID，值为转换结果
        """
        results = {}
        
        for book_id in book_ids:
            result = self.convert_book(book_id, target_format, output_dir)
            results[book_id] = result
        
        return results
    
    # ========== 转换任务管理 ==========
    
    def create_convert_task(self, book_id: int, target_format: str) -> str:
        """
        创建异步转换任务
        
        参数:
            book_id: 书籍ID
            target_format: 目标格式
            
        返回:
            任务ID
        """
        import uuid
        
        task_id = str(uuid.uuid4())
        
        book = self.session.query(Book).filter_by(id=book_id).first()
        
        task = ConvertTask(
            task_id=task_id,
            source_book_id=book_id,
            source_path=book.file_path if book else "",
            target_format=target_format,
            status=ConvertStatus.PENDING,
            progress=0
        )
        
        self._tasks[task_id] = task
        
        return task_id
    
    def get_task_status(self, task_id: str) -> Optional[ConvertTask]:
        """
        获取转换任务状态
        
        参数:
            task_id: 任务ID
            
        返回:
            ConvertTask对象，如果不存在返回None
        """
        return self._tasks.get(task_id)
    
    def cancel_task(self, task_id: str) -> bool:
        """
        取消转换任务
        
        参数:
            task_id: 任务ID
            
        返回:
            布尔值
        """
        task = self._tasks.get(task_id)
        if task and task.status in [ConvertStatus.PENDING, ConvertStatus.RUNNING]:
            task.status = ConvertStatus.CANCELLED
            return True
        return False
    
    def clear_completed_tasks(self):
        """
        清理已完成的任务
        """
        completed_ids = [
            task_id for task_id, task in self._tasks.items()
            if task.status in [ConvertStatus.SUCCESS, ConvertStatus.FAILED, ConvertStatus.CANCELLED]
        ]
        
        for task_id in completed_ids:
            del self._tasks[task_id]
