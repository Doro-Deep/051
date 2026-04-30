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

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from database.models import Category, Book


class CategoryManager:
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
        session: 数据库会话
    """
    
    def __init__(self, session: Session):
        """
        初始化分类管理器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
    
    # ========== 创建分类 ==========
    
    def create_category(self, name: str, description: str = None,
                        parent_id: int = None, sort_order: int = 0,
                        is_visible: bool = True) -> Optional[Category]:
        """
        创建新分类
        
        参数:
            name: 分类名称
            description: 分类描述
            parent_id: 父分类ID（None表示根分类）
            sort_order: 排序顺序（数值越小越靠前）
            is_visible: 是否可见
            
        返回:
            创建的Category对象，失败返回None
        """
        # 验证名称
        if not name or not name.strip():
            return None
        
        name = name.strip()
        
        # 检查同级分类是否重名
        existing = self.session.query(Category).filter(
            Category.name == name,
            Category.parent_id == parent_id
        ).first()
        
        if existing:
            return None
        
        # 验证父分类是否存在
        if parent_id is not None:
            parent = self.get_category_by_id(parent_id)
            if not parent:
                return None
        
        # 创建分类
        category = Category(
            name=name,
            description=description,
            parent_id=parent_id,
            sort_order=sort_order,
            is_visible=is_visible
        )
        
        self.session.add(category)
        self.session.commit()
        
        return category
    
    # ========== 查询分类 ==========
    
    def get_category_by_id(self, category_id: int) -> Optional[Category]:
        """
        按ID获取分类
        
        参数:
            category_id: 分类ID
            
        返回:
            Category对象，如果不存在返回None
        """
        return self.session.query(Category).filter_by(id=category_id).first()
    
    def get_category_by_name(self, name: str, parent_id: int = None) -> Optional[Category]:
        """
        按名称获取分类（同级唯一）
        
        参数:
            name: 分类名称
            parent_id: 父分类ID（用于确定同级）
            
        返回:
            Category对象，如果不存在返回None
        """
        return self.session.query(Category).filter(
            Category.name == name,
            Category.parent_id == parent_id
        ).first()
    
    def get_root_categories(self, include_invisible: bool = False) -> List[Category]:
        """
        获取所有根分类（顶级分类）
        
        参数:
            include_invisible: 是否包含不可见分类
            
        返回:
            Category对象列表
        """
        query = self.session.query(Category).filter(
            Category.parent_id.is_(None)
        )
        
        if not include_invisible:
            query = query.filter(Category.is_visible == True)
        
        return query.order_by(Category.sort_order.asc(), Category.id.asc()).all()
    
    def get_children(self, parent_id: int, include_invisible: bool = False) -> List[Category]:
        """
        获取指定分类的直接子分类
        
        参数:
            parent_id: 父分类ID
            include_invisible: 是否包含不可见分类
            
        返回:
            Category对象列表
        """
        query = self.session.query(Category).filter(
            Category.parent_id == parent_id
        )
        
        if not include_invisible:
            query = query.filter(Category.is_visible == True)
        
        return query.order_by(Category.sort_order.asc(), Category.id.asc()).all()
    
    def get_all_categories(self, include_invisible: bool = False) -> List[Category]:
        """
        获取所有分类（扁平化列表）
        
        参数:
            include_invisible: 是否包含不可见分类
            
        返回:
            Category对象列表
        """
        query = self.session.query(Category)
        
        if not include_invisible:
            query = query.filter(Category.is_visible == True)
        
        return query.order_by(Category.sort_order.asc(), Category.id.asc()).all()
    
    def get_category_tree(self, include_invisible: bool = False) -> List[Dict[str, Any]]:
        """
        获取分类树结构（嵌套字典）
        
        返回树形结构，适合前端展示。
        
        参数:
            include_invisible: 是否包含不可见分类
            
        返回:
            嵌套字典列表，每个节点包含：
            - id: 分类ID
            - name: 分类名称
            - description: 描述
            - parent_id: 父分类ID
            - sort_order: 排序
            - children: 子分类列表
        """
        # 获取所有分类
        all_categories = self.get_all_categories(include_invisible)
        
        # 构建ID到节点的映射
        id_to_node = {}
        for cat in all_categories:
            id_to_node[cat.id] = {
                'id': cat.id,
                'name': cat.name,
                'description': cat.description,
                'parent_id': cat.parent_id,
                'sort_order': cat.sort_order,
                'is_visible': cat.is_visible,
                'children': []
            }
        
        # 构建树形结构
        tree = []
        for node in id_to_node.values():
            parent_id = node['parent_id']
            if parent_id is None:
                # 根节点
                tree.append(node)
            else:
                # 子节点，添加到父节点的children中
                if parent_id in id_to_node:
                    id_to_node[parent_id]['children'].append(node)
        
        # 对每个层级的节点按sort_order排序
        def sort_children(nodes):
            # 按sort_order排序
            nodes.sort(key=lambda x: (x['sort_order'], x['id']))
            for node in nodes:
                sort_children(node['children'])
        
        sort_children(tree)
        
        return tree
    
    def get_category_path(self, category_id: int) -> List[Category]:
        """
        获取分类的完整路径（从根到当前分类）
        
        参数:
            category_id: 分类ID
            
        返回:
            路径上的分类列表，从根到当前
        """
        category = self.get_category_by_id(category_id)
        if not category:
            return []
        
        path = [category]
        
        # 向上遍历直到根
        current = category
        while current.parent_id is not None:
            parent = self.get_category_by_id(current.parent_id)
            if not parent:
                break
            path.insert(0, parent)
            current = parent
        
        return path
    
    def search_categories(self, keyword: str) -> List[Category]:
        """
        搜索分类（按名称或描述）
        
        参数:
            keyword: 搜索关键词
            
        返回:
            Category对象列表
        """
        if not keyword:
            return []
        
        keyword = f"%{keyword}%"
        
        return self.session.query(Category).filter(
            Category.name.like(keyword) |
            (Category.description.like(keyword) if Category.description else False)
        ).order_by(Category.sort_order.asc()).all()
    
    # ========== 更新分类 ==========
    
    def update_category(self, category_id: int, **kwargs) -> bool:
        """
        更新分类信息
        
        参数:
            category_id: 分类ID
            **kwargs: 要更新的字段和值
            
        返回:
            布尔值，表示是否成功
        """
        category = self.get_category_by_id(category_id)
        if not category:
            return False
        
        # 允许更新的字段
        allowed_fields = ['name', 'description', 'parent_id', 'sort_order', 'is_visible']
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                # 特殊处理：修改parent_id时需要验证
                if key == 'parent_id':
                    # 不能设置为自己的子分类（避免循环引用）
                    if value == category_id:
                        continue
                    # 检查是否会导致循环引用
                    if value is not None and self._would_cause_cycle(category_id, value):
                        continue
                    
                    # 检查新父分类是否存在
                    if value is not None:
                        new_parent = self.get_category_by_id(value)
                        if not new_parent:
                            continue
                
                # 特殊处理：修改name时需要检查同级是否重名
                if key == 'name':
                    # 获取目标parent_id（可能也在修改）
                    target_parent_id = kwargs.get('parent_id', category.parent_id)
                    
                    existing = self.session.query(Category).filter(
                        Category.name == value,
                        Category.parent_id == target_parent_id,
                        Category.id != category_id
                    ).first()
                    
                    if existing:
                        continue
                
                setattr(category, key, value)
        
        category.updated_at = datetime.now()
        self.session.commit()
        
        return True
    
    def _would_cause_cycle(self, category_id: int, new_parent_id: int) -> bool:
        """
        检查修改父分类是否会导致循环引用
        
        例如：A是B的父，B是C的父，不能将A的父改为C
        
        参数:
            category_id: 要修改的分类ID
            new_parent_id: 新的父分类ID
            
        返回:
            布尔值，表示是否会导致循环
        """
        # 向上遍历新父分类的祖先，检查是否包含当前分类
        visited = set()
        current_id = new_parent_id
        
        while current_id is not None:
            if current_id == category_id:
                # 发现循环
                return True
            if current_id in visited:
                # 已有其他循环，不处理
                break
            
            visited.add(current_id)
            
            # 获取当前分类的父ID
            current = self.get_category_by_id(current_id)
            if not current:
                break
            current_id = current.parent_id
        
        return False
    
    def move_category(self, category_id: int, new_parent_id: int = None) -> bool:
        """
        移动分类到新的父分类下
        
        参数:
            category_id: 分类ID
            new_parent_id: 新的父分类ID（None表示移到根级别）
            
        返回:
            布尔值
        """
        return self.update_category(category_id, parent_id=new_parent_id)
    
    def update_sort_order(self, category_id: int, sort_order: int) -> bool:
        """
        更新分类排序
        
        参数:
            category_id: 分类ID
            sort_order: 新的排序值
            
        返回:
            布尔值
        """
        return self.update_category(category_id, sort_order=sort_order)
    
    # ========== 删除分类 ==========
    
    def delete_category(self, category_id: int, delete_children: bool = False,
                        move_books_to: int = None) -> bool:
        """
        删除分类
        
        删除策略：
        1. 如果有子分类：
           - delete_children=True: 递归删除所有子分类
           - delete_children=False: 删除失败
        2. 如果有书籍：
           - move_books_to指定了分类ID: 将书籍移动到目标分类
           - 否则: 将书籍的category_id设为None
        
        参数:
            category_id: 分类ID
            delete_children: 是否递归删除子分类
            move_books_to: 书籍移动目标分类ID
            
        返回:
            布尔值，表示是否成功
        """
        category = self.get_category_by_id(category_id)
        if not category:
            return False
        
        try:
            # 检查是否有子分类
            children = self.get_children(category_id, include_invisible=True)
            if children:
                if delete_children:
                    # 递归删除子分类
                    for child in children:
                        self.delete_category(child.id, delete_children=True, move_books_to=move_books_to)
                else:
                    # 有子分类且不允许删除，返回失败
                    return False
            
            # 处理该分类下的书籍
            books = self.session.query(Book).filter_by(category_id=category_id).all()
            for book in books:
                if move_books_to is not None:
                    # 移动到目标分类
                    book.category_id = move_books_to
                else:
                    # 取消分类
                    book.category_id = None
            
            # 删除分类
            self.session.delete(category)
            self.session.commit()
            
            return True
            
        except Exception:
            self.session.rollback()
            return False
    
    # ========== 分类统计 ==========
    
    def get_category_stats(self, category_id: int) -> Dict[str, Any]:
        """
        获取分类统计信息
        
        参数:
            category_id: 分类ID
            
        返回:
            统计信息字典，包含：
            - book_count: 该分类下的书籍数量
            - children_count: 子分类数量
            - total_books: 包含子分类的总书籍数
            - category: 分类信息
        """
        category = self.get_category_by_id(category_id)
        if not category:
            return {}
        
        # 该分类直接包含的书籍数
        direct_books = self.session.query(func.count(Book.id)).filter(
            Book.category_id == category_id,
            Book.is_archived == False
        ).scalar() or 0
        
        # 子分类数量
        children_count = self.session.query(func.count(Category.id)).filter(
            Category.parent_id == category_id
        ).scalar() or 0
        
        # 获取所有子分类ID
        all_category_ids = [category_id]
        
        def collect_children(parent_id: int):
            children = self.session.query(Category).filter_by(parent_id=parent_id).all()
            for child in children:
                all_category_ids.append(child.id)
                collect_children(child.id)
        
        collect_children(category_id)
        
        # 包含子分类的总书籍数
        total_books = self.session.query(func.count(Book.id)).filter(
            Book.category_id.in_(all_category_ids),
            Book.is_archived == False
        ).scalar() or 0
        
        return {
            'category_id': category.id,
            'category_name': category.name,
            'direct_book_count': direct_books,
            'children_count': children_count,
            'total_book_count': total_books,
            'description': category.description,
            'is_visible': category.is_visible,
            'sort_order': category.sort_order
        }
    
    def get_all_category_stats(self) -> List[Dict[str, Any]]:
        """
        获取所有分类的统计信息
        
        返回:
            统计信息列表
        """
        categories = self.get_all_categories(include_invisible=True)
        
        stats_list = []
        for category in categories:
            stats = self.get_category_stats(category.id)
            if stats:
                stats_list.append(stats)
        
        return stats_list
    
    def get_book_count(self, category_id: int, include_children: bool = False) -> int:
        """
        获取分类下的书籍数量
        
        参数:
            category_id: 分类ID
            include_children: 是否包含子分类的书籍
            
        返回:
            书籍数量
        """
        if include_children:
            # 获取所有子分类ID
            all_ids = [category_id]
            
            def collect(parent_id):
                children = self.session.query(Category).filter_by(parent_id=parent_id).all()
                for child in children:
                    all_ids.append(child.id)
                    collect(child.id)
            
            collect(category_id)
            
            return self.session.query(func.count(Book.id)).filter(
                Book.category_id.in_(all_ids),
                Book.is_archived == False
            ).scalar() or 0
        else:
            return self.session.query(func.count(Book.id)).filter(
                Book.category_id == category_id,
                Book.is_archived == False
            ).scalar() or 0
    
    # ========== 初始化默认分类 ==========
    
    def create_default_categories(self) -> int:
        """
        创建默认分类
        
        创建一些常用的分类作为示例。
        
        返回:
            创建的分类数量
        """
        default_categories = [
            # (名称, 描述, 父分类名称, 排序)
            ("计算机科学", "计算机编程、算法、数据结构等技术书籍", None, 1),
            ("文学小说", "各类文学作品和小说", None, 2),
            ("历史人文", "历史、哲学、文化等人文书籍", None, 3),
            ("经济管理", "经济学、管理学、商业等书籍", None, 4),
            ("科学技术", "自然科学、工程技术等书籍", None, 5),
            
            # 计算机科学的子分类
            ("编程语言", "各种编程语言的学习书籍", "计算机科学", 1),
            ("数据结构与算法", "数据结构和算法设计", "计算机科学", 2),
            ("人工智能", "AI、机器学习、深度学习", "计算机科学", 3),
            ("网络与安全", "计算机网络和信息安全", "计算机科学", 4),
            
            # 文学小说的子分类
            ("古典文学", "中国古典文学名著", "文学小说", 1),
            ("现代文学", "近现代文学作品", "文学小说", 2),
            ("外国文学", "外国文学名著", "文学小说", 3),
            ("科幻小说", "科幻奇幻类小说", "文学小说", 4),
        ]
        
        created_count = 0
        
        # 先创建所有根分类，再创建子分类
        name_to_id = {}
        
        # 第一遍：创建根分类
        for name, desc, parent_name, order in default_categories:
            if parent_name is None:
                existing = self.get_category_by_name(name)
                if not existing:
                    cat = self.create_category(name, desc, None, order)
                    if cat:
                        name_to_id[name] = cat.id
                        created_count += 1
                else:
                    name_to_id[name] = existing.id
        
        # 第二遍：创建子分类
        for name, desc, parent_name, order in default_categories:
            if parent_name is not None and parent_name in name_to_id:
                parent_id = name_to_id[parent_name]
                existing = self.get_category_by_name(name, parent_id)
                if not existing:
                    cat = self.create_category(name, desc, parent_id, order)
                    if cat:
                        name_to_id[name] = cat.id
                        created_count += 1
        
        return created_count
