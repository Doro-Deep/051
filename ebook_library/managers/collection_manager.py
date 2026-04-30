#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
收藏和归档管理器模块

功能说明：
    - 书籍收藏管理
    - 书籍归档管理
    - 收藏夹分类
    - 归档原因记录

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, and_

from database.models import Book, User, BookArchive, book_collection


class CollectionManager:
    """
    收藏和归档管理器类
    
    负责书籍的收藏和归档功能。
    
    收藏与归档的区别：
    - 收藏：标记为重要/喜欢的书籍，便于快速访问
    - 归档：将书籍移出主列表，但保留数据，可随时恢复
    
    属性:
        session: 数据库会话
    """
    
    def __init__(self, session: Session):
        """
        初始化收藏归档管理器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
    
    # ========== 收藏功能 ==========
    
    def add_to_favorites(self, user_id: int, book_id: int) -> bool:
        """
        将书籍添加到用户收藏
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值，表示是否成功（如果已收藏则返回False）
        """
        # 检查书籍和用户是否存在
        book = self.session.query(Book).filter_by(id=book_id).first()
        user = self.session.query(User).filter_by(id=user_id).first()
        
        if not book or not user:
            return False
        
        # 检查是否已收藏
        existing = self.session.execute(
            book_collection.select().where(
                book_collection.c.user_id == user_id,
                book_collection.c.book_id == book_id
            )
        ).fetchone()
        
        if existing:
            return False
        
        # 添加收藏
        self.session.execute(
            book_collection.insert().values(
                user_id=user_id,
                book_id=book_id,
                created_at=datetime.now()
            )
        )
        
        # 更新书籍的全局收藏标记（如果还没有）
        if not book.is_favorite:
            book.is_favorite = True
        
        self.session.commit()
        
        return True
    
    def remove_from_favorites(self, user_id: int, book_id: int) -> bool:
        """
        从用户收藏中移除书籍
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值，表示是否成功
        """
        # 检查是否存在收藏
        existing = self.session.execute(
            book_collection.select().where(
                book_collection.c.user_id == user_id,
                book_collection.c.book_id == book_id
            )
        ).fetchone()
        
        if not existing:
            return False
        
        # 移除收藏
        self.session.execute(
            book_collection.delete().where(
                book_collection.c.user_id == user_id,
                book_collection.c.book_id == book_id
            )
        )
        
        # 检查是否还有其他用户收藏此书
        other_collections = self.session.execute(
            book_collection.select().where(
                book_collection.c.book_id == book_id,
                book_collection.c.user_id != user_id
            )
        ).fetchall()
        
        # 如果没有其他用户收藏，清除全局收藏标记
        if not other_collections:
            book = self.session.query(Book).filter_by(id=book_id).first()
            if book:
                book.is_favorite = False
        
        self.session.commit()
        
        return True
    
    def is_favorite(self, user_id: int, book_id: int) -> bool:
        """
        检查书籍是否被用户收藏
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值
        """
        existing = self.session.execute(
            book_collection.select().where(
                book_collection.c.user_id == user_id,
                book_collection.c.book_id == book_id
            )
        ).fetchone()
        
        return existing is not None
    
    def get_user_favorites(self, user_id: int, page: int = 1,
                           page_size: int = 20) -> Tuple[List[Dict[str, Any]], int]:
        """
        获取用户的收藏列表
        
        参数:
            user_id: 用户ID
            page: 页码
            page_size: 每页大小
            
        返回:
            (收藏列表, 总记录数)
        """
        # 查询用户收藏的书籍ID
        collection_query = self.session.execute(
            book_collection.select().where(
                book_collection.c.user_id == user_id
            ).order_by(
                desc(book_collection.c.created_at)
            )
        )
        
        all_collections = collection_query.fetchall()
        total = len(all_collections)
        
        # 分页
        offset = (page - 1) * page_size
        collections = all_collections[offset:offset + page_size]
        
        # 获取书籍信息
        results = []
        for collection in collections:
            book = self.session.query(Book).filter_by(id=collection.book_id).first()
            if book:
                results.append({
                    'book': book,
                    'collected_at': collection.created_at,
                    'book_id': book.id,
                    'title': book.title,
                    'author': book.author,
                    'cover_image': book.cover_image
                })
        
        return results, total
    
    def get_favorite_book_ids(self, user_id: int) -> List[int]:
        """
        获取用户收藏的所有书籍ID
        
        参数:
            user_id: 用户ID
            
        返回:
            书籍ID列表
        """
        collections = self.session.execute(
            book_collection.select().where(
                book_collection.c.user_id == user_id
            )
        ).fetchall()
        
        return [c.book_id for c in collections]
    
    def toggle_favorite(self, user_id: int, book_id: int) -> Tuple[bool, bool]:
        """
        切换收藏状态
        
        如果已收藏则取消收藏，如果未收藏则添加收藏。
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            (操作是否成功, 当前是否收藏)
        """
        if self.is_favorite(user_id, book_id):
            # 已收藏，取消收藏
            success = self.remove_from_favorites(user_id, book_id)
            return success, False
        else:
            # 未收藏，添加收藏
            success = self.add_to_favorites(user_id, book_id)
            return success, True
    
    # ========== 归档功能 ==========
    
    def archive_book(self, user_id: int, book_id: int, reason: str = None) -> bool:
        """
        归档书籍
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            reason: 归档原因（可选）
            
        返回:
            布尔值，表示是否成功
        """
        # 检查书籍是否存在
        book = self.session.query(Book).filter_by(id=book_id).first()
        if not book:
            return False
        
        # 检查是否已归档
        existing = self.session.query(BookArchive).filter(
            BookArchive.user_id == user_id,
            BookArchive.book_id == book_id
        ).first()
        
        if existing:
            return False
        
        # 创建归档记录
        archive = BookArchive(
            user_id=user_id,
            book_id=book_id,
            archive_reason=reason
        )
        
        self.session.add(archive)
        
        # 更新书籍的归档标记
        book.is_archived = True
        
        self.session.commit()
        
        return True
    
    def unarchive_book(self, user_id: int, book_id: int) -> bool:
        """
        取消归档（恢复书籍）
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值，表示是否成功
        """
        # 查找归档记录
        archive = self.session.query(BookArchive).filter(
            BookArchive.user_id == user_id,
            BookArchive.book_id == book_id
        ).first()
        
        if not archive:
            return False
        
        # 删除归档记录
        self.session.delete(archive)
        
        # 检查是否还有其他用户归档此书
        other_archives = self.session.query(BookArchive).filter(
            BookArchive.book_id == book_id,
            BookArchive.user_id != user_id
        ).first()
        
        # 如果没有其他用户归档，清除全局归档标记
        if not other_archives:
            book = self.session.query(Book).filter_by(id=book_id).first()
            if book:
                book.is_archived = False
        
        self.session.commit()
        
        return True
    
    def is_archived(self, user_id: int, book_id: int) -> bool:
        """
        检查书籍是否被用户归档
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值
        """
        archive = self.session.query(BookArchive).filter(
            BookArchive.user_id == user_id,
            BookArchive.book_id == book_id
        ).first()
        
        return archive is not None
    
    def get_user_archives(self, user_id: int, page: int = 1,
                          page_size: int = 20) -> Tuple[List[Dict[str, Any]], int]:
        """
        获取用户的归档列表
        
        参数:
            user_id: 用户ID
            page: 页码
            page_size: 每页大小
            
        返回:
            (归档列表, 总记录数)
        """
        query = self.session.query(BookArchive).filter(
            BookArchive.user_id == user_id
        ).order_by(
            desc(BookArchive.created_at)
        )
        
        total = query.count()
        
        offset = (page - 1) * page_size
        archives = query.offset(offset).limit(page_size).all()
        
        results = []
        for archive in archives:
            book = self.session.query(Book).filter_by(id=archive.book_id).first()
            if book:
                results.append({
                    'book': book,
                    'archive': archive,
                    'archived_at': archive.created_at,
                    'archive_reason': archive.archive_reason,
                    'book_id': book.id,
                    'title': book.title,
                    'author': book.author
                })
        
        return results, total
    
    def get_archived_book_ids(self, user_id: int) -> List[int]:
        """
        获取用户归档的所有书籍ID
        
        参数:
            user_id: 用户ID
            
        返回:
            书籍ID列表
        """
        archives = self.session.query(BookArchive).filter(
            BookArchive.user_id == user_id
        ).all()
        
        return [a.book_id for a in archives]
    
    def toggle_archive(self, user_id: int, book_id: int, reason: str = None) -> Tuple[bool, bool]:
        """
        切换归档状态
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            reason: 归档原因（仅在归档时使用）
            
        返回:
            (操作是否成功, 当前是否归档)
        """
        if self.is_archived(user_id, book_id):
            # 已归档，取消归档
            success = self.unarchive_book(user_id, book_id)
            return success, False
        else:
            # 未归档，归档
            success = self.archive_book(user_id, book_id, reason)
            return success, True
    
    # ========== 批量操作 ==========
    
    def batch_add_to_favorites(self, user_id: int, book_ids: List[int]) -> int:
        """
        批量添加到收藏
        
        参数:
            user_id: 用户ID
            book_ids: 书籍ID列表
            
        返回:
            成功添加的数量
        """
        added_count = 0
        for book_id in book_ids:
            if self.add_to_favorites(user_id, book_id):
                added_count += 1
        return added_count
    
    def batch_remove_from_favorites(self, user_id: int, book_ids: List[int]) -> int:
        """
        批量从收藏中移除
        
        参数:
            user_id: 用户ID
            book_ids: 书籍ID列表
            
        返回:
            成功移除的数量
        """
        removed_count = 0
        for book_id in book_ids:
            if self.remove_from_favorites(user_id, book_id):
                removed_count += 1
        return removed_count
    
    def batch_archive(self, user_id: int, book_ids: List[int], reason: str = None) -> int:
        """
        批量归档
        
        参数:
            user_id: 用户ID
            book_ids: 书籍ID列表
            reason: 归档原因
            
        返回:
            成功归档的数量
        """
        archived_count = 0
        for book_id in book_ids:
            if self.archive_book(user_id, book_id, reason):
                archived_count += 1
        return archived_count
    
    def batch_unarchive(self, user_id: int, book_ids: List[int]) -> int:
        """
        批量取消归档
        
        参数:
            user_id: 用户ID
            book_ids: 书籍ID列表
            
        返回:
            成功取消归档的数量
        """
        unarchived_count = 0
        for book_id in book_ids:
            if self.unarchive_book(user_id, book_id):
                unarchived_count += 1
        return unarchived_count
    
    # ========== 统计功能 ==========
    
    def get_collection_stats(self, user_id: int) -> Dict[str, Any]:
        """
        获取用户的收藏归档统计
        
        参数:
            user_id: 用户ID
            
        返回:
            统计信息字典
        """
        # 收藏数量
        favorite_count = self.session.execute(
            book_collection.select().where(
                book_collection.c.user_id == user_id
            )
        ).rowcount
        
        # 归档数量
        archive_count = self.session.query(BookArchive).filter(
            BookArchive.user_id == user_id
        ).count()
        
        return {
            'user_id': user_id,
            'favorite_count': favorite_count,
            'archive_count': archive_count
        }
    
    def get_global_favorites_stats(self) -> Dict[str, Any]:
        """
        获取全局收藏统计（管理员功能）
        
        返回:
            统计信息字典
        """
        # 被收藏的书籍总数（去重）
        distinct_books = self.session.execute(
            book_collection.select()
        ).fetchall()
        
        unique_book_ids = set(c.book_id for c in distinct_books)
        
        # 最受欢迎的书籍（收藏最多）
        # 简化实现：返回被收藏的书籍数量
        return {
            'total_collections': len(distinct_books),
            'unique_books_collected': len(unique_book_ids),
            'books_marked_favorite': self.session.query(Book).filter(
                Book.is_favorite == True
            ).count()
        }
    
    def get_global_archive_stats(self) -> Dict[str, Any]:
        """
        获取全局归档统计（管理员功能）
        
        返回:
            统计信息字典
        """
        total_archives = self.session.query(BookArchive).count()
        archived_books = self.session.query(Book).filter(
            Book.is_archived == True
        ).count()
        
        return {
            'total_archives': total_archives,
            'archived_books': archived_books
        }
    
    # ========== 全局收藏标记 ==========
    
    def get_global_favorites(self, page: int = 1,
                             page_size: int = 20) -> Tuple[List[Book], int]:
        """
        获取全局标记为收藏的书籍
        
        注意：这是书籍的全局标记，不是用户的个人收藏。
        
        参数:
            page: 页码
            page_size: 每页大小
            
        返回:
            (书籍列表, 总记录数)
        """
        query = self.session.query(Book).filter(
            Book.is_favorite == True,
            Book.is_archived == False
        ).order_by(
            desc(Book.import_date)
        )
        
        total = query.count()
        
        offset = (page - 1) * page_size
        books = query.offset(offset).limit(page_size).all()
        
        return books, total
    
    def get_archived_books(self, page: int = 1,
                            page_size: int = 20) -> Tuple[List[Book], int]:
        """
        获取所有已归档的书籍
        
        参数:
            page: 页码
            page_size: 每页大小
            
        返回:
            (书籍列表, 总记录数)
        """
        query = self.session.query(Book).filter(
            Book.is_archived == True
        ).order_by(
            desc(Book.import_date)
        )
        
        total = query.count()
        
        offset = (page - 1) * page_size
        books = query.offset(offset).limit(page_size).all()
        
        return books, total
    
    def set_global_favorite(self, book_id: int, is_favorite: bool = True) -> bool:
        """
        设置书籍的全局收藏标记
        
        参数:
            book_id: 书籍ID
            is_favorite: 是否标记为收藏
            
        返回:
            布尔值
        """
        book = self.session.query(Book).filter_by(id=book_id).first()
        if not book:
            return False
        
        book.is_favorite = is_favorite
        book.updated_at = datetime.now()
        self.session.commit()
        
        return True
