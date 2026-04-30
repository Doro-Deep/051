#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
数据库模型定义模块

功能说明：
    - 定义所有数据库表模型
    - 实现用户权限管理
    - 定义书籍、分类、标签等核心实体
    - 实现关联表和关系映射

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, Table, Float, Numeric
from sqlalchemy.orm import relationship, DeclarativeBase
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    """
    基础模型类 - 所有数据模型的父类
    
    提供通用的字段和方法：
    - id: 主键
    - created_at: 创建时间
    - updated_at: 更新时间
    """
    pass


# ========== 关联表定义 ==========

# 书籍-标签关联表（多对多关系）
book_tag = Table(
    'book_tag',
    Base.metadata,
    Column('book_id', Integer, ForeignKey('books.id'), primary_key=True),
    Column('tag_id', Integer, ForeignKey('tags.id'), primary_key=True),
    Column('created_at', DateTime, default=datetime.now, comment='关联创建时间')
)

# 书籍-收藏关联表（多对多关系，用户收藏书籍）
book_collection = Table(
    'book_collection',
    Base.metadata,
    Column('user_id', Integer, ForeignKey('users.id'), primary_key=True),
    Column('book_id', Integer, ForeignKey('books.id'), primary_key=True),
    Column('created_at', DateTime, default=datetime.now, comment='收藏时间')
)


# ========== 核心模型定义 ==========

class User(Base):
    """
    用户模型 - 存储系统用户信息
    
    属性:
        id: 用户ID（主键）
        username: 用户名（唯一）
        password_hash: 密码哈希值
        email: 邮箱
        nickname: 昵称
        avatar: 头像路径
        permission_level: 权限级别
        is_active: 是否激活
        created_at: 创建时间
        updated_at: 更新时间
        last_login: 最后登录时间
    """
    __tablename__ = 'users'
    __table_args__ = {'comment': '用户表'}
    
    id = Column(Integer, primary_key=True, autoincrement=True, comment='用户ID')
    username = Column(String(50), unique=True, nullable=False, index=True, comment='用户名')
    password_hash = Column(String(255), nullable=False, comment='密码哈希')
    email = Column(String(100), unique=True, nullable=True, comment='邮箱')
    nickname = Column(String(50), nullable=True, comment='昵称')
    avatar = Column(String(255), nullable=True, comment='头像路径')
    permission_level = Column(Integer, default=10, nullable=False, comment='权限级别')
    is_active = Column(Boolean, default=True, comment='是否激活')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    last_login = Column(DateTime, nullable=True, comment='最后登录时间')
    
    # 关系定义
    reading_progresses = relationship('ReadingProgress', back_populates='user', cascade='all, delete-orphan')
    archives = relationship('BookArchive', back_populates='user', cascade='all, delete-orphan')
    
    # 多对多关系：用户收藏的书籍
    collected_books = relationship(
        'Book',
        secondary=book_collection,
        back_populates='collected_by_users'
    )
    
    def set_password(self, password):
        """
        设置密码（生成哈希值）
        
        参数:
            password: 明文密码
        """
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        """
        验证密码
        
        参数:
            password: 明文密码
            
        返回:
            布尔值，表示密码是否正确
        """
        return check_password_hash(self.password_hash, password)
    
    def has_permission(self, required_level):
        """
        检查用户是否拥有指定权限
        
        参数:
            required_level: 需要的权限级别
            
        返回:
            布尔值，表示是否拥有足够权限
        """
        return self.permission_level >= required_level
    
    def is_admin(self):
        """
        检查是否为管理员（权限级别>=30）
        
        返回:
            布尔值
        """
        return self.permission_level >= 30
    
    def is_superadmin(self):
        """
        检查是否为超级管理员
        
        返回:
            布尔值
        """
        return self.permission_level >= 99


class Category(Base):
    """
    分类模型 - 书籍分类管理
    
    支持层级分类结构（父子关系）
    
    属性:
        id: 分类ID
        name: 分类名称
        description: 分类描述
        parent_id: 父分类ID（支持层级结构）
        sort_order: 排序顺序
        is_visible: 是否可见
        created_at: 创建时间
        updated_at: 更新时间
    """
    __tablename__ = 'categories'
    __table_args__ = {'comment': '分类表'}
    
    id = Column(Integer, primary_key=True, autoincrement=True, comment='分类ID')
    name = Column(String(50), nullable=False, index=True, comment='分类名称')
    description = Column(Text, nullable=True, comment='分类描述')
    parent_id = Column(Integer, ForeignKey('categories.id'), nullable=True, comment='父分类ID')
    sort_order = Column(Integer, default=0, comment='排序顺序')
    is_visible = Column(Boolean, default=True, comment='是否可见')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
    # 关系定义
    books = relationship('Book', back_populates='category')
    
    # 自关联：父子分类
    parent = relationship('Category', remote_side=[id], backref='children')


