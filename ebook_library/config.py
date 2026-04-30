#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
配置文件模块 - 存储系统全局配置参数

功能说明：
    - 定义数据库连接配置
    - 定义文件存储路径配置
    - 定义用户权限级别配置
    - 定义系统运行参数配置

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import os
from pathlib import Path


class Config:
    """
    系统配置类 - 存储所有全局配置参数
    
    配置项说明：
    - 基础路径：项目根目录、数据目录、数据库目录
    - 数据库配置：SQLAlchemy连接字符串
    - 文件存储：电子书存储路径、索引存储路径
    - 权限配置：用户权限级别定义
    - 系统参数：批量导入限制、缓存设置等
    """
    
    # ========== 基础路径配置 ==========
    # 项目根目录
    PROJECT_ROOT = Path(__file__).resolve().parent
    
    # 数据存储目录
    DATA_DIR = PROJECT_ROOT / "data"
    
    # 数据库存储目录
    DB_DIR = DATA_DIR / "db"
    
    # 电子书存储目录
    BOOKS_DIR = DATA_DIR / "books"
    
    # 全文检索索引目录
    INDEX_DIR = DATA_DIR / "index"
    
    # 临时文件目录（用于格式转换等）
    TEMP_DIR = DATA_DIR / "temp"
    
    # 导出文件目录
    EXPORT_DIR = DATA_DIR / "export"
    
    # ========== 数据库配置 ==========
    # SQLite数据库文件路径
    DB_FILE = DB_DIR / "ebook_library.db"
    
    # SQLAlchemy连接字符串
    DATABASE_URL = f"sqlite:///{DB_FILE}"
    
    # 数据库连接池配置
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = False  # 是否打印SQL语句，调试时可设为True
    
    # ========== 用户权限级别配置 ==========
    # 权限级别定义（数值越大权限越高）
    PERMISSION_LEVELS = {
        "GUEST": 0,        # 访客：仅可查看公开书籍
        "USER": 10,        # 普通用户：可管理自己的书籍、记录阅读进度
        "EDITOR": 20,      # 编辑：可管理所有书籍、分类、标签
        "ADMIN": 30,       # 管理员：可管理用户、系统配置
        "SUPERADMIN": 99   # 超级管理员：拥有所有权限
    }
    
    # 权限级别名称映射
    PERMISSION_NAMES = {
        0: "访客",
        10: "普通用户",
        20: "编辑",
        30: "管理员",
        99: "超级管理员"
    }
    
    # ========== 文件导入配置 ==========
    # 支持的电子书格式
    SUPPORTED_FORMATS = {
        ".pdf": "PDF文档",
        ".txt": "纯文本",
        ".epub": "EPUB电子书"
    }
    
    # 单次批量导入最大文件数
    MAX_BATCH_IMPORT = 100
    
    # 单个文件最大大小（MB）
    MAX_FILE_SIZE_MB = 500
    
    # ========== 全文检索配置 ==========
    # 检索结果分页大小
    SEARCH_PAGE_SIZE = 20
    
    # 检索高亮上下文长度
    HIGHLIGHT_CONTEXT = 50
    
    # ========== 分页配置 ==========
    # 默认分页大小
    DEFAULT_PAGE_SIZE = 10
    
    # 书籍列表分页大小
    BOOK_LIST_PAGE_SIZE = 10
    
    # 分类列表分页大小
    CATEGORY_LIST_PAGE_SIZE = 20
    
    # 标签列表分页大小
    TAG_LIST_PAGE_SIZE = 20
    
    # 用户列表分页大小
    USER_LIST_PAGE_SIZE = 20
    
    # 阅读历史分页大小
    READING_HISTORY_PAGE_SIZE = 10
    
    # 收藏列表分页大小
    FAVORITE_LIST_PAGE_SIZE = 20
    
    # 归档列表分页大小
    ARCHIVE_LIST_PAGE_SIZE = 20
    
    # ========== 显示配置 ==========
    # 热门标签显示数量
    POPULAR_TAGS_LIMIT = 10
    
    # 最近阅读显示数量
    RECENT_READING_LIMIT = 10
    
    # 最近导入书籍显示数量
    RECENT_BOOKS_LIMIT = 10
    
    # 导入趋势统计天数
    IMPORT_TREND_DAYS = 7
    
    # 标签云最大数量
    TAG_CLOUD_MAX_COUNT = 50
    
    # ========== 导入配置 ==========
    # 导入时是否自动复制文件
    AUTO_COPY_FILE_ON_IMPORT = True
    
    # 导入时是否自动跳过重复
    AUTO_SKIP_DUPLICATE = True
    
    # 导入时是否自动创建分类
    AUTO_CREATE_CATEGORY = False
    
    # ========== 密码配置 ==========
    # 密码最小长度
    PASSWORD_MIN_LENGTH = 6
    
    # 密码是否需要包含字母
    PASSWORD_REQUIRE_LETTER = False
    
    # 密码是否需要包含数字
    PASSWORD_REQUIRE_DIGIT = False
    
    # ========== 日志配置 ==========
    # 日志级别
    LOG_LEVEL = "INFO"
    
    # 是否启用数据库操作日志
    LOG_DB_OPERATIONS = True
    
    # 是否记录错误详情
    LOG_ERROR_DETAILS = True
    
    # ========== 阅读进度配置 ==========
    # 自动保存阅读进度的间隔（秒）
    AUTO_SAVE_INTERVAL = 30
    
    # 阅读历史记录保留天数（0表示永久保留）
    READING_HISTORY_DAYS = 365
    
    # ========== 格式转换配置 ==========
    # 支持的输出格式
    CONVERT_OUTPUT_FORMATS = ["pdf", "txt", "epub", "mobi"]
    
    # 转换超时时间（秒）
    CONVERT_TIMEOUT = 300
    
    # ========== 缓存配置 ==========
    # 是否启用缓存
    CACHE_ENABLED = True
    
    # 缓存过期时间（秒）
    CACHE_TTL = 3600
    
    # ========== 默认管理员账户 ==========
    DEFAULT_ADMIN = {
        "username": "admin",
        "password": "admin123",  # 首次登录后请修改密码
        "email": "admin@example.com",
        "permission_level": 99  # 超级管理员
    }
    
    # ========== 系统参数 ==========
    # 系统名称
    SYSTEM_NAME = "个人电子书库管理系统"
    
    # 系统版本
    SYSTEM_VERSION = "1.0.0"
    
    # 编码设置
    DEFAULT_ENCODING = "utf-8"
    
    # 日期时间格式
    DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
    
    # 日期格式
    DATE_FORMAT = "%Y-%m-%d"
    
    @classmethod
    def ensure_directories(cls):
        """
        确保所有必要的目录存在
        
        该方法会在系统启动时调用，自动创建所有配置中定义的目录。
        如果目录已存在，则不执行任何操作。
        """
        directories = [
            cls.DATA_DIR,
            cls.DB_DIR,
            cls.BOOKS_DIR,
            cls.INDEX_DIR,
            cls.TEMP_DIR,
            cls.EXPORT_DIR
        ]
        
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
    
    @classmethod
    def get_permission_name(cls, level):
        """
        根据权限级别获取权限名称
        
        参数:
            level: 权限级别数值
            
        返回:
            对应的权限名称字符串
        """
        return cls.PERMISSION_NAMES.get(level, "未知权限")
    
    @classmethod
    def is_supported_format(cls, file_extension):
        """
        检查文件格式是否被支持
        
        参数:
            file_extension: 文件扩展名（带点，如.pdf）
            
        返回:
            布尔值，表示是否支持该格式
        """
        return file_extension.lower() in cls.SUPPORTED_FORMATS


# 单例配置实例
config = Config()
