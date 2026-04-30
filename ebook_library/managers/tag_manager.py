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

重构说明：
    - 继承BaseManager，统一会话管理
    - 添加权限检查装饰器
    - 添加统一异常处理

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from config import config
from database.models import Tag, Book, book_tag, User
from managers.base_manager import (
    BaseManager,
    PermissionError,
    DatabaseError,
    ValidationError,
    requires_user,
    requires_editor,
    requires_admin
)


class TagManager(BaseManager):
    """
    标签管理器类
    
    负责标签的管理和书籍与标签的关联操作。
    
    标签与分类的区别：
    - 分类：层级结构，一本书只能属于一个分类
    - 标签：扁平结构，一本书可以有多个标签
    
    属性:
        _session_factory: 会话工厂函数
        _current_user: 当前操作用户
    """
    
    def __init__(self, session_factory, current_user: User = None):
        """
        初始化标签管理器
        
        参数:
            session_factory: 会话工厂函数
            current_user: 当前操作用户
        """
        super().__init__(session_factory, current_user)
    
    # ========== 标签管理 ==========
    
    @requires_editor
    def create_tag(self, name: str, description: str = None,
                   color: str = '#3498db') -> Optional[Tag]:
        """
        创建新标签
        
        需要编辑权限。
        
        参数:
            name: 标签名称（唯一）
            description: 标签描述
            color: 标签颜色（十六进制，用于UI显示）
            
        返回:
            创建的Tag对象，失败返回None（如名称已存在）
        """
        try:
            self.validate_required(name, "标签名称")
            name = name.strip()
            
            with self.get_session() as session:
                existing = session.query(Tag).filter(
                    func.lower(Tag.name) == func.lower(name)
                ).first()
                
                if existing:
                    session.expunge(existing)
                    self.log_warning(f"创建标签: 标签已存在 '{name}'")
                    return existing
                
                tag = Tag(
                    name=name,
                    description=description,
                    color=color,
                    use_count=0
                )
                
                session.add(tag)
                session.flush()
                session.expunge(tag)
                
                self.log_info(f"标签已创建: {name} (ID: {tag.id})")
                return tag
                
        except ValidationError as e:
            self.log_warning(f"创建标签失败: {e.message}")
            return None
        except Exception as e:
            self.log_error("创建标签异常", e)
            return None
    
    def get_tag_by_id(self, tag_id: int) -> Optional[Tag]:
        """
        按ID获取标签
        
        参数:
            tag_id: 标签ID
            
        返回:
            Tag对象，如果不存在返回None
        """
        try:
            with self.get_session() as session:
                tag = session.query(Tag).filter_by(id=tag_id).first()
                if tag:
                    session.expunge(tag)
                return tag
        except Exception as e:
            self.log_error(f"获取标签失败: ID={tag_id}", e)
            return None
    
    def get_tag_by_name(self, name: str) -> Optional[Tag]:
        """
        按名称获取标签（不区分大小写）
        
        参数:
            name: 标签名称
            
        返回:
            Tag对象，如果不存在返回None
        """
        try:
            if not name:
                return None
            
            with self.get_session() as session:
                tag = session.query(Tag).filter(
                    func.lower(Tag.name) == func.lower(name.strip())
                ).first()
                if tag:
                    session.expunge(tag)
                return tag
        except Exception as e:
            self.log_error(f"获取标签失败: name={name}", e)
            return None
    
    def get_or_create_tag(self, name: str, description: str = None,
                          color: str = '#3498db') -> Optional[Tag]:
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
        try:
            with self.get_session() as session:
                tags = session.query(Tag).order_by(
                    Tag.use_count.desc(),
                    Tag.name.asc()
                ).all()
                
                for tag in tags:
                    session.expunge(tag)
                
                return tags
                
        except Exception as e:
            self.log_error("获取所有标签失败", e)
            return []
    
    def get_tags_by_ids(self, tag_ids: List[int]) -> List[Tag]:
        """
        按ID列表获取标签
        
        参数:
            tag_ids: 标签ID列表
            
        返回:
            Tag对象列表
        """
        if not tag_ids:
            return []
        
        try:
            with self.get_session() as session:
                tags = session.query(Tag).filter(Tag.id.in_(tag_ids)).all()
                for tag in tags:
                    session.expunge(tag)
                return tags
        except Exception as e:
            self.log_error("批量获取标签失败", e)
            return []
    
    @requires_editor
    def update_tag(self, tag_id: int, **kwargs) -> bool:
        """
        更新标签信息
        
        需要编辑权限。
        
        参数:
            tag_id: 标签ID
            **kwargs: 要更新的字段和值
            
        返回:
            布尔值，表示是否成功
        """
        try:
            allowed_fields = ['name', 'description', 'color']
            
            with self.get_session() as session:
                tag = session.query(Tag).filter_by(id=tag_id).first()
                if not tag:
                    self.log_warning(f"更新标签失败: 标签不存在 ID={tag_id}")
                    return False
                
                new_name = kwargs.get('name')
                if new_name and 'name' in kwargs:
                    new_name = new_name.strip()
                    existing = session.query(Tag).filter(
                        func.lower(Tag.name) == func.lower(new_name),
                        Tag.id != tag_id
                    ).first()
                    if existing:
                        raise ValidationError(f"标签名称 '{new_name}' 已存在", field="标签名称")
                
                for key, value in kwargs.items():
                    if key in allowed_fields:
                        setattr(tag, key, value)
                
                tag.updated_at = datetime.now()
                self.log_info(f"标签已更新: ID={tag_id}")
                return True
                
        except ValidationError as e:
            self.log_warning(f"更新标签失败: {e.message}")
            return False
        except Exception as e:
            self.log_error(f"更新标签失败: ID={tag_id}", e)
            return False
    
    @requires_admin
    def delete_tag(self, tag_id: int, remove_from_books: bool = True) -> bool:
        """
        删除标签
        
        需要管理员权限。
        
        参数:
            tag_id: 标签ID
            remove_from_books: 是否同时从书籍中移除该标签
            
        返回:
            布尔值，表示是否成功
        """
        try:
            with self.get_session() as session:
                tag = session.query(Tag).filter_by(id=tag_id).first()
                if not tag:
                    self.log_warning(f"删除标签失败: 标签不存在 ID={tag_id}")
                    return False
                
                session.delete(tag)
                self.log_info(f"标签已删除: ID={tag_id}")
                return True
                
        except Exception as e:
            self.log_error(f"删除标签失败: ID={tag_id}", e)
            return False
    
    # ========== 书籍-标签关联 ==========
    
    @requires_editor
    def add_tag_to_book(self, book_id: int, tag_id: int) -> bool:
        """
        为书籍添加标签
        
        需要编辑权限。
        
        参数:
            book_id: 书籍ID
            tag_id: 标签ID
            
        返回:
            布尔值，表示是否成功
        """
        try:
            with self.get_session() as session:
                book = session.query(Book).filter_by(id=book_id).first()
                tag = session.query(Tag).filter_by(id=tag_id).first()
                
                if not book:
                    self.log_warning(f"添加标签失败: 书籍不存在 ID={book_id}")
                    return False
                
                if not tag:
                    self.log_warning(f"添加标签失败: 标签不存在 ID={tag_id}")
                    return False
                
                if tag in book.tags:
                    self.log_warning(f"书籍已包含该标签: book_id={book_id}, tag_id={tag_id}")
                    return True
                
                book.tags.append(tag)
                tag.use_count += 1
                tag.updated_at = datetime.now()
                
                self.log_info(f"标签已添加到书籍: book_id={book_id}, tag_id={tag_id}")
                return True
                
        except Exception as e:
            self.log_error(f"添加标签到书籍失败: book_id={book_id}, tag_id={tag_id}", e)
            return False
    
    @requires_editor
    def remove_tag_from_book(self, book_id: int, tag_id: int) -> bool:
        """
        从书籍移除标签
        
        需要编辑权限。
        
        参数:
            book_id: 书籍ID
            tag_id: 标签ID
            
        返回:
            布尔值，表示是否成功
        """
        try:
            with self.get_session() as session:
                book = session.query(Book).filter_by(id=book_id).first()
                tag = session.query(Tag).filter_by(id=tag_id).first()
                
                if not book or not tag:
                    self.log_warning(f"移除标签失败: 书籍或标签不存在")
                    return False
                
                if tag not in book.tags:
                    self.log_warning(f"书籍不包含该标签: book_id={book_id}, tag_id={tag_id}")
                    return True
                
                book.tags.remove(tag)
                tag.use_count -= 1
                if tag.use_count < 0:
                    tag.use_count = 0
                tag.updated_at = datetime.now()
                
                self.log_info(f"标签已从书籍移除: book_id={book_id}, tag_id={tag_id}")
                return True
                
        except Exception as e:
            self.log_error(f"从书籍移除标签失败: book_id={book_id}, tag_id={tag_id}", e)
            return False
    
    @requires_editor
    def add_tags_by_names(self, book_id: int, tag_names: List[str]) -> int:
        """
        为书籍添加多个标签（按名称）
        
        需要编辑权限。
        
        参数:
            book_id: 书籍ID
            tag_names: 标签名称列表
            
        返回:
            成功添加的标签数量
        """
        count = 0
        
        for tag_name in tag_names:
            tag_name = tag_name.strip()
            if not tag_name:
                continue
            
            tag = self.get_or_create_tag(tag_name)
            if tag and self.add_tag_to_book(book_id, tag.id):
                count += 1
        
        return count
    
    def get_book_tags(self, book_id: int) -> List[Tag]:
        """
        获取书籍的所有标签
        
        参数:
            book_id: 书籍ID
            
        返回:
            Tag对象列表
        """
        try:
            with self.get_session() as session:
                book = session.query(Book).filter_by(id=book_id).first()
                if not book:
                    return []
                
                tags = list(book.tags)
                for tag in tags:
                    session.expunge(tag)
                
                return tags
                
        except Exception as e:
            self.log_error(f"获取书籍标签失败: book_id={book_id}", e)
            return []
    
    def get_books_by_tag(self, tag_id: int) -> Tuple[List[Book], int]:
        """
        获取拥有指定标签的书籍
        
        参数:
            tag_id: 标签ID
            
        返回:
            (Book对象列表, 总数量)
        """
        try:
            with self.get_session() as session:
                tag = session.query(Tag).filter_by(id=tag_id).first()
                if not tag:
                    return [], 0
                
                books = [b for b in tag.books if not b.is_archived]
                
                for book in books:
                    session.expunge(book)
                
                return books, len(books)
                
        except Exception as e:
            self.log_error(f"获取标签书籍失败: tag_id={tag_id}", e)
            return [], 0
    
    # ========== 标签统计 ==========
    
    def get_popular_tags(self, limit: int = None) -> List[Tag]:
        """
        获取热门标签（按使用次数排序）
        
        参数:
            limit: 返回数量限制
            
        返回:
            Tag对象列表
        """
        if limit is None:
            limit = config.POPULAR_TAGS_LIMIT
        
        try:
            with self.get_session() as session:
                tags = session.query(Tag).filter(
                    Tag.use_count > 0
                ).order_by(
                    Tag.use_count.desc(),
                    Tag.name.asc()
                ).limit(limit).all()
                
                for tag in tags:
                    session.expunge(tag)
                
                return tags
                
        except Exception as e:
            self.log_error("获取热门标签失败", e)
            return []
    
    def get_tag_cloud(self, max_count: int = None) -> List[Dict[str, Any]]:
        """
        获取标签云数据
        
        参数:
            max_count: 最大返回数量
            
        返回:
            字典列表，包含id, name, use_count
        """
        if max_count is None:
            max_count = config.TAG_CLOUD_MAX_COUNT
        
        try:
            with self.get_session() as session:
                tags = session.query(Tag).filter(
                    Tag.use_count > 0
                ).order_by(
                    Tag.use_count.desc()
                ).limit(max_count).all()
                
                result = []
                for tag in tags:
                    result.append({
                        'id': tag.id,
                        'name': tag.name,
                        'use_count': tag.use_count,
                        'color': tag.color
                    })
                
                return result
                
        except Exception as e:
            self.log_error("获取标签云失败", e)
            return []
    
    def get_tag_statistics(self) -> Dict[str, Any]:
        """
        获取标签统计信息
        
        返回:
            统计字典
        """
        try:
            with self.get_session() as session:
                total_tags = session.query(func.count(Tag.id)).scalar() or 0
                used_tags = session.query(func.count(Tag.id)).filter(
                    Tag.use_count > 0
                ).scalar() or 0
                total_uses = session.query(func.sum(Tag.use_count)).scalar() or 0
                
                return {
                    'total': total_tags,
                    'used': used_tags,
                    'unused': total_tags - used_tags,
                    'total_uses': total_uses
                }
                
        except Exception as e:
            self.log_error("获取标签统计失败", e)
            return {'total': 0, 'used': 0, 'unused': 0, 'total_uses': 0}
