#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
书籍管理器模块

功能说明：
    - 单本/批量导入电子书
    - 书籍信息查询、更新、删除
    - 书籍去重检查
    - 文件复制和管理
    - 导入历史记录

重构说明：
    - 继承BaseManager，统一会话管理
    - 添加权限检查装饰器
    - 添加统一异常处理

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func

from config import config
from database.models import Book, Category, Tag, ImportHistory, User
from parsers.parser_factory import parse_book, is_supported_format
from managers.base_manager import (
    BaseManager,
    PermissionError,
    DatabaseError,
    ValidationError,
    requires_user,
    requires_editor,
    requires_admin
)


@dataclass
class ImportResult:
    """
    单本书籍导入结果数据类
    
    属性:
        success: 是否导入成功
        file_path: 源文件路径
        book_id: 导入后的书籍ID（成功时）
        title: 书名
        author: 作者
        error_message: 错误信息（失败时）
        is_duplicate: 是否为重复书籍
    """
    success: bool = True
    file_path: str = ""
    book_id: Optional[int] = None
    title: Optional[str] = None
    author: Optional[str] = None
    error_message: Optional[str] = None
    is_duplicate: bool = False


@dataclass
class ImportStatistics:
    """
    批量导入统计数据类
    
    属性:
        total_files: 总文件数
        success_count: 成功数
        fail_count: 失败数
        duplicate_count: 重复数
        success_files: 成功的文件列表
        fail_files: 失败的文件列表（含错误信息）
        import_history_id: 导入历史记录ID
    """
    total_files: int = 0
    success_count: int = 0
    fail_count: int = 0
    duplicate_count: int = 0
    success_files: List[ImportResult] = field(default_factory=list)
    fail_files: List[ImportResult] = field(default_factory=list)
    import_history_id: Optional[int] = None


