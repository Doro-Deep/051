#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
基础解析器模块

功能说明：
    - 定义解析器基类接口
    - 定义解析结果数据结构
    - 提供通用工具方法

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import os
import re
import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from pathlib import Path
from datetime import datetime


@dataclass
class ParseResult:
    """
    解析结果数据类 - 存储电子书解析后的元数据
    
    所有解析器都应该返回此数据结构的实例，确保数据格式统一。
    
    属性:
        title: 书名
        author: 作者
        publisher: 出版社
        publish_date: 出版日期
        isbn: ISBN号
        description: 书籍描述/简介
        language: 语言
        page_count: 页数
        word_count: 字数
        cover_image: 封面图片数据（bytes）或路径
        raw_content: 原始文本内容（用于全文检索）
        file_format: 文件格式
        file_size: 文件大小（字节）
        file_hash: 文件哈希值（用于去重）
        metadata: 额外的元数据字典
        success: 解析是否成功
        error_message: 错误信息（如果解析失败）
    """
    # 核心元数据
    title: Optional[str] = None
    author: Optional[str] = None
    publisher: Optional[str] = None
    publish_date: Optional[str] = None
    isbn: Optional[str] = None
    description: Optional[str] = None
    language: Optional[str] = None
    
    # 统计信息
    page_count: Optional[int] = None
    word_count: Optional[int] = None
    
    # 媒体内容
    cover_image: Optional[bytes] = None
    raw_content: Optional[str] = None
    
    # 文件信息
    file_format: Optional[str] = None
    file_size: Optional[int] = None
    file_hash: Optional[str] = None
    
    # 扩展元数据
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # 解析状态
    success: bool = True
    error_message: Optional[str] = None


