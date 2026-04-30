#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
分类管理器模块

功能说明：
    - 分类的增删改查
    - 层级分类管理（父子关系）
    - 分类排序
    - 分类统计

重构说明：
    - 继承BaseManager，统一会话管理
    - 添加权限检查装饰器
    - 添加统一异常处理

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from config import config
from database.models import Category, Book, User
from managers.base_manager import (
    BaseManager,
    PermissionError,
    DatabaseError,
    ValidationError,
    requires_user,
    requires_editor,
    requires_admin
)


class CategoryManager(BaseManager):
    """
    分类管理器类
    
    负责分类的所有管理操作，支持层级分类结构。
    
    分类层级示例：
    全部
    ├── 计算机科学
    │   ├── 编程语言
    │   │   ├── Python
    │   │   └── Java
    │   └── 数据结构与算法
    ├── 文学
    │   ├── 小说
    │   └── 诗歌
    └── 历史
    
    属性:
        _session_factory: 会话工厂函数
        _current_user: 当前操作用户
    """
    
    def __init__(self, session_factory, current_user: User = None):
        """
        初始化分类管理器
        
        参数:
            session_factory: 会话工厂函数
            current_user: 当前操作用户
        """
        super().__init__(session_factory, current_user)
    
    # ========== 创建分类 ==========
    
    @requires_editor
    def create_category(self, name: str, description: str = None,
                        parent_id: int = None, sort_order: int = 0,
                        is_visible: bool = True) -> Optional[Category]:
        """
        创建新分类
        
        需要编辑权限。
        
        参数:
            name: 分类名称
            description: 分类描述
            parent_id: 父分类ID（None表示根分类）
            sort_order: 排序顺序（数值越小越靠前）
            is_visible: 是否可见
            
        返回:
            创建的Category对象，失败返回None
        """
        try:
            self.validate_required(name, "分类名称")
            name = name.strip()
            
            with self.get_session() as session:
                existing = session.query(Category).filter(
                    Category.name == name,
                    Category.parent_id == parent_id
                ).first()
                
                if existing:
                    raise ValidationError(f"同级分类 '{name}' 已存在", field="分类名称")
                
                if parent_id is not None:
                    parent = session.query(Category).filter_by(id=parent_id).first()
                    if not parent:
                        raise ValidationError(f"父分类不存在: ID={parent_id}", field="父分类")
                
                category = Category(
                    name=name,
                    description=description,
                    parent_id=parent_id,
                    sort_order=sort_order,
                    is_visible=is_visible
                )
                
                session.add(category)
                session.flush()
                session.expunge(category)
                
                self.log_info(f"分类已创建: {name} (ID: {category.id})")
                return category
                
        except ValidationError as e:
            self.log_warning(f"创建分类失败: {e.message}")
            return None
        except Exception as e:
            self.log_error("创建分类异常", e)
            return None
    
    # ========== 查询分类 ==========
    
    def get_category_by_id(self, category_id: int) -> Optional[Category]:
        """
        按ID获取分类
        
        参数:
            category_id: 分类ID
            
        返回:
            Category对象，如果不存在返回None
        """
        try:
            with self.get_session() as session:
                category = session.query(Category).filter_by(id=category_id).first()
                if category:
                    session.expunge(category)
                return category
        except Exception as e:
            self.log_error(f"获取分类失败: ID={category_id}", e)
            return None
    
    def get_category_by_name(self, name: str, parent_id: int = None) -> Optional[Category]:
        """
        按名称获取分类（同级唯一）
        
        参数:
            name: 分类名称
            parent_id: 父分类ID（用于确定同级）
            
        返回:
            Category对象，如果不存在返回None
        """
        try:
            with self.get_session() as session:
                category = session.query(Category).filter(
                    Category.name == name,
                    Category.parent_id == parent_id
                ).first()
                if category:
                    session.expunge(category)
                return category
        except Exception as e:
            self.log_error(f"获取分类失败: name={name}", e)
            return None
    
    def get_root_categories(self, include_invisible: bool = False) -> List[Category]:
        """
        获取所有根分类（顶级分类）
        
        参数:
            include_invisible: 是否包含不可见分类
            
        返回:
            Category对象列表
        """
        try:
            with self.get_session() as session:
                query = session.query(Category).filter(
                    Category.parent_id.is_(None)
                )
                
                if not include_invisible:
                    query = query.filter(Category.is_visible == True)
                
                categories = query.order_by(
                    Category.sort_order.asc(),
                    Category.name.asc()
                ).all()
                
                for cat in categories:
                    session.expunge(cat)
                
                return categories
                
        except Exception as e:
            self.log_error("获取根分类失败", e)
            return []
    
    def get_all_categories(self, include_invisible: bool = False) -> List[Category]:
        """
        获取所有分类
        
        参数:
            include_invisible: 是否包含不可见分类
            
        返回:
            Category对象列表
        """
        try:
            with self.get_session() as session:
                query = session.query(Category)
                
                if not include_invisible:
                    query = query.filter(Category.is_visible == True)
                
                categories = query.order_by(
                    Category.sort_order.asc(),
                    Category.name.asc()
                ).all()
                
                for cat in categories:
                    session.expunge(cat)
                
                return categories
                
        except Exception as e:
            self.log_error("获取所有分类失败", e)
            return []
    
    def get_children(self, parent_id: int, recursive: bool = False,
                      include_invisible: bool = False) -> List[Category]:
        """
        获取子分类
        
        参数:
            parent_id: 父分类ID
            recursive: 是否递归获取所有后代
            include_invisible: 是否包含不可见分类
            
        返回:
            Category对象列表
        """
        try:
            with self.get_session() as session:
                all_children = []
                
                def get_direct_children(pid: int):
                    query = session.query(Category).filter_by(parent_id=pid)
                    if not include_invisible:
                        query = query.filter(Category.is_visible == True)
                    return query.order_by(
                        Category.sort_order.asc(),
                        Category.name.asc()
                    ).all()
                
                direct = get_direct_children(parent_id)
                all_children.extend(direct)
                
                if recursive:
                    for child in direct:
                        all_children.extend(self.get_children(child.id, True, include_invisible))
                
                for cat in all_children:
                    session.expunge(cat)
                
                return all_children
                
        except Exception as e:
            self.log_error(f"获取子分类失败: parent_id={parent_id}", e)
            return []
    
    def get_category_tree(self, include_invisible: bool = False) -> List[Dict[str, Any]]:
        """
        获取分类树结构
        
        参数:
            include_invisible: 是否包含不可见分类
            
        返回:
            嵌套字典列表，适合前端展示
        """
        try:
            with self.get_session() as session:
                query = session.query(Category)
                if not include_invisible:
                    query = query.filter(Category.is_visible == True)
                
                all_categories = query.order_by(
                    Category.sort_order.asc(),
                    Category.name.asc()
                ).all()
                
                # 构建字典以便快速查找
                category_dict = {}
                for cat in all_categories:
                    session.expunge(cat)
                    category_dict[cat.id] = {
                        'id': cat.id,
                        'name': cat.name,
                        'description': cat.description,
                        'parent_id': cat.parent_id,
                        'sort_order': cat.sort_order,
                        'is_visible': cat.is_visible,
                        'book_count': 0,
                        'children': []
                    }
                
                # 构建树结构
                tree = []
                for cat_id, cat_data in category_dict.items():
                    if cat_data['parent_id'] is None:
                        tree.append(cat_data)
                    else:
                        parent = category_dict.get(cat_data['parent_id'])
                        if parent:
                            parent['children'].append(cat_data)
                
                # 统计书籍数量
                for cat in all_categories:
                    count = session.query(func.count(Book.id)).filter(
                        Book.category_id == cat.id,
                        Book.is_archived == False
                    ).scalar() or 0
                    if cat.id in category_dict:
                        category_dict[cat.id]['book_count'] = count
                
                return tree
                
        except Exception as e:
            self.log_error("获取分类树失败", e)
            return []
    
    def get_category_path(self, category_id: int) -> List[Category]:
        """
        获取从根分类到指定分类的完整路径
        
        参数:
            category_id: 分类ID
            
        返回:
            Category对象列表，从根到当前分类
        """
        path = []
        current_id = category_id
        
        try:
            with self.get_session() as session:
                while current_id is not None:
                    cat = session.query(Category).filter_by(id=current_id).first()
                    if not cat:
                        break
                    session.expunge(cat)
                    path.insert(0, cat)
                    current_id = cat.parent_id
                
                return path
                
        except Exception as e:
            self.log_error(f"获取分类路径失败: category_id={category_id}", e)
            return []
    
    # ========== 更新分类 ==========
    
    @requires_editor
    def update_category(self, category_id: int, **kwargs) -> bool:
        """
        更新分类信息
        
        需要编辑权限。
        
        参数:
            category_id: 分类ID
            **kwargs: 要更新的字段和值
            
        返回:
            布尔值，表示是否成功
        """
        try:
            allowed_fields = [
                'name', 'description', 'parent_id', 'sort_order', 'is_visible'
            ]
            
            with self.get_session() as session:
                category = session.query(Category).filter_by(id=category_id).first()
                if not category:
                    self.log_warning(f"更新分类失败: 分类不存在 ID={category_id}")
                    return False
                
                new_parent_id = kwargs.get('parent_id')
                if new_parent_id is not None and 'parent_id' in kwargs:
                    if self._would_cause_cycle(session, category_id, new_parent_id):
                        raise ValidationError("设置父分类会导致循环引用", field="父分类")
                
                new_name = kwargs.get('name')
                if new_name and 'name' in kwargs:
                    new_name = new_name.strip()
                    existing = session.query(Category).filter(
                        Category.name == new_name,
                        Category.parent_id == (kwargs.get('parent_id') or category.parent_id),
                        Category.id != category_id
                    ).first()
                    if existing:
                        raise ValidationError(f"同级分类 '{new_name}' 已存在", field="分类名称")
                
                for key, value in kwargs.items():
                    if key in allowed_fields:
                        setattr(category, key, value)
                
                category.updated_at = datetime.now()
                self.log_info(f"分类已更新: ID={category_id}")
                return True
                
        except ValidationError as e:
            self.log_warning(f"更新分类失败: {e.message}")
            return False
        except Exception as e:
            self.log_error(f"更新分类失败: ID={category_id}", e)
            return False
    
    def _would_cause_cycle(self, session: Session, category_id: int, new_parent_id: int) -> bool:
        """
        检查设置新父分类是否会导致循环引用
        
        参数:
            session: 数据库会话
            category_id: 分类ID
            new_parent_id: 新父分类ID
            
        返回:
            布尔值
        """
        if new_parent_id is None:
            return False
        
        visited = set()
        current_id = new_parent_id
        
        while current_id is not None:
            if current_id == category_id:
                return True
            if current_id in visited:
                return True
            visited.add(current_id)
            
            current = session.query(Category).filter_by(id=current_id).first()
            if not current:
                return False
            current_id = current.parent_id
        
        return False
    
    # ========== 删除分类 ==========
    
    @requires_admin
    def delete_category(self, category_id: int, move_books_to: int = None,
                        recursive: bool = False) -> int:
        """
        删除分类
        
        需要管理员权限。
        
        参数:
            category_id: 分类ID
            move_books_to: 将该分类下的书籍移动到的目标分类ID（None则设为未分类）
            recursive: 是否递归删除子分类
            
        返回:
            移动的书籍数量
        """
        try:
            with self.get_session() as session:
                category = session.query(Category).filter_by(id=category_id).first()
                if not category:
                    self.log_warning(f"删除分类失败: 分类不存在 ID={category_id}")
                    return 0
                
                categories_to_delete = [category_id]
                
                if recursive:
                    def collect_children(parent_id: int):
                        children = session.query(Category).filter_by(parent_id=parent_id).all()
                        for child in children:
                            categories_to_delete.append(child.id)
                            collect_children(child.id)
                    
                    collect_children(category_id)
                
                move_count = 0
                for cat_id in categories_to_delete:
                    books_count = session.query(func.count(Book.id)).filter(
                        Book.category_id == cat_id
                    ).scalar() or 0
                    
                    if books_count > 0:
                        session.query(Book).filter(
                            Book.category_id == cat_id
                        ).update({
                            'category_id': move_books_to
                        })
                        move_count += books_count
                
                for cat_id in categories_to_delete:
                    cat_to_delete = session.query(Category).filter_by(id=cat_id).first()
                    if cat_to_delete:
                        session.delete(cat_to_delete)
                
                self.log_info(f"分类已删除: ID={category_id}, 移动书籍={move_count}")
                return move_count
                
        except Exception as e:
            self.log_error(f"删除分类失败: ID={category_id}", e)
            return 0
    
    # ========== 统计信息 ==========
    
    def get_category_statistics(self) -> Dict[str, Any]:
        """
        获取分类统计信息
        
        返回:
            统计字典
        """
        try:
            with self.get_session() as session:
                total_categories = session.query(func.count(Category.id)).scalar() or 0
                visible_categories = session.query(func.count(Category.id)).filter(
                    Category.is_visible == True
                ).scalar() or 0
                root_categories = session.query(func.count(Category.id)).filter(
                    Category.parent_id.is_(None)
                ).scalar() or 0
                
                return {
                    'total': total_categories,
                    'visible': visible_categories,
                    'invisible': total_categories - visible_categories,
                    'root': root_categories
                }
                
        except Exception as e:
            self.log_error("获取分类统计失败", e)
            return {'total': 0, 'visible': 0, 'invisible': 0, 'root': 0}
    
    def get_books_count(self, category_id: int, include_children: bool = False) -> int:
        """
        获取分类下的书籍数量
        
        参数:
            category_id: 分类ID
            include_children: 是否包含子分类
            
        返回:
            书籍数量
        """
        try:
            with self.get_session() as session:
                if include_children:
                    all_ids = [category_id]
                    
                    def collect_children(pid: int):
                        children = session.query(Category).filter_by(parent_id=pid).all()
                        for child in children:
                            all_ids.append(child.id)
                            collect_children(child.id)
                    
                    collect_children(category_id)
                    
                    count = session.query(func.count(Book.id)).filter(
                        Book.category_id.in_(all_ids),
                        Book.is_archived == False
                    ).scalar() or 0
                else:
                    count = session.query(func.count(Book.id)).filter(
                        Book.category_id == category_id,
                        Book.is_archived == False
                    ).scalar() or 0
                
                return count
                
        except Exception as e:
            self.log_error(f"获取分类书籍数量失败: category_id={category_id}", e)
            return 0