class BookManager(BaseManager):
    """
    书籍管理器类
    
    负责书籍的所有核心管理操作：
    - 导入（单本/批量）
    - 查询（按ID、标题、作者等）
    - 更新（修改书籍信息）
    - 删除（移除书籍记录和文件）
    - 去重检查
    
    属性:
        _session_factory: 会话工厂函数
        _current_user: 当前操作用户
    """
    
    def __init__(self, session_factory, current_user: User = None):
        """
        初始化书籍管理器
        
        参数:
            session_factory: 会话工厂函数
            current_user: 当前操作用户
        """
        super().__init__(session_factory, current_user)
    
    # ========== 导入功能 ==========
    
    @requires_editor
    def import_book(self, file_path: str, category_id: Optional[int] = None,
                     copy_file: bool = None, skip_duplicate: bool = None) -> ImportResult:
        """
        导入单本电子书
        
        需要编辑权限。
        
        参数:
            file_path: 源文件路径
            category_id: 分类ID（可选）
            copy_file: 是否复制文件到存储目录
            skip_duplicate: 遇到重复书籍是否跳过
            
        返回:
            ImportResult对象
        """
        # 使用默认配置
        if copy_file is None:
            copy_file = config.AUTO_COPY_FILE_ON_IMPORT
        if skip_duplicate is None:
            skip_duplicate = config.AUTO_SKIP_DUPLICATE
        
        result = ImportResult()
        result.file_path = file_path
        
        try:
            # 验证文件
            path = Path(file_path)
            self.validate_required(file_path, "文件路径")
            self.validate_file_exists(file_path, "源文件")
            self.validate_file_format(file_path, list(config.SUPPORTED_FORMATS.keys()), "文件格式")
            
            # 检查文件大小
            file_size = path.stat().st_size
            max_size = config.MAX_FILE_SIZE_MB * 1024 * 1024
            if file_size > max_size:
                raise ValidationError(
                    f"文件过大: {file_size / 1024 / 1024:.1f} MB，最大允许 {config.MAX_FILE_SIZE_MB} MB",
                    field="文件大小"
                )
            
            # 检查重复
            if skip_duplicate:
                duplicate_book = self._check_duplicate(file_path)
                if duplicate_book:
                    result.success = False
                    result.is_duplicate = True
                    result.error_message = f"书籍已存在: {duplicate_book.title} (ID: {duplicate_book.id})"
                    result.title = duplicate_book.title
                    result.author = duplicate_book.author
                    self.log_warning(f"导入跳过重复书籍: {file_path}")
                    return result
            
            # 解析电子书
            self.log_info(f"正在解析电子书: {file_path}")
            parse_result = parse_book(file_path)
            
            if not parse_result.success:
                raise ValidationError(f"解析失败: {parse_result.error_message}", field="文件解析")
            
            result.title = parse_result.title or path.stem
            result.author = parse_result.author
            
            # 处理文件存储
            final_file_path = file_path
            if copy_file:
                final_file_path = self._copy_to_storage(file_path, parse_result)
                self.log_info(f"文件已复制到: {final_file_path}")
            
            # 创建书籍记录
            with self.get_session() as session:
                book = self._create_book_record(
                    parse_result=parse_result,
                    file_path=final_file_path,
                    original_path=file_path,
                    file_size=file_size,
                    category_id=category_id
                )
                
                # 保存封面图片（如果有）
                if parse_result.cover_image:
                    cover_path = self._save_cover_image(book.id, parse_result.cover_image)
                    if cover_path:
                        book.cover_image = cover_path
                
                session.add(book)
                session.flush()
                result.book_id = book.id
                
                result.success = True
                self.log_info(f"书籍导入成功: {result.title} (ID: {result.book_id})")
            
            return result
            
        except ValidationError as e:
            result.success = False
            result.error_message = e.message
            self.log_warning(f"导入验证失败: {e.message}")
            return result
            
        except DatabaseError as e:
            result.success = False
            result.error_message = e.message
            self.log_error(f"导入数据库错误", e)
            return result
            
        except Exception as e:
            result.success = False
            result.error_message = f"导入失败: {str(e)}"
            self.log_error(f"导入异常", e)
            return result
    
    @requires_editor
    def import_batch(self, directory_path: str, category_id: Optional[int] = None,
                     copy_file: bool = None, skip_duplicate: bool = None,
                     recursive: bool = False, user_id: Optional[int] = None) -> ImportStatistics:
        """
        批量导入电子书
        
        需要编辑权限。
        
        参数:
            directory_path: 源目录路径
            category_id: 分类ID
            copy_file: 是否复制文件
            skip_duplicate: 是否跳过重复
            recursive: 是否递归扫描子目录
            user_id: 操作用户ID
            
        返回:
            ImportStatistics对象
        """
        stats = ImportStatistics()
        
        try:
            self.validate_required(directory_path, "目录路径")
            
            # 扫描目录获取所有支持的文件
            self.log_info(f"正在扫描目录: {directory_path}")
            files = self._scan_directory(directory_path, recursive)
            stats.total_files = len(files)
            
            if stats.total_files == 0:
                self.log_warning(f"目录中没有找到支持的电子书文件: {directory_path}")
                return stats
            
            self.log_info(f"找到 {stats.total_files} 个文件，开始导入...")
            
            # 创建导入历史记录
            with self.get_session() as session:
                import_history = ImportHistory(
                    user_id=user_id or (self.current_user.id if self.current_user else None),
                    file_count=stats.total_files,
                    source_path=directory_path,
                    status='processing'
                )
                session.add(import_history)
                session.flush()
                stats.import_history_id = import_history.id
            
            # 逐个导入文件
            for i, file_path in enumerate(files, 1):
                self.log_info(f"正在导入 ({i}/{stats.total_files}): {file_path}")
                
                result = self.import_book(
                    file_path=file_path,
                    category_id=category_id,
                    copy_file=copy_file,
                    skip_duplicate=skip_duplicate
                )
                
                if result.success:
                    stats.success_count += 1
                    stats.success_files.append(result)
                elif result.is_duplicate:
                    stats.duplicate_count += 1
                    stats.fail_files.append(result)
                else:
                    stats.fail_count += 1
                    stats.fail_files.append(result)
            
            # 更新导入历史记录
            with self.get_session() as session:
                import_history = session.query(ImportHistory).filter_by(
                    id=stats.import_history_id
                ).first()
                
                if import_history:
                    import_history.success_count = stats.success_count
                    import_history.fail_count = stats.fail_count + stats.duplicate_count
                    import_history.status = 'completed'
                    import_history.completed_at = datetime.now()
                    
                    # 记录错误日志
                    if stats.fail_files:
                        error_logs = []
                        for fail in stats.fail_files[:50]:  # 最多记录50个错误
                            error_logs.append(f"{fail.file_path}: {fail.error_message}")
                        import_history.error_log = '\n'.join(error_logs)
                    
                    session.add(import_history)
            
            self.log_info(f"批量导入完成: 成功={stats.success_count}, "
                         f"失败={stats.fail_count}, 重复={stats.duplicate_count}")
            
        except ValidationError as e:
            self.log_warning(f"批量导入验证失败: {e.message}")
            stats.fail_count = 1
        except Exception as e:
            self.log_error("批量导入异常", e)
            stats.fail_count = 1
        
        return stats
    
    def _scan_directory(self, directory_path: str, recursive: bool = False) -> List[str]:
        """
        扫描目录获取所有支持的电子书文件
        
        参数:
            directory_path: 目录路径
            recursive: 是否递归扫描子目录
            
        返回:
            文件路径列表
        """
        files = []
        path = Path(directory_path)
        
        if not path.exists():
            raise ValidationError(f"目录不存在: {directory_path}", field="目录路径")
        
        if not path.is_dir():
            raise ValidationError(f"路径不是目录: {directory_path}", field="目录路径")
        
        # 获取支持的格式列表
        supported_formats = [fmt.lower() for fmt in config.SUPPORTED_FORMATS.keys()]
        
        if recursive:
            for root, dirs, filenames in os.walk(path):
                for filename in filenames:
                    file_path = Path(root) / filename
                    if file_path.suffix.lower() in supported_formats:
                        files.append(str(file_path))
        else:
            for file_path in path.iterdir():
                if file_path.is_file() and file_path.suffix.lower() in supported_formats:
                    files.append(str(file_path))
        
        return files
    
    def _check_duplicate(self, file_path: str) -> Optional[Book]:
        """
        检查书籍是否已存在（去重）
        
        参数:
            file_path: 文件路径
            
        返回:
            如果重复返回Book对象，否则返回None
        """
        import hashlib
        path = Path(file_path)
        
        # 计算SHA256哈希
        hash_obj = hashlib.sha256()
        with open(path, 'rb') as f:
            while chunk := f.read(8192):
                hash_obj.update(chunk)
        file_hash = hash_obj.hexdigest()
        
        # 按哈希查询
        with self.get_session() as session:
            book = session.query(Book).filter_by(file_hash=file_hash).first()
            return book
    
    def _copy_to_storage(self, source_path: str, parse_result) -> str:
        """
        复制文件到存储目录
        
        参数:
            source_path: 源文件路径
            parse_result: 解析结果
            
        返回:
            目标文件路径
        """
        import re
        source = Path(source_path)
        file_format = source.suffix.lower().lstrip('.')
        
        # 创建格式子目录
        target_dir = config.BOOKS_DIR / file_format
        target_dir.mkdir(parents=True, exist_ok=True)
        
        # 生成目标文件名
        title = parse_result.title or source.stem
        author = parse_result.author or ''
        
        # 清理文件名中的非法字符
        def clean_filename(name: str) -> str:
            illegal_chars = r'[<>:"/\\|?*]'
            name = re.sub(illegal_chars, '', name)
            return name[:100].strip()
        
        clean_title = clean_filename(title)
        clean_author = clean_filename(author)
        
        if clean_author:
            base_name = f"{clean_title}_{clean_author}"
        else:
            base_name = clean_title
        
        # 添加时间戳避免重名
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_name = f"{base_name}_{timestamp}{source.suffix}"
        
        # 完整目标路径
        target_path = target_dir / target_name
        
        # 复制文件
        shutil.copy2(source_path, target_path)
        
        return str(target_path)
    
    def _create_book_record(self, parse_result, file_path: str, original_path: str,
                             file_size: int, category_id: Optional[int] = None) -> Book:
        """
        创建书籍数据库记录
        
        参数:
            parse_result: 解析结果
            file_path: 存储文件路径
            original_path: 原始文件路径
            file_size: 文件大小
            category_id: 分类ID
            
        返回:
            Book对象
        """
        from pathlib import Path
        
        book = Book(
            title=parse_result.title or Path(original_path).stem,
            author=parse_result.author,
            publisher=parse_result.publisher,
            publish_date=parse_result.publish_date,
            isbn=parse_result.isbn,
            description=parse_result.description,
            file_path=file_path,
            file_format=Path(file_path).suffix.lower().lstrip('.'),
            file_size=file_size,
            file_hash=parse_result.file_hash,
            page_count=parse_result.page_count,
            word_count=parse_result.word_count,
            language=parse_result.language,
            category_id=category_id,
            is_public=False,
            is_archived=False
        )
        
        return book
    
    def _save_cover_image(self, book_id: int, image_data: bytes) -> Optional[str]:
        """
        保存封面图片
        
        参数:
            book_id: 书籍ID
            image_data: 图片二进制数据
            
        返回:
            保存的图片路径，失败返回None
        """
        try:
            covers_dir = config.BOOKS_DIR / "covers"
            covers_dir.mkdir(parents=True, exist_ok=True)
            
            file_name = f"cover_{book_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.jpg"
            file_path = covers_dir / file_name
            
            with open(file_path, 'wb') as f:
                f.write(image_data)
            
            return str(file_path)
            
        except Exception as e:
            self.log_warning(f"保存封面图片失败: {e}")
            return None
    
    # ========== 查询功能 ==========
    
    def get_book_by_id(self, book_id: int) -> Optional[Book]:
        """
        按ID获取书籍
        
        参数:
            book_id: 书籍ID
            
        返回:
            Book对象，如果不存在返回None
        """
        try:
            with self.get_session() as session:
                book = session.query(Book).filter_by(id=book_id).first()
                # 手动expunge以便在会话外使用
                if book:
                    session.expunge(book)
                return book
        except Exception as e:
            self.log_error(f"获取书籍失败: ID={book_id}", e)
            return None
    
    def get_books_by_ids(self, book_ids: List[int]) -> List[Book]:
        """
        按ID列表批量获取书籍
        
        参数:
            book_ids: 书籍ID列表
            
        返回:
            Book对象列表
        """
        if not book_ids:
            return []
        
        try:
            with self.get_session() as session:
                books = session.query(Book).filter(Book.id.in_(book_ids)).all()
                for book in books:
                    session.expunge(book)
                return books
        except Exception as e:
            self.log_error("批量获取书籍失败", e)
            return []
    
    def search_books(self, keyword: str = None, category_id: int = None,
                      author: str = None, title: str = None,
                      is_archived: bool = False,
                      page: int = 1, page_size: int = None,
                      sort_by: str = 'import_date', sort_order: str = 'desc') -> Tuple[List[Book], int]:
        """
        搜索书籍（高级搜索）
        
        参数:
            keyword: 关键词
            category_id: 分类ID
            author: 作者
            title: 书名
            is_archived: 是否包含已归档
            page: 页码
            page_size: 每页大小
            sort_by: 排序字段
            sort_order: 排序方向
            
        返回:
            (书籍列表, 总记录数)
        """
        if page_size is None:
            page_size = config.BOOK_LIST_PAGE_SIZE
        
        try:
            with self.get_session() as session:
                query = session.query(Book)
                
                if not is_archived:
                    query = query.filter(Book.is_archived == False)
                
                if keyword:
                    keyword_pattern = f"%{keyword}%"
                    query = query.filter(
                        or_(
                            Book.title.like(keyword_pattern),
                            Book.author.like(keyword_pattern),
                            Book.description.like(keyword_pattern)
                        )
                    )
                
                if category_id is not None:
                    query = query.filter(Book.category_id == category_id)
                
                if author:
                    query = query.filter(Book.author.like(f"%{author}%"))
                
                if title:
                    query = query.filter(Book.title.like(f"%{title}%"))
                
                # 计算总数
                total = query.count()
                
                # 排序
                sort_column = getattr(Book, sort_by, Book.import_date)
                if sort_order.lower() == 'desc':
                    query = query.order_by(sort_column.desc())
                else:
                    query = query.order_by(sort_column.asc())
                
                # 分页
                offset = (page - 1) * page_size
                query = query.offset(offset).limit(page_size)
                
                books = query.all()
                for book in books:
                    session.expunge(book)
                
                return books, total
                
        except Exception as e:
            self.log_error("搜索书籍失败", e)
            return [], 0
    
    def get_books_by_category(self, category_id: int, include_children: bool = False,
                               page: int = 1, page_size: int = None) -> Tuple[List[Book], int]:
        """
        获取指定分类下的书籍
        
        参数:
            category_id: 分类ID
            include_children: 是否包含子分类
            page: 页码
            page_size: 每页大小
            
        返回:
            (书籍列表, 总记录数)
        """
        if page_size is None:
            page_size = config.BOOK_LIST_PAGE_SIZE
        
        try:
            with self.get_session() as session:
                query = session.query(Book).filter(Book.is_archived == False)
                
                if include_children:
                    category_ids = self._get_category_and_children_ids(category_id, session)
                    query = query.filter(Book.category_id.in_(category_ids))
                else:
                    query = query.filter(Book.category_id == category_id)
                
                total = query.count()
                
                offset = (page - 1) * page_size
                books = query.order_by(Book.import_date.desc()).offset(offset).limit(page_size).all()
                
                for book in books:
                    session.expunge(book)
                
                return books, total
                
        except Exception as e:
            self.log_error(f"获取分类书籍失败: category_id={category_id}", e)
            return [], 0
    
    def _get_category_and_children_ids(self, category_id: int, session: Session) -> List[int]:
        """
        获取分类及其所有子分类的ID列表
        
        参数:
            category_id: 分类ID
            session: 数据库会话
            
        返回:
            ID列表
        """
        ids = [category_id]
        
        def get_children(parent_id: int):
            children = session.query(Category).filter_by(parent_id=parent_id).all()
            for child in children:
                ids.append(child.id)
                get_children(child.id)
        
        get_children(category_id)
        return ids
    
    def get_recent_books(self, limit: int = None) -> List[Book]:
        """
        获取最近导入的书籍
        
        参数:
            limit: 返回数量限制
            
        返回:
            Book对象列表
        """
        if limit is None:
            limit = config.RECENT_BOOKS_LIMIT
        
        try:
            with self.get_session() as session:
                books = session.query(Book).filter(
                    Book.is_archived == False
                ).order_by(
                    Book.import_date.desc()
                ).limit(limit).all()
                
                for book in books:
                    session.expunge(book)
                
                return books
                
        except Exception as e:
            self.log_error("获取最近书籍失败", e)
            return []
    
    # ========== 更新功能 ==========
    
    @requires_editor
    def update_book(self, book_id: int, **kwargs) -> bool:
        """
        更新书籍信息
        
        需要编辑权限。
        
        参数:
            book_id: 书籍ID
            **kwargs: 要更新的字段和值
            
        返回:
            布尔值，表示是否成功
        """
        try:
            allowed_fields = [
                'title', 'author', 'publisher', 'publish_date', 'isbn',
                'description', 'language', 'category_id', 'is_public',
                'is_archived', 'is_favorite', 'rating', 'cover_image'
            ]
            
            with self.get_session() as session:
                book = session.query(Book).filter_by(id=book_id).first()
                if not book:
                    self.log_warning(f"更新书籍失败: 书籍不存在 ID={book_id}")
                    return False
                
                for key, value in kwargs.items():
                    if key in allowed_fields:
                        setattr(book, key, value)
                
                book.updated_at = datetime.now()
                self.log_info(f"书籍已更新: ID={book_id}")
                return True
                
        except Exception as e:
            self.log_error(f"更新书籍失败: ID={book_id}", e)
            return False
    
    @requires_editor
    def update_book_category(self, book_id: int, category_id: Optional[int]) -> bool:
        """
        更新书籍分类
        
        参数:
            book_id: 书籍ID
            category_id: 分类ID
            
        返回:
            布尔值
        """
        return self.update_book(book_id, category_id=category_id)
    
    @requires_user
    def set_favorite(self, book_id: int, is_favorite: bool = True) -> bool:
        """
        设置/取消收藏
        
        参数:
            book_id: 书籍ID
            is_favorite: 是否收藏
            
        返回:
            布尔值
        """
        return self.update_book(book_id, is_favorite=is_favorite)
    
    @requires_user
    def set_rating(self, book_id: int, rating: int) -> bool:
        """
        设置评分
        
        参数:
            book_id: 书籍ID
            rating: 评分（1-5）
            
        返回:
            布尔值
        """
        if rating < 1 or rating > 5:
            raise ValidationError("评分必须在1-5之间", field="评分")
        return self.update_book(book_id, rating=rating)
    
    # ========== 删除功能 ==========
    
    @requires_editor
    def delete_book(self, book_id: int, delete_file: bool = False) -> bool:
        """
        删除书籍
        
        需要编辑权限。
        
        参数:
            book_id: 书籍ID
            delete_file: 是否同时删除文件
            
        返回:
            布尔值，表示是否成功
        """
        try:
            with self.get_session() as session:
                book = session.query(Book).filter_by(id=book_id).first()
                if not book:
                    self.log_warning(f"删除书籍失败: 书籍不存在 ID={book_id}")
                    return False
                
                if delete_file and book.file_path:
                    file_path = Path(book.file_path)
                    if file_path.exists():
                        try:
                            file_path.unlink()
                            self.log_info(f"已删除文件: {file_path}")
                        except Exception as e:
                            self.log_warning(f"删除文件失败: {e}")
                    
                    if book.cover_image:
                        cover_path = Path(book.cover_image)
                        if cover_path.exists():
                            try:
                                cover_path.unlink()
                            except Exception:
                                pass
                
                session.delete(book)
                self.log_info(f"书籍已删除: ID={book_id}")
                return True
                
        except Exception as e:
            self.log_error(f"删除书籍失败: ID={book_id}", e)
            return False
    
    @requires_editor
    def archive_book(self, book_id: int, archive: bool = True) -> bool:
        """
        归档/取消归档书籍
        
        参数:
            book_id: 书籍ID
            archive: 是否归档
            
        返回:
            布尔值
        """
        return self.update_book(book_id, is_archived=archive)
    
    # ========== 批量操作 ==========
    
    @requires_editor
    def batch_update_category(self, book_ids: List[int], category_id: Optional[int]) -> int:
        """
        批量更新书籍分类
        
        参数:
            book_ids: 书籍ID列表
            category_id: 分类ID
            
        返回:
            更新的数量
        """
        if not book_ids:
            return 0
        
        count = 0
        for book_id in book_ids:
            if self.update_book_category(book_id, category_id):
                count += 1
        
        self.log_info(f"批量更新分类完成: {count}/{len(book_ids)}")
        return count
    
    @requires_editor
    def batch_archive(self, book_ids: List[int], archive: bool = True) -> int:
        """
        批量归档/取消归档
        
        参数:
            book_ids: 书籍ID列表
            archive: 是否归档
            
        返回:
            更新的数量
        """
        if not book_ids:
            return 0
        
        count = 0
        for book_id in book_ids:
            if self.archive_book(book_id, archive):
                count += 1
        
        action = "归档" if archive else "取消归档"
        self.log_info(f"批量{action}完成: {count}/{len(book_ids)}")
        return count
    
    @requires_admin
    def batch_delete(self, book_ids: List[int], delete_file: bool = False) -> int:
        """
        批量删除书籍
        
        需要管理员权限。
        
        参数:
            book_ids: 书籍ID列表
            delete_file: 是否删除文件
            
        返回:
            删除的数量
        """
        if not book_ids:
            return 0
        
        count = 0
        for book_id in book_ids:
            if self.delete_book(book_id, delete_file):
                count += 1
        
        self.log_info(f"批量删除完成: {count}/{len(book_ids)}")
        return count
    
    # ========== 统计信息 ==========
    
    def get_book_count(self, include_archived: bool = False) -> int:
        """
        获取书籍总数
        
        参数:
            include_archived: 是否包含已归档书籍
            
        返回:
            书籍数量
        """
        try:
            with self.get_session() as session:
                query = session.query(func.count(Book.id))
                
                if not include_archived:
                    query = query.filter(Book.is_archived == False)
                
                return query.scalar() or 0
                
        except Exception as e:
            self.log_error("获取书籍数量失败", e)
            return 0
    
    def get_books_by_format(self) -> Dict[str, int]:
        """
        按格式统计书籍数量
        
        返回:
            字典，键为格式，值为数量
        """
        try:
            with self.get_session() as session:
                results = session.query(
                    Book.file_format,
                    func.count(Book.id)
                ).filter(
                    Book.is_archived == False
                ).group_by(Book.file_format).all()
                
                return {fmt: count for fmt, count in results}
                
        except Exception as e:
            self.log_error("按格式统计书籍失败", e)
            return {}
    
    def get_import_history(self, limit: int = 20) -> List[ImportHistory]:
        """
        获取导入历史记录
        
        参数:
            limit: 返回数量限制
            
        返回:
            ImportHistory对象列表
        """
        try:
            with self.get_session() as session:
                history = session.query(ImportHistory).order_by(
                    ImportHistory.created_at.desc()
                ).limit(limit).all()
                
                for h in history:
                    session.expunge(h)
                
                return history
                
        except Exception as e:
            self.log_error("获取导入历史失败", e)
            return []
