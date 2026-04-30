#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
管理器模块初始化文件

功能说明：
    - 导出各功能管理器
    - 提供统一的管理接口

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from managers.base_manager import (
    BaseManager,
    PermissionError,
    DatabaseError,
    ValidationError,
    requires_user,
    requires_editor,
    requires_admin,
    requires_superadmin
)
from managers.book_manager import BookManager, ImportResult, ImportStatistics
from managers.category_manager import CategoryManager
from managers.tag_manager import TagManager
from managers.search_manager import SearchManager
from managers.reading_manager import ReadingManager
from managers.convert_manager import ConvertManager
from managers.collection_manager import CollectionManager
from managers.stats_manager import StatsManager
from managers.auth_manager import AuthManager, PermissionRequiredError

__all__ = [
    "BaseManager",
    "PermissionError",
    "DatabaseError",
    "ValidationError",
    "requires_user",
    "requires_editor",
    "requires_admin",
    "requires_superadmin",
    "BookManager",
    "ImportResult",
    "ImportStatistics",
    "CategoryManager",
    "TagManager",
    "SearchManager",
    "ReadingManager",
    "ConvertManager",
    "CollectionManager",
    "StatsManager",
    "AuthManager",
    "PermissionRequiredError"
]
