#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
解析器工厂模块

功能说明：
    - 根据文件格式选择合适的解析器
    - 提供统一的解析接口
    - 管理解析器注册表

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from pathlib import Path
from typing import Dict, Type, Optional, List

from parsers.base_parser import BaseParser, ParseResult
from parsers.pdf_parser import PDFParser
from parsers.txt_parser import TXTParser
from parsers.epub_parser import EPUBParser


class ParserFactory:
    """
    解析器工厂类
    
    负责管理解析器注册表，并根据文件格式返回合适的解析器。
    
    属性:
        _parsers: 解析器注册表，格式为 {'.pdf': PDFParser, ...}
    """
    
    def __init__(self):
        """初始化解析器工厂"""
        self._parsers: Dict[str, Type[BaseParser]] = {}
        
        # 注册默认解析器
        self._register_default_parsers()
    
    def _register_default_parsers(self):
        """
        注册默认支持的解析器
        
        注册PDF、TXT、EPUB三种格式的解析器。
        """
        self.register_parser(PDFParser)
        self.register_parser(TXTParser)
        self.register_parser(EPUBParser)
    
    def register_parser(self, parser_class: Type[BaseParser]):
        """
        注册一个解析器类
        
        将解析器类与其支持的格式关联起来。
        
        参数:
            parser_class: 解析器类（必须继承自BaseParser）
        """
        if not hasattr(parser_class, 'supported_formats'):
            raise ValueError(f"解析器类 {parser_class.__name__} 未定义 supported_formats 属性")
        
        for fmt in parser_class.supported_formats:
            # 标准化格式（小写，带点）
            normalized_fmt = fmt.lower()
            if not normalized_fmt.startswith('.'):
                normalized_fmt = '.' + normalized_fmt
            
            self._parsers[normalized_fmt] = parser_class
    
    def unregister_parser(self, file_format: str):
        """
        注销一个格式的解析器
        
        参数:
            file_format: 文件格式（如 '.pdf'）
        """
        normalized_fmt = file_format.lower()
        if not normalized_fmt.startswith('.'):
            normalized_fmt = '.' + normalized_fmt
        
        if normalized_fmt in self._parsers:
            del self._parsers[normalized_fmt]
    
    def get_parser(self, file_path: str) -> Optional[BaseParser]:
        """
        根据文件路径获取合适的解析器实例
        
        参数:
            file_path: 文件路径
            
        返回:
            解析器实例，如果格式不支持则返回None
        """
        file_format = self._get_file_format(file_path)
        
        if file_format not in self._parsers:
            return None
        
        parser_class = self._parsers[file_format]
        return parser_class()
    
    def get_parser_class(self, file_format: str) -> Optional[Type[BaseParser]]:
        """
        根据文件格式获取解析器类
        
        参数:
            file_format: 文件格式（如 '.pdf'）
            
        返回:
            解析器类，如果格式不支持则返回None
        """
        normalized_fmt = file_format.lower()
        if not normalized_fmt.startswith('.'):
            normalized_fmt = '.' + normalized_fmt
        
        return self._parsers.get(normalized_fmt)
    
    def parse(self, file_path: str) -> ParseResult:
        """
        解析指定文件
        
        根据文件格式自动选择合适的解析器进行解析。
        
        参数:
            file_path: 要解析的文件路径
            
        返回:
            ParseResult对象，包含解析结果
        """
        # 获取解析器
        parser = self.get_parser(file_path)
        
        if parser is None:
            file_format = self._get_file_format(file_path)
            return ParseResult(
                success=False,
                error_message=f"不支持的文件格式: {file_format}。"
                             f"支持的格式: {', '.join(self.get_supported_formats())}",
                file_format=file_format
            )
        
        # 执行解析
        return parser.parse(file_path)
    
    def is_supported(self, file_path: str) -> bool:
        """
        检查文件格式是否支持
        
        参数:
            file_path: 文件路径
            
        返回:
            布尔值，表示是否支持该格式
        """
        file_format = self._get_file_format(file_path)
        return file_format in self._parsers
    
    def get_supported_formats(self) -> List[str]:
        """
        获取所有支持的文件格式列表
        
        返回:
            支持的格式列表，如 ['.pdf', '.txt', '.epub']
        """
        return sorted(self._parsers.keys())
    
    def get_supported_formats_with_descriptions(self) -> Dict[str, str]:
        """
        获取所有支持的文件格式及其描述
        
        返回:
            字典，键为格式，值为描述，如 {'.pdf': 'PDF文档', ...}
        """
        from config import config
        return config.SUPPORTED_FORMATS
    
    def _get_file_format(self, file_path: str) -> str:
        """
        从文件路径获取标准化的文件格式
        
        参数:
            file_path: 文件路径
            
        返回:
            标准化的文件格式（小写，带点），如 '.pdf'
        """
        path = Path(file_path)
        file_format = path.suffix.lower()
        
        # 如果没有后缀，返回空字符串
        if not file_format:
            return ''
        
        return file_format
    
    def get_all_registered_parsers(self) -> Dict[str, Type[BaseParser]]:
        """
        获取所有已注册的解析器
        
        返回:
            字典，键为格式，值为解析器类
        """
        return self._parsers.copy()


# 全局解析器工厂实例
_factory = ParserFactory()


def get_parser(file_path: str) -> Optional[BaseParser]:
    """
    便捷函数：根据文件路径获取解析器
    
    参数:
        file_path: 文件路径
        
    返回:
        解析器实例
    """
    return _factory.get_parser(file_path)


def parse_book(file_path: str) -> ParseResult:
    """
    便捷函数：解析电子书文件
    
    参数:
        file_path: 文件路径
        
    返回:
        ParseResult对象
    """
    return _factory.parse(file_path)


def is_supported_format(file_path: str) -> bool:
    """
    便捷函数：检查文件格式是否支持
    
    参数:
        file_path: 文件路径
        
    返回:
        布尔值
    """
    return _factory.is_supported(file_path)


def get_supported_formats() -> List[str]:
    """
    便捷函数：获取支持的格式列表
    
    返回:
        格式列表
    """
    return _factory.get_supported_formats()


def register_parser(parser_class: Type[BaseParser]):
    """
    便捷函数：注册自定义解析器
    
    参数:
        parser_class: 解析器类
    """
    _factory.register_parser(parser_class)
