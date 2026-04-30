#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
标签管理器模块

功能说明：
    - 标签的增删改查
    - 书籍-标签关联管理
    - 标签统计和热门标签
    - 按标签查询书籍

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from database.models import Tag, Book, book_tag


class TagManager:
    """
    标签管理器类
    
    负责标签的管理和书籍与标签的关联操作。
    
    标签与分类的区别：
    - 分类：层级结构，一本书只能属于一个分类
    - 标签：扁平结构，一本书可以有多个标签
    
    属性:
        session: 数据库会话
    """
    
    def __init__(self, session: Session):
        """
        初始化标签管理器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
    
    # ========== 标签管理 ==========
    
    def create_tag(self, name: str, description: str = None,
                   color: str = '#3498db') -> Optional[Tag]:
        """
        创建新标签
        
        参数:
            name: 标签名称（唯一）
            description: 标签描述
            color: 标签颜色（十六进制，用于UI显示）
            
        返回:
            创建的Tag对象，失败返回None（如名称已存在）
        """
        # 验证名称
        if not name or not name.strip():
            return None
        
        name = name.strip()
        
        # 检查名称是否已存在
        existing = self.get_tag_by_name(name)
        if existing:
            return existing
        
        # 创建标签
        tag = Tag(
            name=name,
            description=description,
            color=color,
            use_count=0
        )
        
        self.session.add(tag)
        self.session.commit()
        
        return tag
    
    def get_tag_by_id(self, tag_id: int) -> Optional[Tag]:
        """
        按ID获取标签
        
        参数:
            tag_id: 标签ID
            
        返回:
            Tag对象，如果不存在返回None
        """
        return self.session.query(Tag).filter_by(id=tag_id).first()
    
    def get_tag_by_name(self, name: str) -> Optional[Tag]:
        """
        按名称获取标签（不区分大小写）
        
        参数:
            name: 标签名称
            
        返回:
            Tag对象，如果不存在返回None
        """
        if not name:
            return None
        
        # SQLite不区分大小写的比较
        return self.session.query(Tag).filter(
            func.lower(Tag.name) == func.lower(name.strip())
        ).first()
    
    def get_or_create_tag(self, name: str, description: str = None,
                          color: str = '#3498db') -> Tag:
        """
        获取或创建标签
        
        如果标签已存在则返回，不存在则创建。
        
        参数:
            name: 标签名称
            description: 标签描述
            color: 标签颜色
            
        返回:
            Tag对象
        """
        tag = self.get_tag_by_name(name)
        if tag:
            return tag
        
        return self.create_tag(name, description, color)
    
    def get_all_tags(self) -> List[Tag]:
        """
        获取所有标签
        
        返回:
            Tag对象列表，按使用次数排序
        """
        return self.session.query(Tag).order_by(
            Tag.use_count.desc(),
            Tag.name.asc()
        ).all()
    
    def get_tags_by_ids(self, tag_ids: List[int]) -> List[Tag]:
        """
        按ID列表批量获取标签
        
        参数:
            tag_ids: 标签ID列表
            
        返回:
            Tag对象列表
        """
        if not tag_ids:
            return []
        return self.session.query(Tag).filter(Tag.id.in_(tag_ids)).all()
    
    def search_tags(self, keyword: str, limit: int = 20) -> List[Tag]:
        """
        搜索标签（按名称或描述）
        
        参数:
            keyword: 搜索关键词
            limit: 返回数量限制
            
        返回:
            Tag对象列表
        """
        if not keyword:
            return []
        
        keyword = f"%{keyword}%"
        
        return self.session.query(Tag).filter(
            or_(
                Tag.name.like(keyword),
                Tag.description.like(keyword)
            )
        ).order_by(
            Tag.use_count.desc()
        ).limit(limit).all()
    
    def get_popular_tags(self, limit: int = 10) -> List[Tag]:
        """
        获取热门标签（使用次数最多的标签）
        
        参数:
            limit: 返回数量限制
            
        返回:
            Tag对象列表
        """
        return self.session.query(Tag).filter(
            Tag.use_count > 0
        ).order_by(
            Tag.use_count.desc()
        ).limit(limit).all()
    
    def update_tag(self, tag_id: int, **kwargs) -> bool:
        """
        更新标签信息
        
        参数:
            tag_id: 标签ID
            **kwargs: 要更新的字段和值
            
        返回:
            布尔值，表示是否成功
        """
        tag = self.get_tag_by_id(tag_id)
        if not tag:
            return False
        
        # 允许更新的字段
        allowed_fields = ['name', 'description', 'color']
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                # 特殊处理：修改名称时需要检查是否已存在
                if key == 'name' and value:
                    value = value.strip()
                    # 检查新名称是否已被其他标签使用
                    existing = self.session.query(Tag).filter(
                        func.lower(Tag.name) == func.lower(value),
                        Tag.id != tag_id
                    ).first()
                    if existing:
                        continue
                    setattr(tag, key, value)
                else:
                    setattr(tag, key, value)
        
        tag.updated_at = datetime.now()
        self.session.commit()
        
        return True
    
    def delete_tag(self, tag_id: int, remove_from_books: bool = True) -> bool:
        """
        删除标签
        
        参数:
            tag_id: 标签ID
            remove_from_books: 是否从所有关联的书籍中移除此标签
            
        返回:
            布尔值，表示是否成功
        """
        tag = self.get_tag_by_id(tag_id)
        if not tag:
            return False
        
        try:
            if remove_from_books:
                # 从关联表中删除所有关联
                self.session.execute(
                    book_tag.delete().where(book_tag.c.tag_id == tag_id)
                )
            
            # 删除标签
            self.session.delete(tag)
            self.session.commit()
            
            return True
            
        except Exception:
            self.session.rollback()
            return False
    
    # ========== 书籍-标签关联管理 ==========
    
    def add_tag_to_book(self, book_id: int, tag_id: int) -> bool:
        """
        为书籍添加标签
        
        参数:
            book_id: 书籍ID
            tag_id: 标签ID
            
        返回:
            布尔值，表示是否成功（如果已存在则返回False）
        """
        # 检查书籍和标签是否存在
        from database.models import Book
        
        book = self.session.query(Book).filter_by(id=book_id).first()
        tag = self.get_tag_by_id(tag_id)
        
        if not book or not tag:
            return False
        
        # 检查是否已关联
        existing = self.session.execute(
            book_tag.select().where(
                book_tag.c.book_id == book_id,
                book_tag.c.tag_id == tag_id
            )
        ).fetchone()
        
        if existing:
            return False
        
        # 添加关联
        self.session.execute(
            book_tag.insert().values(
                book_id=book_id,
                tag_id=tag_id,
                created_at=datetime.now()
            )
        )
        
        # 更新标签使用计数
        tag.use_count = self._get_tag_use_count(tag_id)
        tag.updated_at = datetime.now()
        
        self.session.commit()
        
        return True
    
    def add_tags_to_book(self, book_id: int, tag_names: List[str]) -> int:
        """
        为书籍添加多个标签（按名称）
        
        对于每个标签名称，如果标签不存在则自动创建。
        
        参数:
            book_id: 书籍ID
            tag_names: 标签名称列表
            
        返回:
            成功添加的标签数量
        """
        added_count = 0
        
        for tag_name in tag_names:
            tag_name = tag_name.strip()
            if not tag_name:
                continue
            
            # 获取或创建标签
            tag = self.get_or_create_tag(tag_name)
            if tag:
                # 添加到书籍
                if self.add_tag_to_book(book_id, tag.id):
                    added_count += 1
        
        return added_count
    
    def remove_tag_from_book(self, book_id: int, tag_id: int) -> bool:
        """
        从书籍中移除标签
        
        参数:
            book_id: 书籍ID
            tag_id: 标签ID
            
        返回:
            布尔值，表示是否成功
        """
        # 检查是否存在关联
        existing = self.session.execute(
            book_tag.select().where(
                book_tag.c.book_id == book_id,
                book_tag.c.tag_id == tag_id
            )
        ).fetchone()
        
        if not existing:
            return False
        
        # 删除关联
        self.session.execute(
            book_tag.delete().where(
                book_tag.c.book_id == book_id,
                book_tag.c.tag_id == tag_id
            )
        )
        
        # 更新标签使用计数
        tag = self.get_tag_by_id(tag_id)
        if tag:
            tag.use_count = self._get_tag_use_count(tag_id)
            tag.updated_at = datetime.now()
        
        self.session.commit()
        
        return True
    
    def set_book_tags(self, book_id: int, tag_ids: List[int]) -> bool:
        """
        设置书籍的标签（替换现有标签）
        
        参数:
            book_id: 书籍ID
            tag_ids: 新的标签ID列表
            
        返回:
            布尔值，表示是否成功
        """
        try:
            # 先移除所有现有标签
            self.session.execute(
                book_tag.delete().where(book_tag.c.book_id == book_id)
            )
            
            # 添加新标签
            for tag_id in tag_ids:
                self.session.execute(
                    book_tag.insert().values(
                        book_id=book_id,
                        tag_id=tag_id,
                        created_at=datetime.now()
                    )
                )
                
                # 更新标签使用计数
                tag = self.get_tag_by_id(tag_id)
                if tag:
                    tag.use_count = self._get_tag_use_count(tag_id)
                    tag.updated_at = datetime.now()
            
            self.session.commit()
            return True
            
        except Exception:
            self.session.rollback()
            return False
    
    def get_book_tags(self, book_id: int) -> List[Tag]:
        """
        获取书籍的所有标签
        
        参数:
            book_id: 书籍ID
            
        返回:
            Tag对象列表
        """
        # 查询与该书籍关联的标签
        return self.session.query(Tag).join(
            book_tag, Tag.id == book_tag.c.tag_id
        ).filter(
            book_tag.c.book_id == book_id
        ).order_by(Tag.name.asc()).all()
    
    def get_books_by_tag(self, tag_id: int, page: int = 1, page_size: int = 20) -> Tuple[List[Book], int]:
        """
        获取拥有指定标签的所有书籍
        
        参数:
            tag_id: 标签ID
            page: 页码
            page_size: 每页大小
            
        返回:
            (书籍列表, 总记录数)
        """
        from database.models import Book
        
        # 查询关联的书籍
        query = self.session.query(Book).join(
            book_tag, Book.id == book_tag.c.book_id
        ).filter(
            book_tag.c.tag_id == tag_id,
            Book.is_archived == False
        )
        
        # 计算总数
        total = query.count()
        
        # 排序和分页
        query = query.order_by(Book.import_date.desc())
        
        offset = (page - 1) * page_size
        books = query.offset(offset).limit(page_size).all()
        
        return books, total
    
    def get_books_by_tag_name(self, tag_name: str, page: int = 1, page_size: int = 20) -> Tuple[List[Book], int]:
        """
        按标签名称获取书籍
        
        参数:
            tag_name: 标签名称
            page: 页码
            page_size: 每页大小
            
        返回:
            (书籍列表, 总记录数)
        """
        tag = self.get_tag_by_name(tag_name)
        if not tag:
            return [], 0
        
        return self.get_books_by_tag(tag.id, page, page_size)
    
    # ========== 批量操作 ==========
    
    def batch_add_tag(self, book_ids: List[int], tag_id: int) -> int:
        """
        为多本书添加同一个标签
        
        参数:
            book_ids: 书籍ID列表
            tag_id: 标签ID
            
        返回:
            成功添加的数量
        """
        added_count = 0
        for book_id in book_ids:
            if self.add_tag_to_book(book_id, tag_id):
                added_count += 1
        return added_count
    
    def batch_remove_tag(self, book_ids: List[int], tag_id: int) -> int:
        """
        从多本书中移除同一个标签
        
        参数:
            book_ids: 书籍ID列表
            tag_id: 标签ID
            
        返回:
            成功移除的数量
        """
        removed_count = 0
        for book_id in book_ids:
            if self.remove_tag_from_book(book_id, tag_id):
                removed_count += 1
        return removed_count
    
    # ========== 标签统计 ==========
    
    def get_tag_stats(self, tag_id: int) -> Dict[str, Any]:
        """
        获取标签统计信息
        
        参数:
            tag_id: 标签ID
            
        返回:
            统计信息字典
        """
        tag = self.get_tag_by_id(tag_id)
        if not tag:
            return {}
        
        # 获取该标签下的书籍数量
        book_count = self._get_tag_use_count(tag_id)
        
        return {
            'tag_id': tag.id,
            'tag_name': tag.name,
            'description': tag.description,
            'color': tag.color,
            'book_count': book_count,
            'created_at': tag.created_at,
            'updated_at': tag.updated_at
        }
    
    def get_all_tag_stats(self) -> List[Dict[str, Any]]:
        """
        获取所有标签的统计信息
        
        返回:
            统计信息列表
        """
        tags = self.get_all_tags()
        
        stats_list = []
        for tag in tags:
            stats = self.get_tag_stats(tag.id)
            if stats:
                stats_list.append(stats)
        
        return stats_list
    
    def get_tag_cloud(self, max_count: int = 50) -> List[Dict[str, Any]]:
        """
        获取标签云数据
        
        用于生成标签云，包含标签名称、使用次数、权重等。
        
        参数:
            max_count: 最大返回数量
            
        返回:
            标签云数据列表
        """
        tags = self.session.query(Tag).filter(
            Tag.use_count > 0
        ).order_by(
            Tag.use_count.desc()
        ).limit(max_count).all()
        
        if not tags:
            return []
        
        # 计算最大和最小使用次数
        max_use = max(tag.use_count for tag in tags)
        min_use = min(tag.use_count for tag in tags)
        
        # 生成标签云数据
        cloud_data = []
        for tag in tags:
            # 计算权重（用于字体大小，1-5级）
            if max_use == min_use:
                weight = 3
            else:
                weight = int(1 + (tag.use_count - min_use) / (max_use - min_use) * 4)
            
            cloud_data.append({
                'id': tag.id,
                'name': tag.name,
                'count': tag.use_count,
                'weight': weight,
                'color': tag.color
            })
        
        return cloud_data
    
    # ========== 私有方法 ==========
    
    def _get_tag_use_count(self, tag_id: int) -> int:
        """
        计算标签的实际使用次数（关联的书籍数）
        
        参数:
            tag_id: 标签ID
            
        返回:
            使用次数
        """
        result = self.session.execute(
            book_tag.select().where(book_tag.c.tag_id == tag_id)
        )
        
        return len(result.fetchall())
    
    def _update_all_use_counts(self):
        """
        更新所有标签的使用计数
        
        用于数据同步，确保use_count字段与实际关联数一致。
        """
        tags = self.get_all_tags()
        
        for tag in tags:
            tag.use_count = self._get_tag_use_count(tag.id)
        
        self.session.commit()
    
    # ========== 初始化默认标签 ==========
    
    def create_default_tags(self) -> int:
        """
        创建默认标签
        
        创建一些常用的标签作为示例。
        
        返回:
            创建的标签数量
        """
        default_tags = [
            # (名称, 描述, 颜色)
            ("经典", "经典名著、必读作品", "#e74c3c"),
            ("畅销", "畅销书、热门书籍", "#3498db"),
            ("技术", "技术书籍、编程指南", "#2ecc71"),
            ("入门", "入门级、初学者适合", "#f39c12"),
            ("进阶", "进阶、高级内容", "#9b59b6"),
            ("推荐", "推荐阅读", "#e91e63"),
            ("收藏", "收藏级精品", "#ff9800"),
            ("历史", "历史相关", "#795548"),
            ("科幻", "科幻小说", "#00bcd4"),
            ("悬疑", "悬疑推理", "#607d8b"),
            ("文学", "文学作品", "#8bc34a"),
            ("哲学", "哲学思想", "#9c27b0"),
        ]
        
        created_count = 0
        
        for name, description, color in default_tags:
            existing = self.get_tag_by_name(name)
            if not existing:
                tag = self.create_tag(name, description, color)
                if tag:
                    created_count += 1
        
        return created_count