class Tag(Base):
    """
    标签模型 - 书籍标签管理
    
    标签用于更灵活的书籍分类，支持多对多关系
    
    属性:
        id: 标签ID
        name: 标签名称（唯一）
        color: 标签颜色（用于UI显示）
        description: 标签描述
        use_count: 使用次数
        created_at: 创建时间
        updated_at: 更新时间
    """
    __tablename__ = 'tags'
    __table_args__ = {'comment': '标签表'}
    
    id = Column(Integer, primary_key=True, autoincrement=True, comment='标签ID')
    name = Column(String(50), unique=True, nullable=False, index=True, comment='标签名称')
    color = Column(String(20), default='#3498db', comment='标签颜色')
    description = Column(Text, nullable=True, comment='标签描述')
    use_count = Column(Integer, default=0, comment='使用次数')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
    # 多对多关系：标签关联的书籍
    books = relationship(
        'Book',
        secondary=book_tag,
        back_populates='tags'
    )


class Book(Base):
    """
    书籍模型 - 核心数据实体
    
    存储书籍的基本信息、文件信息、元数据等
    
    属性:
        id: 书籍ID
        title: 书名
        author: 作者
        publisher: 出版社
        publish_date: 出版日期
        isbn: ISBN号
        description: 书籍描述
        cover_image: 封面图片路径
        file_path: 电子书文件路径
        file_format: 文件格式（pdf/txt/epub）
        file_size: 文件大小（字节）
        page_count: 页数
        word_count: 字数
        language: 语言
        category_id: 分类ID
        import_date: 导入日期
        last_read_date: 最后阅读日期
        read_count: 阅读次数
        rating: 评分（1-5星）
        is_public: 是否公开
        is_archived: 是否归档
        created_at: 创建时间
        updated_at: 更新时间
    """
    __tablename__ = 'books'
    __table_args__ = {'comment': '书籍表'}
    
    id = Column(Integer, primary_key=True, autoincrement=True, comment='书籍ID')
    title = Column(String(255), nullable=False, index=True, comment='书名')
    author = Column(String(100), nullable=True, index=True, comment='作者')
    publisher = Column(String(100), nullable=True, comment='出版社')
    publish_date = Column(String(20), nullable=True, comment='出版日期')
    isbn = Column(String(20), nullable=True, comment='ISBN号')
    description = Column(Text, nullable=True, comment='书籍描述')
    cover_image = Column(String(255), nullable=True, comment='封面图片路径')
    
    # 文件信息
    file_path = Column(String(500), nullable=False, comment='文件路径')
    file_format = Column(String(10), nullable=False, comment='文件格式')
    file_size = Column(Integer, default=0, comment='文件大小（字节）')
    file_hash = Column(String(64), nullable=True, comment='文件哈希（用于去重）')
    
    # 书籍元数据
    page_count = Column(Integer, nullable=True, comment='页数')
    word_count = Column(Integer, nullable=True, comment='字数')
    language = Column(String(20), default='zh-CN', comment='语言')
    
    # 分类关联
    category_id = Column(Integer, ForeignKey('categories.id'), nullable=True, comment='分类ID')
    
    # 阅读统计
    import_date = Column(DateTime, default=datetime.now, comment='导入日期')
    last_read_date = Column(DateTime, nullable=True, comment='最后阅读日期')
    read_count = Column(Integer, default=0, comment='阅读次数')
    rating = Column(Integer, nullable=True, comment='评分（1-5）')
    
    # 状态
    is_public = Column(Boolean, default=False, comment='是否公开')
    is_archived = Column(Boolean, default=False, comment='是否归档')
    is_favorite = Column(Boolean, default=False, comment='是否收藏（全局标记）')
    
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
    # 关系定义
    category = relationship('Category', back_populates='books')
    reading_progresses = relationship('ReadingProgress', back_populates='book', cascade='all, delete-orphan')
    
    # 多对多关系
    tags = relationship(
        'Tag',
        secondary=book_tag,
        back_populates='books'
    )
    
    collected_by_users = relationship(
        'User',
        secondary=book_collection,
        back_populates='collected_books'
    )
    
    def get_file_size_display(self):
        """
        获取格式化的文件大小显示
        
        返回:
            格式化的文件大小字符串，如 "2.5 MB"
        """
        size = self.file_size
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
    
    def get_rating_display(self):
        """
        获取评分显示（星级）
        
        返回:
            星级字符串，如 "★★★☆☆"
        """
        if not self.rating:
            return "未评分"
        return "★" * self.rating + "☆" * (5 - self.rating)