class BaseParser(ABC):
    """
    电子书解析器基类 - 所有格式解析器的抽象基类
    
    定义了解析器的统一接口，所有具体解析器都必须继承此类并实现抽象方法。
    
    属性:
        supported_formats: 支持的文件格式列表（如 ['.pdf', '.PDF']）
        file_path: 当前解析的文件路径
    """
    
    # 子类需要定义支持的格式
    supported_formats: List[str] = []
    
    def __init__(self):
        """初始化解析器"""
        self.file_path: Optional[Path] = None
        self._file_info: Dict[str, Any] = {}
    
    def parse(self, file_path: str) -> ParseResult:
        """
        解析电子书文件（入口方法）
        
        此方法执行完整的解析流程：
        1. 验证文件
        2. 提取文件基本信息
        3. 调用具体解析逻辑（由子类实现）
        4. 完善缺失的元数据（从文件名推断）
        5. 计算文件哈希
        
        参数:
            file_path: 电子书文件的完整路径
            
        返回:
            ParseResult对象，包含解析后的所有元数据
        """
        self.file_path = Path(file_path)
        
        try:
            # 步骤1: 验证文件是否存在和可读
            self._validate_file()
            
            # 步骤2: 提取文件基本信息
            self._extract_file_info()
            
            # 步骤3: 调用具体解析逻辑（子类实现）
            result = self._do_parse()
            
            # 步骤4: 如果解析结果缺少关键信息，尝试从文件名推断
            if not result.title or not result.author:
                self._infer_metadata_from_filename(result)
            
            # 步骤5: 计算文件哈希（用于去重）
            result.file_hash = self._calculate_file_hash()
            
            # 补充文件基本信息
            result.file_size = self._file_info.get('size')
            result.file_format = self._file_info.get('format')
            
            return result
            
        except Exception as e:
            # 解析失败，返回错误结果
            return ParseResult(
                success=False,
                error_message=f"解析文件 {file_path} 时出错: {str(e)}",
                file_format=self._get_file_format()
            )
    
    @abstractmethod
    def _do_parse(self) -> ParseResult:
        """
        具体解析逻辑（抽象方法，必须由子类实现）
        
        子类需要实现此方法，完成对特定格式电子书的解析。
        
        返回:
            ParseResult对象
        """
        pass
    
    def _validate_file(self):
        """
        验证文件有效性
        
        检查文件是否存在、是否为文件、是否可读、格式是否支持。
        
        抛出:
            ValueError: 文件无效时抛出
        """
        if not self.file_path.exists():
            raise ValueError(f"文件不存在: {self.file_path}")
        
        if not self.file_path.is_file():
            raise ValueError(f"路径不是文件: {self.file_path}")
        
        # 检查文件格式是否支持
        file_format = self._get_file_format()
        if file_format and not self._is_format_supported(file_format):
            raise ValueError(
                f"不支持的文件格式: {file_format}。"
                f"支持的格式: {', '.join(self.supported_formats)}"
            )
    
    def _extract_file_info(self):
        """
        提取文件基本信息
        
        包括：文件大小、修改时间、格式等
        """
        stat = self.file_path.stat()
        self._file_info = {
            'size': stat.st_size,
            'modified_time': datetime.fromtimestamp(stat.st_mtime),
            'created_time': datetime.fromtimestamp(stat.st_ctime),
            'format': self._get_file_format()
        }
    
    def _get_file_format(self) -> str:
        """
        获取文件格式（扩展名）
        
        返回:
            小写的文件扩展名，如 '.pdf'
        """
        if self.file_path:
            return self.file_path.suffix.lower()
        return ''
    
    def _is_format_supported(self, format_str: str) -> bool:
        """
        检查格式是否被此解析器支持
        
        参数:
            format_str: 文件格式（如 '.pdf'）
            
        返回:
            布尔值，表示是否支持
        """
        return format_str.lower() in [f.lower() for f in self.supported_formats]
    
    def _calculate_file_hash(self, algorithm: str = 'sha256') -> str:
        """
        计算文件哈希值
        
        用于文件去重和完整性校验。
        
        参数:
            algorithm: 哈希算法，支持 'md5', 'sha1', 'sha256'
            
        返回:
            十六进制哈希字符串
        """
        if not self.file_path:
            return ''
        
        hash_obj = hashlib.new(algorithm)
        
        # 分块读取大文件，避免内存溢出
        with open(self.file_path, 'rb') as f:
            while chunk := f.read(8192):
                hash_obj.update(chunk)
        
        return hash_obj.hexdigest()
    
    def _infer_metadata_from_filename(self, result: ParseResult):
        """
        从文件名推断元数据（书名、作者等）
        
        当电子书本身不包含元数据时，尝试从文件名解析。
        支持的文件名格式示例：
        - "书名 - 作者.pdf"
        - "书名.epub"
        - "[作者]书名.txt"
        - "书名（作者）.pdf"
        
        参数:
            result: ParseResult对象，将修改此对象的属性
        """
        if not self.file_path:
            return
        
        # 获取不带扩展名的文件名
        filename = self.file_path.stem.strip()
        
        # 如果还没有书名，使用文件名作为默认书名
        if not result.title:
            result.title = filename
        
        # 尝试从文件名中提取作者信息
        # 模式1: "书名 - 作者" 或 "书名--作者"
        match = re.search(r'(.+?)\s*[-–—]\s*(.+)', filename)
        if match and not result.author:
            result.title = match.group(1).strip()
            result.author = match.group(2).strip()
            return
        
        # 模式2: "[作者]书名" 或 "【作者】书名"
        match = re.search(r'^[\[【](.+?)[\]】](.+)', filename)
        if match and not result.author:
            result.author = match.group(1).strip()
            result.title = match.group(2).strip()
            return
        
        # 模式3: "书名（作者）" 或 "书名(作者)"
        match = re.search(r'(.+?)[（(](.+?)[）)]$', filename)
        if match and not result.author:
            result.title = match.group(1).strip()
            result.author = match.group(2).strip()
            return
        
        # 模式4: 常见的作者关键词（如 "著"、"编" 等）
        # 例如: "张三著 - 书名" 或 "书名 - 李四编著"
        author_keywords = ['著', '编', '译', '主编', '编著', '作者', 'Author']
        for keyword in author_keywords:
            # 检查 "作者名+关键词" 的模式
            pattern = rf'(.+?){keyword}'
            match = re.search(pattern, filename)
            if match:
                potential_author = match.group(1).strip()
                # 确保作者名不是太短（避免误匹配）
                if len(potential_author) >= 2 and not result.author:
                    result.author = potential_author
                    # 从书名中移除作者部分
                    result.title = re.sub(pattern, '', result.title or '').strip()
                    break
    
    def _extract_keywords(self, text: str, max_keywords: int = 10) -> List[str]:
        """
        从文本中提取关键词（简单实现）
        
        参数:
            text: 输入文本
            max_keywords: 最大关键词数量
            
        返回:
            关键词列表
        """
        if not text:
            return []
        
        # 简单实现：按词频统计（中文需要分词，这里只做简单处理）
        # 实际项目中可以使用 jieba 等中文分词库
        
        # 移除常见标点符号
        text = re.sub(r'[^\w\s]', ' ', text)
        
        # 按空格分割
        words = text.split()
        
        # 过滤掉太短的词
        words = [w for w in words if len(w) >= 2]
        
        # 统计词频
        from collections import Counter
        word_counts = Counter(words)
        
        # 返回频率最高的词
        return [word for word, _ in word_counts.most_common(max_keywords)]
    
    @classmethod
    def supports(cls, file_format: str) -> bool:
        """
        检查此解析器是否支持指定格式
        
        参数:
            file_format: 文件格式（如 '.pdf'）
            
        返回:
            布尔值
        """
        return file_format.lower() in [f.lower() for f in cls.supported_formats]
