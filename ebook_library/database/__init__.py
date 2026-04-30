#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
数据库模块初始化文件

功能说明：
    - 初始化数据库连接
    - 导出核心数据库类
    - 提供数据库初始化函数

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from database.session import get_session, init_db
from database.models import (
    Base,
    User,
    Book,
    Category,
    Tag,
    ReadingProgress,
    BookTag,
    BookCollection,
    BookArchive
)

__all__ = [
    "get_session",
    "init_db",
    "Base",
    "User",
    "Book",
    "Category",
    "Tag",
    "ReadingProgress",
    "BookTag",
    "BookCollection",
    "BookArchive"
]
