#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
PDF格式解析器模块

功能说明：
    - 解析PDF电子书
    - 提取元数据（书名、作者、出版社等）
    - 提取文本内容（用于全文检索）
    - 提取封面图片
    - 计算页数和字数

依赖说明：
    - PyPDF2 或 pypdf：用于基础PDF解析
    - pdfplumber（可选）：用于更精确的文本提取
    - fitz（PyMuPDF，可选）：用于高性能PDF处理

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import io
import re
from typing import Optional, List, Dict, Any
from pathlib import Path

from parsers.base_parser import BaseParser, ParseResult


class PDFParser(BaseParser):
    """
    PDF格式电子书解析器
    
    支持多种PDF解析库，优先使用性能更好的库。
    解析顺序：PyMuPDF (fitz) > pdfplumber > PyPDF2/pypdf
    
    属性:
        supported_formats: 支持的格式 ['.pdf']
    """
    
    supported_formats = ['.pdf']
    
    def __init__(self):
        """初始化PDF解析器"""
        super().__init__()
        self._available_libs = self._check_available_libraries()
    
    def _check_available_libraries(self) -> Dict[str, bool]:
        """
        检查可用的PDF解析库
        
        返回:
            字典，键为库名，值为是否可用
        """
        available = {
            'fitz': False,      # PyMuPDF（高性能）
            'pdfplumber': False, # 精确文本提取
            'pypdf': False,      # PyPDF2的继任者
            'PyPDF2': False      # 经典库
        }
        
        try:
            import fitz
            available['fitz'] = True
        except ImportError:
            pass
        
        try:
            import pdfplumber
            available['pdfplumber'] = True
        except ImportError:
            pass
        
        try:
            import pypdf
            available['pypdf'] = True
        except ImportError:
            pass
        
        try:
            import PyPDF2
            available['PyPDF2'] = True
        except ImportError:
            pass
        
        return available
    
    def _do_parse(self) -> ParseResult:
        """
        执行PDF解析
        
        根据可用的库选择最佳解析策略。
        
        返回:
            ParseResult对象
        """
        # 优先使用PyMuPDF（fitz），因为它性能最好且功能最全
        if self._available_libs.get('fitz'):
            return self._parse_with_fitz()
        
        # 其次使用pdfplumber，文本提取更精确
        if self._available_libs.get('pdfplumber'):
            return self._parse_with_pdfplumber()
        
        # 最后使用pypdf或PyPDF2
        if self._available_libs.get('pypdf'):
            return self._parse_with_pypdf()
        
        if self._available_libs.get('PyPDF2'):
            return self._parse_with_pypdf2()
        
        # 如果没有任何可用的库，返回错误
        return ParseResult(
            success=False,
            error_message="没有可用的PDF解析库。请安装以下库之一："
                         "PyMuPDF (fitz), pdfplumber, pypdf, 或 PyPDF2",
            file_format='.pdf'
        )
    
    def _parse_with_fitz(self) -> ParseResult:
        """
        使用PyMuPDF (fitz) 解析PDF（推荐）
        
        PyMuPDF是最快的PDF解析库，支持：
        - 元数据提取
        - 文本提取
        - 图片提取
        - 页面信息
        
        返回:
            ParseResult对象
        """
        import fitz
        
        result = ParseResult()
        result.file_format = '.pdf'
        
        try:
            # 打开PDF文件
            doc = fitz.open(str(self.file_path))
            
            # ========== 1. 提取元数据 ==========
            metadata = doc.metadata
            
            # 从PDF元数据中提取信息
            if metadata:
                # 标题
                if metadata.get('title'):
                    result.title = self._clean_text(metadata['title'])
                
                # 作者
                if metadata.get('author'):
                    result.author = self._clean_text(metadata['author'])
                
                # 主题/描述
                if metadata.get('subject'):
                    result.description = self._clean_text(metadata['subject'])
                
                # 关键词
                if metadata.get('keywords'):
                    result.metadata['keywords'] = metadata['keywords']
                
                # 创建者（可能是出版社）
                if metadata.get('creator'):
                    result.metadata['creator'] = metadata['creator']
                
                # 生产者
                if metadata.get('producer'):
                    result.metadata['producer'] = metadata['producer']
                
                # 创建日期
                if metadata.get('creationDate'):
                    result.metadata['creation_date'] = metadata['creationDate']
            
            # ========== 2. 页面信息 ==========
            result.page_count = doc.page_count
            
            # ========== 3. 提取文本内容（用于全文检索） ==========
            all_text = []
            for page_num in range(doc.page_count):
                page = doc[page_num]
                text = page.get_text()
                all_text.append(text)
            
            result.raw_content = '\n\n'.join(all_text)
            
            # 估算字数（中文按字符数，英文按单词数）
            if result.raw_content:
                # 简单的字数统计
                # 中文：每个字符算一个字
                # 英文：按空格分割算单词
                chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', result.raw_content))
                english_words = len(re.findall(r'\b[a-zA-Z]+\b', result.raw_content))
                result.word_count = chinese_chars + english_words
            
            # ========== 4. 提取封面图片（第一页） ==========
            if doc.page_count > 0:
                first_page = doc[0]
                # 获取页面的图片列表
                image_list = first_page.get_images()
                
                if image_list:
                    # 尝试提取封面图片
                    try:
                        # 获取第一个图片
                        xref = image_list[0][0]
                        base_image = doc.extract_image(xref)
                        if base_image:
                            result.cover_image = base_image.get('image')
                    except Exception:
                        # 如果图片提取失败，将页面渲染为图片
                        try:
                            pix = first_page.get_pixmap()
                            result.cover_image = pix.tobytes("png")
                        except Exception:
                            pass
            
            # ========== 5. 如果元数据为空，尝试从内容中提取 ==========
            if not result.title or not result.author:
                self._extract_metadata_from_content(result, result.raw_content)
            
            doc.close()
            result.success = True
            
        except Exception as e:
            result.success = False
            result.error_message = f"PyMuPDF解析失败: {str(e)}"
        
        return result
    
    def _parse_with_pdfplumber(self) -> ParseResult:
        """
        使用pdfplumber解析PDF
        
        pdfplumber在文本提取方面非常精确，特别适合表格。
        
        返回:
            ParseResult对象
        """
        import pdfplumber
        
        result = ParseResult()
        result.file_format = '.pdf'
        
        try:
            with pdfplumber.open(str(self.file_path)) as pdf:
                # ========== 1. 元数据 ==========
                metadata = pdf.metadata
                if metadata:
                    if metadata.get('Title'):
                        result.title = self._clean_text(metadata['Title'])
                    if metadata.get('Author'):
                        result.author = self._clean_text(metadata['Author'])
                    if metadata.get('Subject'):
                        result.description = self._clean_text(metadata['Subject'])
                
                # ========== 2. 页面信息 ==========
                result.page_count = len(pdf.pages)
                
                # ========== 3. 文本提取 ==========
                all_text = []
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        all_text.append(text)
                
                result.raw_content = '\n\n'.join(all_text)
                
                # 字数统计
                if result.raw_content:
                    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', result.raw_content))
                    english_words = len(re.findall(r'\b[a-zA-Z]+\b', result.raw_content))
                    result.word_count = chinese_chars + english_words
                
                # ========== 4. 从内容提取元数据 ==========
                if not result.title or not result.author:
                    self._extract_metadata_from_content(result, result.raw_content)
                
                result.success = True
                
        except Exception as e:
            result.success = False
            result.error_message = f"pdfplumber解析失败: {str(e)}"
        
        return result
    
    def _parse_with_pypdf(self) -> ParseResult:
        """
        使用pypdf解析PDF（PyPDF2的继任者）
        
        返回:
            ParseResult对象
        """
        import pypdf
        
        result = ParseResult()
        result.file_format = '.pdf'
        
        try:
            with open(self.file_path, 'rb') as f:
                reader = pypdf.PdfReader(f)
                
                # ========== 1. 元数据 ==========
                info = reader.metadata
                if info:
                    if info.title:
                        result.title = self._clean_text(str(info.title))
                    if info.author:
                        result.author = self._clean_text(str(info.author))
                    if info.subject:
                        result.description = self._clean_text(str(info.subject))
                
                # ========== 2. 页面信息 ==========
                result.page_count = len(reader.pages)
                
                # ========== 3. 文本提取 ==========
                all_text = []
                for page in reader.pages:
                    try:
                        text = page.extract_text()
                        if text:
                            all_text.append(text)
                    except Exception:
                        pass
                
                result.raw_content = '\n\n'.join(all_text)
                
                # 字数统计
                if result.raw_content:
                    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', result.raw_content))
                    english_words = len(re.findall(r'\b[a-zA-Z]+\b', result.raw_content))
                    result.word_count = chinese_chars + english_words
                
                # ========== 4. 从内容提取元数据 ==========
                if not result.title or not result.author:
                    self._extract_metadata_from_content(result, result.raw_content)
                
                result.success = True
                
        except Exception as e:
            result.success = False
            result.error_message = f"pypdf解析失败: {str(e)}"
        
        return result
    
    def _parse_with_pypdf2(self) -> ParseResult:
        """
        使用PyPDF2解析PDF（经典库，兼容性好）
        
        返回:
            ParseResult对象
        """
        import PyPDF2
        
        result = ParseResult()
        result.file_format = '.pdf'
        
        try:
            with open(self.file_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                
                # ========== 1. 元数据 ==========
                info = reader.metadata
                if info:
                    if info.title:
                        result.title = self._clean_text(str(info.title))
                    if info.author:
                        result.author = self._clean_text(str(info.author))
                
                # ========== 2. 页面信息 ==========
                result.page_count = len(reader.pages)
                
                # ========== 3. 文本提取 ==========
                all_text = []
                for page in reader.pages:
                    try:
                        text = page.extract_text()
                        if text:
                            all_text.append(text)
                    except Exception:
                        pass
                
                result.raw_content = '\n\n'.join(all_text)
                
                # 字数统计
                if result.raw_content:
                    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', result.raw_content))
                    english_words = len(re.findall(r'\b[a-zA-Z]+\b', result.raw_content))
                    result.word_count = chinese_chars + english_words
                
                result.success = True
                
        except Exception as e:
            result.success = False
            result.error_message = f"PyPDF2解析失败: {str(e)}"
        
        return result
    
    def _clean_text(self, text: str) -> str:
        """
        清理文本，移除多余的空白字符和特殊字符
        
        参数:
            text: 原始文本
            
        返回:
            清理后的文本
        """
        if not text:
            return ''
        
        # 移除PDF元数据中的特殊标记
        text = re.sub(r'\x00', '', text)
        # 移除多余的空白
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    def _extract_metadata_from_content(self, result: ParseResult, content: str):
        """
        从PDF内容中提取元数据
        
        分析前几页的内容，尝试识别书名、作者等信息。
        
        参数:
            result: ParseResult对象
            content: PDF文本内容
        """
        if not content:
            return
        
        # 获取前5000个字符（通常包含封面和版权页信息）
        preview = content[:5000]
        
        # 按行分割
        lines = preview.split('\n')
        lines = [line.strip() for line in lines if line.strip()]
        
        if not lines:
            return
        
        # ========== 提取书名 ==========
        # 书名通常是前几行中最长或字体最大的（但文本提取无法获取字体信息）
        # 策略：第一行或前几行中比较醒目的文本
        if not result.title:
            # 尝试第一行
            if lines:
                result.title = lines[0]
            
            # 如果第一行太短，尝试找更长的行
            if result.title and len(result.title) < 5 and len(lines) > 1:
                # 找前5行中最长的
                candidate = max(lines[:min(5, len(lines))], key=len)
                if len(candidate) > len(result.title):
                    result.title = candidate
        
        # ========== 提取作者 ==========
        if not result.author:
            # 模式1: "作者：XXX" 或 "著：XXX"
            author_patterns = [
                r'作者[：:]\s*(.+)',
                r'著[：:]\s*(.+)',
                r'编著[：:]\s*(.+)',
                r'主编[：:]\s*(.+)',
                r'Author[：:]\s*(.+)',
                r'by\s+([A-Z][a-zA-Z\s]+)',  # 英文: by Author Name
            ]
            
            for pattern in author_patterns:
                match = re.search(pattern, preview, re.IGNORECASE)
                if match:
                    author = match.group(1).strip()
                    # 过滤掉太短的匹配
                    if len(author) >= 2:
                        result.author = author
                        break
            
            # 如果还是没找到，尝试找包含"著"、"编"等关键词的行
            if not result.author:
                for line in lines[:20]:  # 只看前20行
                    # 检查是否包含作者相关关键词
                    if any(keyword in line for keyword in ['著', '编', '译', '作者', 'Author']):
                        # 提取可能的作者名
                        # 例如: "张三 著" 或 "李四编著"
                        match = re.search(r'(.+?)\s*(著|编|译|编著|主编)', line)
                        if match:
                            author = match.group(1).strip()
                            if len(author) >= 2:
                                result.author = author
                                break
        
        # ========== 提取出版社 ==========
        if not result.publisher:
            publisher_patterns = [
                r'出版社[：:]\s*(.+)',
                r'出版[：:]\s*(.+)',
                r'Publisher[：:]\s*(.+)',
            ]
            
            for pattern in publisher_patterns:
                match = re.search(pattern, preview)
                if match:
                    publisher = match.group(1).strip()
                    if len(publisher) >= 2:
                        result.publisher = publisher
                        break
        
        # ========== 提取ISBN ==========
        if not result.isbn:
            # ISBN格式: 978-7-111-12345-6 或 9787111123456
            isbn_pattern = r'ISBN[：:\s]?\s*([\d\-X]+)'
            match = re.search(isbn_pattern, preview, re.IGNORECASE)
            if match:
                result.isbn = match.group(1).strip()
