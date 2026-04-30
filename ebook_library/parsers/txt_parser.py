#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
TXT格式解析器模块

功能说明：
    - 解析纯文本电子书
    - 自动检测文件编码
    - 从内容提取元数据（书名、作者等）
    - 计算字数统计
    - 支持多种编码格式（UTF-8, GBK, GB2312等）

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import re
import os
from typing import Optional, List, Dict, Any
from pathlib import Path

from parsers.base_parser import BaseParser, ParseResult


class TXTParser(BaseParser):
    """
    纯文本格式电子书解析器
    
    支持多种编码格式，能够自动检测编码。
    从文本内容中提取元数据（书名、作者等）。
    
    属性:
        supported_formats: 支持的格式 ['.txt']
    """
    
    supported_formats = ['.txt']
    
    # 常见的中文编码格式（按优先级排序）
    COMMON_ENCODINGS = [
        'utf-8',
        'utf-8-sig',  # 带BOM的UTF-8
        'gbk',
        'gb2312',
        'gb18030',
        'big5',
        'cp936',  # Windows下的GBK
    ]
    
    def __init__(self):
        """初始化TXT解析器"""
        super().__init__()
        self._detected_encoding: Optional[str] = None
    
    def _do_parse(self) -> ParseResult:
        """
        执行TXT解析
        
        返回:
            ParseResult对象
        """
        result = ParseResult()
        result.file_format = '.txt'
        
        try:
            # ========== 1. 检测编码并读取内容 ==========
            content = self._read_with_encoding_detection()
            
            if content is None:
                result.success = False
                result.error_message = "无法读取文件内容，所有编码尝试均失败"
                return result
            
            result.raw_content = content
            
            # ========== 2. 统计信息 ==========
            # 字数统计
            result.word_count = self._count_words(content)
            
            # 行数（估算页数，假设每页30行）
            line_count = content.count('\n') + 1
            result.page_count = max(1, line_count // 30)
            
            # ========== 3. 从内容提取元数据 ==========
            self._extract_metadata_from_content(result, content)
            
            # ========== 4. 检测语言 ==========
            result.language = self._detect_language(content)
            
            result.success = True
            
        except Exception as e:
            result.success = False
            result.error_message = f"TXT解析失败: {str(e)}"
        
        return result
    
    def _read_with_encoding_detection(self) -> Optional[str]:
        """
        检测编码并读取文件内容
        
        尝试多种编码格式，直到找到能正确解码的编码。
        
        返回:
            解码后的文本内容，失败返回None
        """
        if not self.file_path:
            return None
        
        file_size = self.file_path.stat().st_size
        
        # 对于大文件，先读取一部分进行编码检测
        sample_size = min(file_size, 100000)  # 最多读取100KB
        
        with open(self.file_path, 'rb') as f:
            raw_data = f.read()
        
        # 尝试使用chardet/cchardet自动检测编码（如果已安装）
        detected_encoding = self._detect_encoding_with_lib(raw_data)
        
        if detected_encoding:
            try:
                content = raw_data.decode(detected_encoding)
                self._detected_encoding = detected_encoding
                return content
            except (UnicodeDecodeError, UnicodeError):
                pass
        
        # 如果自动检测失败，尝试常见编码
        for encoding in self.COMMON_ENCODINGS:
            try:
                content = raw_data.decode(encoding)
                self._detected_encoding = encoding
                return content
            except (UnicodeDecodeError, UnicodeError):
                continue
        
        # 最后尝试使用错误忽略模式
        try:
            content = raw_data.decode('utf-8', errors='ignore')
            self._detected_encoding = 'utf-8 (ignored errors)'
            return content
        except Exception:
            pass
        
        return None
    
    def _detect_encoding_with_lib(self, raw_data: bytes) -> Optional[str]:
        """
        使用第三方库检测编码
        
        尝试使用chardet或cchardet库进行编码检测。
        
        参数:
            raw_data: 原始字节数据
            
        返回:
            检测到的编码名称，失败返回None
        """
        # 尝试使用cchardet（更快）
        try:
            import cchardet as chardet
            result = chardet.detect(raw_data)
            if result and result.get('encoding'):
                return result['encoding']
        except ImportError:
            pass
        
        # 尝试使用chardet
        try:
            import chardet
            result = chardet.detect(raw_data)
            if result and result.get('encoding'):
                return result['encoding']
        except ImportError:
            pass
        
        return None
    
    def _count_words(self, content: str) -> int:
        """
        统计字数
        
        中文字符按字计数，英文按单词计数。
        
        参数:
            content: 文本内容
            
        返回:
            总字数
        """
        if not content:
            return 0
        
        # 中文字符数（包括中文标点）
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', content))
        
        # 英文单词数
        english_words = len(re.findall(r'\b[a-zA-Z]+\b', content))
        
        # 数字也可以算作文本元素
        numbers = len(re.findall(r'\b\d+\b', content))
        
        return chinese_chars + english_words + numbers
    
    def _extract_metadata_from_content(self, result: ParseResult, content: str):
        """
        从TXT内容中提取元数据
        
        分析文件开头的内容，尝试识别书名、作者等信息。
        
        参数:
            result: ParseResult对象
            content: 文本内容
        """
        if not content:
            return
        
        # 获取前10000个字符（通常包含书名、作者信息）
        preview = content[:10000]
        
        # 按行分割
        lines = preview.split('\n')
        lines = [line.strip() for line in lines if line.strip()]
        
        if not lines:
            return
        
        # ========== 提取书名 ==========
        if not result.title:
            # 策略1: 检查是否有明确的书名标记
            title_patterns = [
                r'书名[：:]\s*(.+)',
                r'书名：\s*(.+)',
                r'Title[：:]\s*(.+)',
            ]
            
            found = False
            for pattern in title_patterns:
                match = re.search(pattern, preview)
                if match:
                    result.title = match.group(1).strip()
                    found = True
                    break
            
            if not found:
                # 策略2: 第一行通常是书名
                # 但要排除太短的行（可能是分隔线）
                candidate_lines = []
                for line in lines[:10]:  # 看前10行
                    # 排除纯符号的分隔线
                    if re.match(r'^[=*\-_#\s]+$', line):
                        continue
                    # 排除太短的行
                    if len(line) >= 2:
                        candidate_lines.append(line)
                
                if candidate_lines:
                    # 选择前3行中最长的作为书名候选
                    # 通常书名会比较醒目
                    result.title = max(candidate_lines[:min(3, len(candidate_lines))], key=len)
        
        # ========== 提取作者 ==========
        if not result.author:
            # 策略1: 明确的作者标记
            author_patterns = [
                r'作者[：:]\s*(.+)',
                r'作者：\s*(.+)',
                r'著[：:]\s*(.+)',
                r'著者[：:]\s*(.+)',
                r'编著[：:]\s*(.+)',
                r'Author[：:]\s*(.+)',
                r'by\s+([A-Z][a-zA-Z\s]+)',  # 英文: by Author Name
            ]
            
            found = False
            for pattern in author_patterns:
                match = re.search(pattern, preview, re.IGNORECASE)
                if match:
                    author = match.group(1).strip()
                    if len(author) >= 2:
                        result.author = author
                        found = True
                        break
            
            if not found:
                # 策略2: 查找包含"著"、"编"等关键词的行
                for line in lines[:20]:
                    # 模式: "XXX 著" 或 "XXX著"
                    match = re.search(r'^(.+?)\s*[著编译]$', line)
                    if match:
                        author = match.group(1).strip()
                        if len(author) >= 2 and len(author) <= 10:  # 作者名通常不会太长
                            result.author = author
                            break
                    
                    # 模式: "作者：XXX" 或 "著：XXX"（中文冒号）
                    match = re.search(r'作者[：:]\s*(.+)', line)
                    if match:
                        result.author = match.group(1).strip()
                        break
        
        # ========== 提取其他元数据 ==========
        # 出版社
        if not result.publisher:
            publisher_patterns = [
                r'出版社[：:]\s*(.+)',
                r'出版[：:]\s*(.+)',
                r'发行[：:]\s*(.+)',
            ]
            
            for pattern in publisher_patterns:
                match = re.search(pattern, preview)
                if match:
                    publisher = match.group(1).strip()
                    if len(publisher) >= 2:
                        result.publisher = publisher
                        break
        
        # 出版日期
        if not result.publish_date:
            # 匹配日期格式: 2020年1月 或 2020-01 或 2020/01
            date_patterns = [
                r'(\d{4})年(\d{1,2})月',
                r'(\d{4})-(\d{1,2})',
                r'(\d{4})/(\d{1,2})',
            ]
            
            for pattern in date_patterns:
                match = re.search(pattern, preview)
                if match:
                    year = match.group(1)
                    month = match.group(2).zfill(2)
                    result.publish_date = f"{year}-{month}"
                    break
        
        # 语言
        if not result.language:
            result.language = self._detect_language(content)
        
        # 保存检测到的编码到元数据
        if self._detected_encoding:
            result.metadata['encoding'] = self._detected_encoding
    
    def _detect_language(self, content: str) -> str:
        """
        检测文本语言
        
        简单的语言检测：根据字符范围判断。
        
        参数:
            content: 文本内容
            
        返回:
            语言代码，如 'zh-CN', 'en'
        """
        if not content:
            return 'unknown'
        
        # 统计中文字符
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', content))
        
        # 统计英文字符
        english_chars = len(re.findall(r'[a-zA-Z]', content))
        
        total = chinese_chars + english_chars
        
        if total == 0:
            return 'unknown'
        
        # 如果中文字符占比超过30%，认为是中文
        if chinese_chars / total > 0.3:
            return 'zh-CN'
        
        # 否则认为是英文
        return 'en'
    
    def _clean_text(self, text: str) -> str:
        """
        清理文本，移除多余的空白
        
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
