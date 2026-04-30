#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
EPUB格式解析器模块

功能说明：
    - 解析EPUB格式电子书
    - 提取OPF元数据（书名、作者、出版社等）
    - 提取章节内容（用于全文检索）
    - 提取封面图片
    - 计算页数和字数

依赖说明：
    - ebooklib: 用于EPUB解析（推荐）
    - 或使用标准库的zipfile和xml解析器

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import io
import re
import zipfile
from typing import Optional, List, Dict, Any, Tuple
from pathlib import Path
from xml.etree import ElementTree as ET

from parsers.base_parser import BaseParser, ParseResult


class EPUBParser(BaseParser):
    """
    EPUB格式电子书解析器
    
    优先使用ebooklib库进行解析，如果没有则使用标准库手动解析。
    
    EPUB文件结构：
    - mimetype: MIME类型标识
    - META-INF/container.xml: 容器信息，指向OPF文件
    - OEBPS/content.opf: 包文件，包含元数据、清单、书脊
    - OEBPS/toc.ncx: 目录文件（可选）
    
    属性:
        supported_formats: 支持的格式 ['.epub']
    """
    
    supported_formats = ['.epub']
    
    # EPUB命名空间
    NAMESPACES = {
        'opf': 'http://www.idpf.org/2007/opf',
        'dc': 'http://purl.org/dc/elements/1.1/',
        'dcterms': 'http://purl.org/dc/terms/',
        'ncx': 'http://www.daisy.org/z3986/2005/ncx/',
        'xhtml': 'http://www.w3.org/1999/xhtml',
    }
    
    def __init__(self):
        """初始化EPUB解析器"""
        super().__init__()
        self._has_ebooklib = self._check_ebooklib()
    
    def _check_ebooklib(self) -> bool:
        """
        检查ebooklib库是否可用
        
        返回:
            布尔值
        """
        try:
            import ebooklib
            from ebooklib import epub
            return True
        except ImportError:
            return False
    
    def _do_parse(self) -> ParseResult:
        """
        执行EPUB解析
        
        根据可用的库选择最佳解析策略。
        
        返回:
            ParseResult对象
        """
        # 优先使用ebooklib（如果已安装）
        if self._has_ebooklib:
            return self._parse_with_ebooklib()
        
        # 使用标准库手动解析
        return self._parse_with_standard_lib()
    
    def _parse_with_ebooklib(self) -> ParseResult:
        """
        使用ebooklib库解析EPUB（推荐）
        
        ebooklib提供了简洁的API来解析EPUB文件。
        
        返回:
            ParseResult对象
        """
        from ebooklib import epub
        
        result = ParseResult()
        result.file_format = '.epub'
        
        try:
            # 打开EPUB文件
            book = epub.read_epub(str(self.file_path))
            
            # ========== 1. 提取元数据 ==========
            # 书名
            titles = book.get_metadata('DC', 'title')
            if titles:
                result.title = self._clean_text(titles[0][0])
            
            # 作者
            creators = book.get_metadata('DC', 'creator')
            if creators:
                result.author = self._clean_text(creators[0][0])
                # 检查是否有角色信息（如 'aut' 表示作者）
                if len(creators[0]) > 1:
                    result.metadata['creator_role'] = creators[0][1]
            
            # 出版社
            publishers = book.get_metadata('DC', 'publisher')
            if publishers:
                result.publisher = self._clean_text(publishers[0][0])
            
            # 出版日期
            dates = book.get_metadata('DC', 'date')
            if dates:
                result.publish_date = self._clean_text(dates[0][0])
            
            # 语言
            languages = book.get_metadata('DC', 'language')
            if languages:
                result.language = self._clean_text(languages[0][0])
            
            # 描述/简介
            descriptions = book.get_metadata('DC', 'description')
            if descriptions:
                result.description = self._clean_text(descriptions[0][0])
            
            # ISBN
            identifiers = book.get_metadata('DC', 'identifier')
            for identifier in identifiers:
                id_text = identifier[0]
                # 检查是否包含ISBN
                if 'isbn' in id_text.lower() or len(re.findall(r'\d', id_text)) >= 10:
                    # 提取纯数字
                    isbn_match = re.search(r'[\d\-X]+', id_text, re.IGNORECASE)
                    if isbn_match:
                        result.isbn = isbn_match.group()
                        break
            
            # ========== 2. 提取所有可用元数据 ==========
            # 保存所有元数据到metadata字典
            all_metadata = {}
            for namespace in book.metadata:
                for key, values in book.metadata[namespace].items():
                    all_metadata[f"{namespace}:{key}"] = [v[0] for v in values]
            result.metadata = all_metadata
            
            # ========== 3. 提取文本内容（用于全文检索） ==========
            all_text = []
            
            # 遍历所有文档项
            for item in book.get_items():
                # 只处理HTML/XHTML文档
                if item.get_type() == ebooklib.ITEM_DOCUMENT:
                    try:
                        # 提取HTML中的文本
                        text = self._extract_text_from_html(item.get_content())
                        if text:
                            all_text.append(text)
                    except Exception:
                        continue
            
            result.raw_content = '\n\n'.join(all_text)
            
            # ========== 4. 统计信息 ==========
            # 字数统计
            if result.raw_content:
                chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', result.raw_content))
                english_words = len(re.findall(r'\b[a-zA-Z]+\b', result.raw_content))
                result.word_count = chinese_chars + english_words
            
            # 页数估算（基于字数，假设每页约500字）
            if result.word_count:
                result.page_count = max(1, result.word_count // 500)
            
            # ========== 5. 提取封面图片 ==========
            result.cover_image = self._extract_cover_with_ebooklib(book)
            
            # ========== 6. 如果元数据为空，尝试从内容中提取 ==========
            if not result.title or not result.author:
                if result.raw_content:
                    self._extract_metadata_from_content(result, result.raw_content)
            
            result.success = True
            
        except Exception as e:
            result.success = False
            result.error_message = f"ebooklib解析失败: {str(e)}"
        
        return result
    
    def _parse_with_standard_lib(self) -> ParseResult:
        """
        使用标准库手动解析EPUB
        
        当ebooklib不可用时使用此方法。
        手动解析EPUB的ZIP结构和XML文件。
        
        返回:
            ParseResult对象
        """
        result = ParseResult()
        result.file_format = '.epub'
        
        try:
            # 打开EPUB文件（ZIP格式）
            with zipfile.ZipFile(self.file_path, 'r') as zf:
                # ========== 1. 找到OPF文件路径 ==========
                opf_path = self._find_opf_path(zf)
                
                if not opf_path:
                    result.success = False
                    result.error_message = "无法找到EPUB的OPF文件"
                    return result
                
                # 解析OPF文件所在的目录
                opf_dir = Path(opf_path).parent
                
                # ========== 2. 解析OPF文件 ==========
                opf_content = zf.read(opf_path)
                opf_root = ET.fromstring(opf_content)
                
                # 提取元数据
                self._parse_opf_metadata(opf_root, result)
                
                # ========== 3. 提取文本内容 ==========
                all_text = self._extract_content_from_manifest(zf, opf_root, opf_dir)
                result.raw_content = all_text
                
                # ========== 4. 统计信息 ==========
                if result.raw_content:
                    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', result.raw_content))
                    english_words = len(re.findall(r'\b[a-zA-Z]+\b', result.raw_content))
                    result.word_count = chinese_chars + english_words
                    
                    if result.word_count:
                        result.page_count = max(1, result.word_count // 500)
                
                # ========== 5. 提取封面图片 ==========
                result.cover_image = self._extract_cover_standard(zf, opf_root, opf_dir)
                
                result.success = True
                
        except zipfile.BadZipFile:
            result.success = False
            result.error_message = "无效的EPUB文件（不是有效的ZIP文件）"
        except Exception as e:
            result.success = False
            result.error_message = f"EPUB解析失败: {str(e)}"
        
        return result
    
    def _find_opf_path(self, zf: zipfile.ZipFile) -> Optional[str]:
        """
        从container.xml中找到OPF文件路径
        
        参数:
            zf: ZIP文件对象
            
        返回:
            OPF文件路径，失败返回None
        """
        try:
            # 读取container.xml
            container_content = zf.read('META-INF/container.xml')
            container_root = ET.fromstring(container_content)
            
            # 查找rootfile元素
            for elem in container_root.iter():
                if 'rootfile' in elem.tag:
                    full_path = elem.get('full-path')
                    if full_path:
                        return full_path
        except Exception:
            pass
        
        # 如果container.xml不存在或解析失败，尝试直接查找.opf文件
        for name in zf.namelist():
            if name.endswith('.opf'):
                return name
        
        return None
    
    def _parse_opf_metadata(self, opf_root: ET.Element, result: ParseResult):
        """
        解析OPF文件中的元数据
        
        参数:
            opf_root: OPF文件的XML根元素
            result: ParseResult对象
        """
        # 查找metadata元素
        metadata = None
        for elem in opf_root.iter():
            if 'metadata' in elem.tag:
                metadata = elem
                break
        
        if metadata is None:
            return
        
        # 命名空间处理
        ns = self.NAMESPACES
        
        # 书名
        titles = metadata.findall('.//dc:title', ns)
        if titles:
            result.title = self._clean_text(titles[0].text or '')
        
        # 作者
        creators = metadata.findall('.//dc:creator', ns)
        if creators:
            result.author = self._clean_text(creators[0].text or '')
        
        # 出版社
        publishers = metadata.findall('.//dc:publisher', ns)
        if publishers:
            result.publisher = self._clean_text(publishers[0].text or '')
        
        # 日期
        dates = metadata.findall('.//dc:date', ns)
        if dates:
            result.publish_date = self._clean_text(dates[0].text or '')
        
        # 语言
        languages = metadata.findall('.//dc:language', ns)
        if languages:
            result.language = self._clean_text(languages[0].text or '')
        
        # 描述
        descriptions = metadata.findall('.//dc:description', ns)
        if descriptions:
            result.description = self._clean_text(descriptions[0].text or '')
        
        # 标识符（可能包含ISBN）
        identifiers = metadata.findall('.//dc:identifier', ns)
        for identifier in identifiers:
            id_text = identifier.text or ''
            if 'isbn' in id_text.lower() or len(re.findall(r'\d', id_text)) >= 10:
                isbn_match = re.search(r'[\d\-X]+', id_text, re.IGNORECASE)
                if isbn_match:
                    result.isbn = isbn_match.group()
                    break
        
        # 保存所有元数据
        all_metadata = {}
        for child in metadata:
            tag = child.tag
            # 提取标签名（去掉命名空间）
            if '}' in tag:
                tag = tag.split('}')[-1]
            text = child.text or ''
            if text:
                if tag in all_metadata:
                    all_metadata[tag].append(text)
                else:
                    all_metadata[tag] = [text]
        result.metadata = all_metadata
    
    def _extract_content_from_manifest(self, zf: zipfile.ZipFile, opf_root: ET.Element, 
                                        opf_dir: Path) -> str:
        """
        从书脊(spine)和清单(manifest)提取文本内容
        
        参数:
            zf: ZIP文件对象
            opf_root: OPF文件的XML根元素
            opf_dir: OPF文件所在目录
            
        返回:
            所有文本内容拼接的字符串
        """
        ns = self.NAMESPACES
        all_text = []
        
        # 1. 从书脊获取阅读顺序
        spine = None
        for elem in opf_root.iter():
            if 'spine' in elem.tag:
                spine = elem
                break
        
        if spine is None:
            return ''
        
        # 2. 构建manifest的id到href映射
        manifest_items = {}
        for elem in opf_root.iter():
            if 'item' in elem.tag and 'manifest' in elem.tag:
                item_id = elem.get('id')
                href = elem.get('href')
                if item_id and href:
                    manifest_items[item_id] = href
        
        # 3. 按书脊顺序读取内容
        for itemref in spine.findall('.//itemref'):
            idref = itemref.get('idref')
            if idref and idref in manifest_items:
                href = manifest_items[idref]
                # 构建完整路径
                file_path = str(opf_dir / href) if opf_dir != Path('.') else href
                
                # 标准化路径（处理..等）
                file_path = str(Path(file_path).as_posix())
                
                try:
                    if file_path in zf.namelist():
                        content = zf.read(file_path)
                        text = self._extract_text_from_html(content)
                        if text:
                            all_text.append(text)
                except Exception:
                    continue
        
        return '\n\n'.join(all_text)
    
    def _extract_text_from_html(self, html_content: bytes) -> str:
        """
        从HTML/XHTML中提取纯文本
        
        参数:
            html_content: HTML字节内容
            
        返回:
            纯文本字符串
        """
        try:
            # 尝试使用lxml（如果可用）
            try:
                from lxml import html as lhtml
                tree = lhtml.fromstring(html_content)
                text = tree.text_content()
                return self._clean_html_text(text)
            except ImportError:
                pass
            
            # 使用标准库的html.parser
            from html.parser import HTMLParser
            
            class TextExtractor(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self.text_parts = []
                    self.in_script = False
                    self.in_style = False
                
                def handle_starttag(self, tag, attrs):
                    if tag.lower() in ['script', 'style']:
                        if tag.lower() == 'script':
                            self.in_script = True
                        else:
                            self.in_style = True
                
                def handle_endtag(self, tag):
                    if tag.lower() == 'script':
                        self.in_script = False
                    elif tag.lower() == 'style':
                        self.in_style = False
                    elif tag.lower() in ['p', 'div', 'br', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
                        self.text_parts.append('\n')
                
                def handle_data(self, data):
                    if not self.in_script and not self.in_style:
                        self.text_parts.append(data)
                
                def get_text(self):
                    return ''.join(self.text_parts)
            
            # 解码HTML内容
            try:
                html_str = html_content.decode('utf-8')
            except UnicodeDecodeError:
                try:
                    html_str = html_content.decode('gbk')
                except UnicodeDecodeError:
                    html_str = html_content.decode('utf-8', errors='ignore')
            
            extractor = TextExtractor()
            extractor.feed(html_str)
            extractor.close()
            
            return self._clean_html_text(extractor.get_text())
            
        except Exception:
            return ''
    
    def _clean_html_text(self, text: str) -> str:
        """
        清理从HTML提取的文本
        
        参数:
            text: 原始文本
            
        返回:
            清理后的文本
        """
        if not text:
            return ''
        
        # 替换HTML实体
        import html
        text = html.unescape(text)
        
        # 替换多个空白为单个空格
        text = re.sub(r'[ \t]+', ' ', text)
        
        # 替换多个换行为少数几个
        text = re.sub(r'\n\s*\n', '\n\n', text)
        
        return text.strip()
    
    def _extract_cover_with_ebooklib(self, book) -> Optional[bytes]:
        """
        使用ebooklib提取封面图片
        
        参数:
            book: ebooklib的Book对象
            
        返回:
            封面图片的字节数据，失败返回None
        """
        from ebooklib import epub
        
        try:
            # 方法1: 检查元数据中的封面
            cover_items = book.get_metadata('OPF', 'cover')
            if cover_items:
                cover_id = cover_items[0][0]
                # 从manifest中查找
                cover_item = book.get_item_with_id(cover_id)
                if cover_item:
                    return cover_item.get_content()
            
            # 方法2: 查找名称包含cover的图片
            for item in book.get_items():
                if item.get_type() == ebooklib.ITEM_IMAGE:
                    file_name = item.get_name().lower()
                    if 'cover' in file_name:
                        return item.get_content()
            
            # 方法3: 返回第一张图片
            for item in book.get_items():
                if item.get_type() == ebooklib.ITEM_IMAGE:
                    return item.get_content()
        
        except Exception:
            pass
        
        return None
    
    def _extract_cover_standard(self, zf: zipfile.ZipFile, opf_root: ET.Element, 
                                  opf_dir: Path) -> Optional[bytes]:
        """
        使用标准库提取封面图片
        
        参数:
            zf: ZIP文件对象
            opf_root: OPF文件的XML根元素
            opf_dir: OPF文件所在目录
            
        返回:
            封面图片的字节数据，失败返回None
        """
        try:
            ns = self.NAMESPACES
            
            # 1. 检查元数据中的封面引用
            # 查找 <meta name="cover" content="cover-image-id" />
            for meta in opf_root.findall('.//opf:meta', ns):
                name = meta.get('name', '').lower()
                if name == 'cover':
                    cover_id = meta.get('content')
                    if cover_id:
                        # 在manifest中查找
                        for item in opf_root.findall('.//opf:item', ns):
                            if item.get('id') == cover_id:
                                href = item.get('href')
                                if href:
                                    file_path = str(opf_dir / href) if opf_dir != Path('.') else href
                                    file_path = str(Path(file_path).as_posix())
                                    if file_path in zf.namelist():
                                        return zf.read(file_path)
            
            # 2. 查找名称包含cover的图片文件
            for name in zf.namelist():
                name_lower = name.lower()
                if 'cover' in name_lower and name_lower.endswith(('.jpg', '.jpeg', '.png', '.gif')):
                    return zf.read(name)
            
            # 3. 返回第一个图片文件
            for name in zf.namelist():
                if name.lower().endswith(('.jpg', '.jpeg', '.png', '.gif')):
                    return zf.read(name)
        
        except Exception:
            pass
        
        return None
    
    def _extract_metadata_from_content(self, result: ParseResult, content: str):
        """
        从内容中提取元数据（备用方法）
        
        参数:
            result: ParseResult对象
            content: 文本内容
        """
        if not content:
            return
        
        preview = content[:5000]
        
        # 提取作者
        if not result.author:
            author_patterns = [
                r'作者[：:]\s*(.+)',
                r'著[：:]\s*(.+)',
                r'by\s+([A-Z][a-zA-Z\s]+)',
            ]
            
            for pattern in author_patterns:
                match = re.search(pattern, preview, re.IGNORECASE)
                if match:
                    author = match.group(1).strip()
                    if len(author) >= 2:
                        result.author = author
                        break
    
    def _clean_text(self, text: str) -> str:
        """
        清理文本
        
        参数:
            text: 原始文本
            
        返回:
            清理后的文本
        """
        if not text:
            return ''
        
        # 移除多余的空白
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