class ReadingProgress(Base):
    """
    阅读进度模型 - 记录用户的阅读进度
    
    每个用户对每本书都有独立的阅读进度记录
    
    属性:
        id: 记录ID
        user_id: 用户ID
        book_id: 书籍ID
        current_page: 当前页码
        progress_percent: 阅读进度百分比
        last_read_position: 最后阅读位置（用于精确定位）
        total_pages: 总页数
        is_completed: 是否读完
        read_duration: 阅读时长（秒）
        created_at: 创建时间
        updated_at: 更新时间
    """
    __tablename__ = 'reading_progress'
    __table_args__ = {'comment': '阅读进度表'}
    
    id = Column(Integer, primary_key=True, autoincrement=True, comment='进度ID')
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True, comment='用户ID')
    book_id = Column(Integer, ForeignKey('books.id'), nullable=False, index=True, comment='书籍ID')
    current_page = Column(Integer, default=0, comment='当前页码')
    progress_percent = Column(Float, default=0.0, comment='进度百分比')
    last_read_position = Column(String(100), nullable=True, comment='最后阅读位置')
    total_pages = Column(Integer, nullable=True, comment='总页数')
    is_completed = Column(Boolean, default=False, comment='是否读完')
    read_duration = Column(Integer, default=0, comment='阅读时长（秒）')
    last_read_at = Column(DateTime, default=datetime.now, comment='最后阅读时间')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
    # 关系定义
    user = relationship('User', back_populates='reading_progresses')
    book = relationship('Book', back_populates='reading_progresses')


class BookArchive(Base):
    """
    书籍归档模型 - 管理用户的归档书籍
    
    用户可以将书籍归档，归档后书籍仍保留但不在主列表显示
    
    属性:
        id: 记录ID
        user_id: 用户ID
        book_id: 书籍ID
        archive_reason: 归档原因
        created_at: 归档时间
    """
    __tablename__ = 'book_archives'
    __table_args__ = {'comment': '书籍归档表'}
    
    id = Column(Integer, primary_key=True, autoincrement=True, comment='归档ID')
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True, comment='用户ID')
    book_id = Column(Integer, ForeignKey('books.id'), nullable=False, index=True, comment='书籍ID')
    archive_reason = Column(Text, nullable=True, comment='归档原因')
    created_at = Column(DateTime, default=datetime.now, comment='归档时间')
    
    # 关系定义
    user = relationship('User', back_populates='archives')
    # book 关系在Book模型中通过book_id外键自动建立


class SearchIndex(Base):
    """
    全文检索索引模型 - 优化全文检索性能
    
    存储书籍的关键词索引，支持快速全文搜索
    
    属性:
        id: 索引ID
        book_id: 书籍ID
        field_name: 索引字段名（title, author, description等）
        content: 索引内容
        created_at: 创建时间
        updated_at: 更新时间
    """
    __tablename__ = 'search_indexes'
    __table_args__ = {'comment': '检索索引表'}
    
    id = Column(Integer, primary_key=True, autoincrement=True, comment='索引ID')
    book_id = Column(Integer, ForeignKey('books.id'), nullable=False, index=True, comment='书籍ID')
    field_name = Column(String(50), nullable=False, index=True, comment='字段名')
    content = Column(Text, nullable=False, comment='索引内容')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')


class ImportHistory(Base):
    """
    导入历史模型 - 记录书籍导入操作
    
    用于追踪书籍导入操作，支持批量导入的历史记录
    
    属性:
        id: 记录ID
        user_id: 操作用户ID
        file_count: 导入文件数
        success_count: 成功导入数
        fail_count: 失败导入数
        source_path: 源路径
        status: 导入状态
        error_log: 错误日志
        created_at: 创建时间
        completed_at: 完成时间
    """
    __tablename__ = 'import_history'
    __table_args__ = {'comment': '导入历史表'}
    
    id = Column(Integer, primary_key=True, autoincrement=True, comment='历史ID')
    user_id = Column(Integer, ForeignKey('users.id'), nullable=True, comment='操作用户ID')
    file_count = Column(Integer, default=0, comment='文件总数')
    success_count = Column(Integer, default=0, comment='成功数')
    fail_count = Column(Integer, default=0, comment='失败数')
    source_path = Column(String(500), nullable=True, comment='源路径')
    status = Column(String(20), default='pending', comment='状态')
    error_log = Column(Text, nullable=True, comment='错误日志')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    completed_at = Column(DateTime, nullable=True, comment='完成时间')
