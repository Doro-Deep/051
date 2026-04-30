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


class BookManager:
    """
    书籍管理器类
    
    负责书籍的所有核心管理操作：
    - 导入（单本/批量）
    - 查询（按ID、标题、作者等）
    - 更新（修改书籍信息）
    - 删除（移除书籍记录和文件）
    - 去重检查
    
    属性:
        session: 数据库会话
    """
    
    def __init__(self, session: Session):
        """
        初始化书籍管理器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
    
    # ========== 导入功能 ==========
    
    def import_book(self, file_path: str, category_id: Optional[int] = None,
                     copy_file: bool = True, skip_duplicate: bool = True) -> ImportResult:
        """
        导入单本电子书
        
        执行流程：
        1. 验证文件格式和存在性
        2. 检查是否重复
        3. 解析电子书元数据
        4. 复制文件到存储目录（可选）
        5. 保存到数据库
        
        参数:
            file_path: 源文件路径
            category_id: 分类ID（可选）
            copy_file: 是否复制文件到存储目录（False表示使用原路径）
            skip_duplicate: 遇到重复书籍是否跳过
            
        返回:
            ImportResult对象
        """
        result = ImportResult()
        result.file_path = file_path
        
        try:
            # 步骤1: 验证文件
            path = Path(file_path)
            if not path.exists():
                result.success = False
                result.error_message = f"文件不存在: {file_path}"
                return result
            
            if not path.is_file():
                result.success = False
                result.error_message = f"路径不是文件: {file_path}"
                return result
            
            if not is_supported_format(file_path):
                result.success = False
                result.error_message = f"不支持的文件格式: {path.suffix}"
                return result
            
            # 检查文件大小
            file_size = path.stat().st_size
            max_size = config.MAX_FILE_SIZE_MB * 1024 * 1024
            if file_size > max_size:
                result.success = False
                result.error_message = f"文件过大: {file_size / 1024 / 1024:.1f} MB，最大允许 {config.MAX_FILE_SIZE_MB} MB"
                return result
            
            # 步骤2: 检查重复
            if skip_duplicate:
                duplicate_book = self._check_duplicate(file_path)
                if duplicate_book:
                    result.success = False
                    result.is_duplicate = True
                    result.error_message = f"书籍已存在: {duplicate_book.title} (ID: {duplicate_book.id})"
                    result.title = duplicate_book.title
                    result.author = duplicate_book.author
                    return result
            
            # 步骤3: 解析电子书
            parse_result = parse_book(file_path)
            
            if not parse_result.success:
                result.success = False
                result.error_message = f"解析失败: {parse_result.error_message}"
                return result
            
            result.title = parse_result.title or path.stem
            result.author = parse_result.author
            
            # 步骤4: 处理文件存储
            final_file_path = file_path
            if copy_file:
                final_file_path = self._copy_to_storage(file_path, parse_result)
            
            # 步骤5: 创建书籍记录
            book = self._create_book_record(
                parse_result=parse_result,
                file_path=final_file_path,
                original_path=file_path,
                file_size=file_size,
                category_id=category_id
            )
            
            # 步骤6: 保存封面图片（如果有）
            if parse_result.cover_image:
                cover_path = self._save_cover_image(book.id, parse_result.cover_image)
                if cover_path:
                    book.cover_image = cover_path
            
            self.session.add(book)
            self.session.commit()
            
            result.success = True
            result.book_id = book.id
            
            return result
            
        except Exception as e:
            self.session.rollback()
            result.success = False
            result.error_message = f"导入失败: {str(e)}"
            return result
    
    def import_batch(self, directory_path: str, category_id: Optional[int] = None,
                     copy_file: bool = True, skip_duplicate: bool = True,
                     recursive: bool = False, user_id: Optional[int] = None) -> ImportStatistics:
        """
        批量导入电子书
        
        从指定目录导入所有支持格式的电子书。
        
        参数:
            directory_path: 源目录路径
            category_id: 分类ID（可选）
            copy_file: 是否复制文件到存储目录
            skip_duplicate: 遇到重复书籍是否跳过
            recursive: 是否递归扫描子目录
            user_id: 操作用户ID（用于记录导入历史）
            
        返回:
            ImportStatistics对象，包含导入统计信息
        """
        stats = ImportStatistics()
        
        # 步骤1: 扫描目录获取所有支持的文件
        files = self._scan_directory(directory_path, recursive)
        stats.total_files = len(files)
        
        if stats.total_files == 0:
            stats.error_message = f"目录中没有找到支持的电子书文件: {directory_path}"
            return stats
        
        # 步骤2: 创建导入历史记录
        import_history = ImportHistory(
            user_id=user_id,
            file_count=stats.total_files,
            source_path=directory_path,
            status='processing'
        )
        self.session.add(import_history)
        self.session.commit()
        stats.import_history_id = import_history.id
        
        # 步骤3: 逐个导入文件
        for file_path in files:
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
        
        # 步骤4: 更新导入历史记录
        import_history.success_count = stats.success_count
        import_history.fail_count = stats.fail_count + stats.duplicate_count
        import_history.status = 'completed'
        import_history.completed_at = datetime.now()
        
        # 记录错误日志
        if stats.fail_files:
            error_logs = []
            for fail in stats.fail_files:
                error_logs.append(f"{fail.file_path}: {fail.error_message}")
            import_history.error_log = '\n'.join(error_logs)
        
        self.session.commit()
        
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
        
        if not path.exists() or not path.is_dir():
            return files
        
        # 获取支持的格式列表
        supported_formats = [fmt.lower() for fmt in config.SUPPORTED_FORMATS.keys()]
        
        if recursive:
            # 递归扫描
            for root, dirs, filenames in os.walk(path):
                for filename in filenames:
                    file_path = Path(root) / filename
                    if file_path.suffix.lower() in supported_formats:
                        files.append(str(file_path))
        else:
            # 仅当前目录
            for file_path in path.iterdir():
                if file_path.is_file() and file_path.suffix.lower() in supported_formats:
                    files.append(str(file_path))
        
        return files
    
    def _check_duplicate(self, file_path: str) -> Optional[Book]:
        """
        检查书籍是否已存在（去重）
        
        去重策略：
        1. 检查文件哈希（最准确）
        2. 检查书名+作者组合
        
        参数:
            file_path: 文件路径
            
        返回:
            如果重复返回Book对象，否则返回None
        """
        # 计算文件哈希
        import hashlib
        path = Path(file_path)
        
        # 计算SHA256哈希
        hash_obj = hashlib.sha256()
        with open(path, 'rb') as f:
            while chunk := f.read(8192):
                hash_obj.update(chunk)
        file_hash = hash_obj.hexdigest()
        
        # 按哈希查询
        book = self.session.query(Book).filter_by(file_hash=file_hash).first()
        if book:
            return book
        
        # 如果哈希不重复，不进行进一步检查（避免误判）
        return None
    
    def _copy_to_storage(self, source_path: str, parse_result) -> str:
        """
        复制文件到存储目录
        
        存储结构：
        data/books/
            ├── pdf/
            │   └── 书名_作者.pdf
            ├── txt/
            │   └── ...
            └── epub/
                └── ...
        
        参数:
            source_path: 源文件路径
            parse_result: 解析结果（用于生成文件名）
            
        返回:
            目标文件路径
        """
        source = Path(source_path)
        file_format = source.suffix.lower().lstrip('.')
        
        # 创建格式子目录
        target_dir = config.BOOKS_DIR / file_format
        target_dir.mkdir(parents=True, exist_ok=True)
        
        # 生成目标文件名
        # 格式：书名_作者_时间戳.后缀
        title = parse_result.title or source.stem
        author = parse_result.author or ''
        
        # 清理文件名中的非法字符
        def clean_filename(name: str) -> str:
            # 移除Windows和Linux不允许的字符
            illegal_chars = r'[<>:"/\\|?*]'
            name = re.sub(illegal_chars, '', name)
            # 限制长度
            return name[:100].strip()
        
        import re
        clean_title = clean_filename(title)
        clean_author = clean_filename(author)
        
        # 构建基础文件名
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
            Book对象（未提交到数据库）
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
        
        # 保存额外元数据
        if parse_result.metadata:
            book.metadata = parse_result.metadata
        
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
            # 创建封面目录
            covers_dir = config.BOOKS_DIR / "covers"
            covers_dir.mkdir(parents=True, exist_ok=True)
            
            # 生成文件名
            file_name = f"cover_{book_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.jpg"
            file_path = covers_dir / file_name
            
            # 尝试检测图片格式
            # 简单检测：根据文件头
            import imghdr
            # 需要将bytes写入临时文件来检测，或者使用字节检测
            # 这里简化处理，默认保存为jpg
            
            with open(file_path, 'wb') as f:
                f.write(image_data)
            
            return str(file_path)
            
        except Exception:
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
        return self.session.query(Book).filter_by(id=book_id).first()
    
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
        return self.session.query(Book).filter(Book.id.in_(book_ids)).all()
    
    def search_books(self, keyword: str = None, category_id: int = None,
                      author: str = None, title: str = None,
                      is_archived: bool = False,
                      page: int = 1, page_size: int = 20,
                      sort_by: str = 'import_date', sort_order: str = 'desc') -> Tuple[List[Book], int]:
        """
        搜索书籍（高级搜索）
        
        参数:
            keyword: 关键词（在标题、作者、描述中搜索）
            category_id: 分类ID
            author: 作者
            title: 书名
            is_archived: 是否包含已归档书籍
            page: 页码（从1开始）
            page_size: 每页大小
            sort_by: 排序字段
            sort_order: 排序方向（asc/desc）
            
        返回:
            (书籍列表, 总记录数)
        """
        query = self.session.query(Book)
        
        # 基础过滤：默认不显示已归档
        if not is_archived:
            query = query.filter(Book.is_archived == False)
        
        # 关键词搜索
        if keyword:
            keyword = f"%{keyword}%"
            query = query.filter(
                or_(
                    Book.title.like(keyword),
                    Book.author.like(keyword),
                    Book.description.like(keyword)
                )
            )
        
        # 分类过滤
        if category_id is not None:
            query = query.filter(Book.category_id == category_id)
        
        # 作者过滤
        if author:
            query = query.filter(Book.author.like(f"%{author}%"))
        
        # 书名过滤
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
        
        return books, total
    
    def get_books_by_category(self, category_id: int, include_children: bool = False,
                               page: int = 1, page_size: int = 20) -> Tuple[List[Book], int]:
        """
        获取指定分类下的书籍
        
        参数:
            category_id: 分类ID
            include_children: 是否包含子分类的书籍
            page: 页码
            page_size: 每页大小
            
        返回:
            (书籍列表, 总记录数)
        """
        query = self.session.query(Book).filter(Book.is_archived == False)
        
        if include_children:
            # 获取所有子分类ID
            category_ids = self._get_category_and_children_ids(category_id)
            query = query.filter(Book.category_id.in_(category_ids))
        else:
            query = query.filter(Book.category_id == category_id)
        
        total = query.count()
        
        # 分页
        offset = (page - 1) * page_size
        books = query.order_by(Book.import_date.desc()).offset(offset).limit(page_size).all()
        
        return books, total
    
    def _get_category_and_children_ids(self, category_id: int) -> List[int]:
        """
        获取分类及其所有子分类的ID列表
        
        参数:
            category_id: 分类ID
            
        返回:
            ID列表
        """
        ids = [category_id]
        
        # 递归获取子分类
        def get_children(parent_id: int):
            children = self.session.query(Category).filter_by(parent_id=parent_id).all()
            for child in children:
                ids.append(child.id)
                get_children(child.id)
        
        get_children(category_id)
        return ids
    
    def get_recent_books(self, limit: int = 10) -> List[Book]:
        """
        获取最近导入的书籍
        
        参数:
            limit: 返回数量限制
            
        返回:
            Book对象列表
        """
        return self.session.query(Book).filter(
            Book.is_archived == False
        ).order_by(Book.import_date.desc()).limit(limit).all()
    
    def get_favorite_books(self, user_id: int = None, limit: int = 20) -> List[Book]:
        """
        获取收藏的书籍
        
        参数:
            user_id: 用户ID（如果为None则使用全局收藏标记）
            limit: 返回数量限制
            
        返回:
            Book对象列表
        """
        query = self.session.query(Book).filter(
            Book.is_archived == False,
            Book.is_favorite == True
        )
        
        return query.order_by(Book.import_date.desc()).limit(limit).all()
    
    # ========== 更新功能 ==========
    
    def update_book(self, book_id: int, **kwargs) -> bool:
        """
        更新书籍信息
        
        参数:
            book_id: 书籍ID
            **kwargs: 要更新的字段和值
            
        返回:
            布尔值，表示是否成功
        """
        book = self.get_book_by_id(book_id)
        if not book:
            return False
        
        # 允许更新的字段
        allowed_fields = [
            'title', 'author', 'publisher', 'publish_date', 'isbn',
            'description', 'language', 'category_id', 'is_public',
            'is_archived', 'is_favorite', 'rating', 'cover_image'
        ]
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(book, key, value)
        
        book.updated_at = datetime.now()
        self.session.commit()
        
        return True
    
    def update_book_category(self, book_id: int, category_id: Optional[int]) -> bool:
        """
        更新书籍分类
        
        参数:
            book_id: 书籍ID
            category_id: 分类ID（None表示取消分类）
            
        返回:
            布尔值
        """
        return self.update_book(book_id, category_id=category_id)
    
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
            return False
        return self.update_book(book_id, rating=rating)
    
    # ========== 删除功能 ==========
    
    def delete_book(self, book_id: int, delete_file: bool = False) -> bool:
        """
        删除书籍
        
        参数:
            book_id: 书籍ID
            delete_file: 是否同时删除文件
            
        返回:
            布尔值
        """
        book = self.get_book_by_id(book_id)
        if not book:
            return False
        
        try:
            # 删除文件（如果需要）
            if delete_file and book.file_path:
                file_path = Path(book.file_path)
                if file_path.exists():
                    file_path.unlink()
                
                # 删除封面图片
                if book.cover_image:
                    cover_path = Path(book.cover_image)
                    if cover_path.exists():
                        cover_path.unlink()
            
            # 删除数据库记录
            self.session.delete(book)
            self.session.commit()
            
            return True
            
        except Exception:
            self.session.rollback()
            return False
    
    def archive_book(self, book_id: int, archive: bool = True) -> bool:
        """
        归档/取消归档书籍
        
        归档的书籍不会在常规搜索中显示。
        
        参数:
            book_id: 书籍ID
            archive: 是否归档
            
        返回:
            布尔值
        """
        return self.update_book(book_id, is_archived=archive)
    
    # ========== 批量操作 ==========
    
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
        
        return count
    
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
        
        return count
    
    def batch_delete(self, book_ids: List[int], delete_file: bool = False) -> int:
        """
        批量删除书籍
        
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
        query = self.session.query(func.count(Book.id))
        
        if not include_archived:
            query = query.filter(Book.is_archived == False)
        
        return query.scalar() or 0
    
    def get_books_by_format(self) -> Dict[str, int]:
        """
        按格式统计书籍数量
        
        返回:
            字典，键为格式，值为数量
        """
        results = self.session.query(
            Book.file_format,
            func.count(Book.id)
        ).filter(
            Book.is_archived == False
        ).group_by(Book.file_format).all()
        
        return {fmt: count for fmt, count in results}
    
    def get_import_history(self, limit: int = 20) -> List[ImportHistory]:
        """
        获取导入历史记录
        
        参数:
            limit: 返回数量限制
            
        返回:
            ImportHistory对象列表
        """
        return self.session.query(ImportHistory).order_by(
            ImportHistory.created_at.desc()
        ).limit(limit).all()
