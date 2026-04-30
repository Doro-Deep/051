#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
电子书解析器模块初始化文件

功能说明：
    - 导出各格式解析器
    - 提供解析器工厂函数
    - 统一解析接口

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from parsers.base_parser import BaseParser, ParseResult
from parsers.pdf_parser import PDFParser
from parsers.txt_parser import TXTParser
from parsers.epub_parser import EPUBParser
from parsers.parser_factory import ParserFactory, get_parser, parse_book

__all__ = [
    "BaseParser",
    "ParseResult",
    "PDFParser",
    "TXTParser",
    "EPUBParser",
    "ParserFactory",
    "get_parser",
    "parse_book"
]
