#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
全文检索管理器模块

功能说明：
    - 关键词检索（书名、作者、描述）
    - 全文内容检索（基于提取的文本）
    - 检索结果高亮
    - 相关度排序
    - 高级检索（组合条件）

依赖说明：
    - Whoosh（可选）：高性能全文检索库
    - 或使用SQLite的FTS（全文搜索）扩展

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import re
import os
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func, desc

from config import config
from database.models import Book, Category, Tag, book_tag


@dataclass
class SearchResult:
    """
    检索结果数据类
    
    属性:
        book: 书籍对象
        score: 相关度评分
        highlights: 高亮片段列表
        matched_fields: 匹配的字段列表
    """
    book: Book
    score: float = 0.0
    highlights: List[str] = field(default_factory=list)
    matched_fields: List[str] = field(default_factory=list)


@dataclass
class SearchQuery:
    """
    检索查询数据类
    
    属性:
        keyword: 主关键词
        title_keyword: 书名关键词
        author_keyword: 作者关键词
        category_id: 分类ID
        tag_ids: 标签ID列表
        file_format: 文件格式
        rating_min: 最低评分
        is_favorite: 是否收藏
        date_from: 导入日期起始
        date_to: 导入日期结束
        include_archived: 是否包含已归档
    """
    keyword: Optional[str] = None
    title_keyword: Optional[str] = None
    author_keyword: Optional[str] = None
    category_id: Optional[int] = None
    tag_ids: List[int] = field(default_factory=list)
    file_format: Optional[str] = None
    rating_min: Optional[int] = None
    is_favorite: Optional[bool] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    include_archived: bool = False


class SearchManager:
    """
    检索管理器类
    
    提供多种检索方式：
    1. 简单关键词检索
    2. 高级条件检索
    3. 全文内容检索（如果已配置）
    
    属性:
        session: 数据库会话
        _whoosh_available: Whoosh库是否可用
        _index_dir: 索引目录
    """
    
    def __init__(self, session: Session):
        """
        初始化检索管理器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
        self._whoosh_available = self._check_whoosh()
        self._index_dir = config.INDEX_DIR
    
    def _check_whoosh(self) -> bool:
        """
        检查Whoosh全文检索库是否可用
        
        返回:
            布尔值
        """
        try:
            import whoosh
            return True
        except ImportError:
            return False
    
    # ========== 简单检索 ==========
    
    def simple_search(self, keyword: str, page: int = 1, 
                       page_size: int = 20) -> Tuple[List[SearchResult], int]:
        """
        简单关键词检索
        
        在书名、作者、描述中搜索关键词。
        
        参数:
            keyword: 搜索关键词
            page: 页码
            page_size: 每页大小
            
        返回:
            (检索结果列表, 总记录数)
        """
        if not keyword or not keyword.strip():
            return [], 0
        
        keyword = keyword.strip()
        
        # 构建查询
        query = self.session.query(Book).filter(Book.is_archived == False)
        
        # 关键词搜索
        keyword_pattern = f"%{keyword}%"
        query = query.filter(
            or_(
                Book.title.like(keyword_pattern),
                Book.author.like(keyword_pattern),
                Book.description.like(keyword_pattern)
            )
        )
        
        # 计算总数
        total = query.count()
        
        # 排序（按导入日期降序）
        query = query.order_by(desc(Book.import_date))
        
        # 分页
        offset = (page - 1) * page_size
        books = query.offset(offset).limit(page_size).all()
        
        # 转换为SearchResult
        results = []
        for book in books:
            result = self._create_search_result(book, keyword)
            results.append(result)
        
        return results, total
    
    # ========== 高级检索 ==========
    
    def advanced_search(self, search_query: SearchQuery, 
                        page: int = 1, page_size: int = 20,
                        sort_by: str = 'relevance') -> Tuple[List[SearchResult], int]:
        """
        高级检索
        
        支持多种组合条件检索。
        
        参数:
            search_query: 检索查询对象
            page: 页码
            page_size: 每页大小
            sort_by: 排序方式 ('relevance', 'date', 'title', 'rating')
            
        返回:
            (检索结果列表, 总记录数)
        """
        # 构建基础查询
        query = self.session.query(Book)
        
        # 基础过滤：是否包含已归档
        if not search_query.include_archived:
            query = query.filter(Book.is_archived == False)
        
        # 主关键词
        if search_query.keyword and search_query.keyword.strip():
            keyword = search_query.keyword.strip()
            keyword_pattern = f"%{keyword}%"
            query = query.filter(
                or_(
                    Book.title.like(keyword_pattern),
                    Book.author.like(keyword_pattern),
                    Book.description.like(keyword_pattern)
                )
            )
        
        # 书名词汇
        if search_query.title_keyword and search_query.title_keyword.strip():
            title_pattern = f"%{search_query.title_keyword.strip()}%"
            query = query.filter(Book.title.like(title_pattern))
        
        # 作者关键词
        if search_query.author_keyword and search_query.author_keyword.strip():
            author_pattern = f"%{search_query.author_keyword.strip()}%"
            query = query.filter(Book.author.like(author_pattern))
        
        # 分类过滤
        if search_query.category_id is not None:
            query = query.filter(Book.category_id == search_query.category_id)
        
        # 标签过滤（需要关联查询）
        if search_query.tag_ids:
            # 书籍必须拥有所有指定的标签
            for tag_id in search_query.tag_ids:
                subquery = self.session.query(book_tag.c.book_id).filter(
                    book_tag.c.tag_id == tag_id
                ).subquery()
                query = query.filter(Book.id.in_(subquery))
        
        # 文件格式过滤
        if search_query.file_format:
            query = query.filter(Book.file_format == search_query.file_format)
        
        # 最低评分过滤
        if search_query.rating_min is not None:
            query = query.filter(Book.rating >= search_query.rating_min)
        
        # 收藏过滤
        if search_query.is_favorite is not None:
            query = query.filter(Book.is_favorite == search_query.is_favorite)
        
        # 日期范围过滤
        if search_query.date_from:
            query = query.filter(Book.import_date >= search_query.date_from)
        if search_query.date_to:
            query = query.filter(Book.import_date <= search_query.date_to)
        
        # 计算总数
        total = query.count()
        
        # 排序
        if sort_by == 'date':
            query = query.order_by(desc(Book.import_date))
        elif sort_by == 'title':
            query = query.order_by(Book.title)
        elif sort_by == 'rating':
            query = query.order_by(desc(Book.rating), desc(Book.import_date))
        else:
            # 默认按相关度（这里简化为导入日期）
            query = query.order_by(desc(Book.import_date))
        
        # 分页
        offset = (page - 1) * page_size
        books = query.offset(offset).limit(page_size).all()
        
        # 转换为SearchResult
        results = []
        keyword = search_query.keyword or search_query.title_keyword or search_query.author_keyword
        
        for book in books:
            result = self._create_search_result(book, keyword)
            results.append(result)
        
        return results, total
    
    # ========== 全文内容检索 ==========
    
    def fulltext_search(self, keyword: str, page: int = 1,
                        page_size: int = 20) -> Tuple[List[SearchResult], int]:
        """
        全文内容检索
        
        在书籍的全文内容中搜索关键词。
        注意：此功能需要书籍已提取全文内容。
        
        参数:
            keyword: 搜索关键词
            page: 页码
            page_size: 每页大小
            
        返回:
            (检索结果列表, 总记录数)
        """
        if not keyword or not keyword.strip():
            return [], 0
        
        keyword = keyword.strip()
        
        # 简单实现：在数据库中搜索description字段
        # 实际项目中应该使用专门的全文检索引擎如Whoosh或Elasticsearch
        
        # 构建查询
        query = self.session.query(Book).filter(Book.is_archived == False)
        
        # 在描述中搜索
        keyword_pattern = f"%{keyword}%"
        query = query.filter(
            or_(
                Book.description.like(keyword_pattern),
                Book.title.like(keyword_pattern),
                Book.author.like(keyword_pattern)
            )
        )
        
        # 计算总数
        total = query.count()
        
        # 排序
        query = query.order_by(desc(Book.import_date))
        
        # 分页
        offset = (page - 1) * page_size
        books = query.offset(offset).limit(page_size).all()
        
        # 转换为SearchResult
        results = []
        for book in books:
            result = self._create_search_result(book, keyword)
            results.append(result)
        
        return results, total
    
    # ========== 搜索建议 ==========
    
    def get_search_suggestions(self, keyword: str, limit: int = 10) -> Dict[str, List[str]]:
        """
        获取搜索建议
        
        根据输入的关键词前缀，提供书名、作者、标签的建议。
        
        参数:
            keyword: 关键词前缀
            limit: 每个类别最多返回的数量
            
        返回:
            字典，包含 'books', 'authors', 'tags' 三个列表
        """
        if not keyword or not keyword.strip():
            return {'books': [], 'authors': [], 'tags': []}
        
        keyword = keyword.strip()
        keyword_pattern = f"{keyword}%"
        
        suggestions = {
            'books': [],
            'authors': [],
            'tags': []
        }
        
        # 书名建议
        books = self.session.query(Book.title).filter(
            Book.title.like(keyword_pattern),
            Book.is_archived == False
        ).distinct().limit(limit).all()
        suggestions['books'] = [b.title for b in books if b.title]
        
        # 作者建议
        authors = self.session.query(Book.author).filter(
            Book.author.like(keyword_pattern),
            Book.is_archived == False
        ).distinct().limit(limit).all()
        suggestions['authors'] = [a.author for a in authors if a.author]
        
        # 标签建议
        tags = self.session.query(Tag.name).filter(
            Tag.name.like(keyword_pattern)
        ).distinct().limit(limit).all()
        suggestions['tags'] = [t.name for t in tags if t.name]
        
        return suggestions
    
    # ========== 热门搜索 ==========
    
    def get_hot_keywords(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取热门搜索关键词
        
        基于书籍标题、作者、标签中的高频词汇。
        
        参数:
            limit: 返回数量限制
            
        返回:
            热门关键词列表，包含词和计数
        """
        # 简单实现：返回使用最多的标签
        tags = self.session.query(Tag.name, Tag.use_count).filter(
            Tag.use_count > 0
        ).order_by(
            desc(Tag.use_count)
        ).limit(limit).all()
        
        return [
            {'keyword': tag.name, 'count': tag.use_count}
            for tag in tags
        ]
    
    # ========== 私有方法 ==========
    
    def _create_search_result(self, book: Book, keyword: Optional[str] = None) -> SearchResult:
        """
        创建检索结果对象
        
        参数:
            book: 书籍对象
            keyword: 搜索关键词（用于高亮）
            
        返回:
            SearchResult对象
        """
        result = SearchResult(book=book)
        
        # 计算简单的相关度评分
        score = 0.0
        matched_fields = []
        
        if keyword:
            keyword_lower = keyword.lower()
            
            # 检查书名
            if book.title and keyword_lower in book.title.lower():
                score += 10.0
                matched_fields.append('title')
            
            # 检查作者
            if book.author and keyword_lower in book.author.lower():
                score += 5.0
                matched_fields.append('author')
            
            # 检查描述
            if book.description and keyword_lower in book.description.lower():
                score += 3.0
                matched_fields.append('description')
            
            # 生成高亮片段
            result.highlights = self._generate_highlights(book, keyword)
        
        result.score = score
        result.matched_fields = matched_fields
        
        return result
    
    def _generate_highlights(self, book: Book, keyword: str, 
                              max_length: int = 200) -> List[str]:
        """
        生成检索高亮片段
        
        从书籍信息中提取包含关键词的上下文片段。
        
        参数:
            book: 书籍对象
            keyword: 关键词
            max_length: 最大长度
            
        返回:
            高亮片段列表
        """
        highlights = []
        keyword_lower = keyword.lower()
        
        # 检查书名
        if book.title and keyword_lower in book.title.lower():
            highlighted = self._highlight_text(book.title, keyword)
            highlights.append(f"书名: {highlighted}")
        
        # 检查作者
        if book.author and keyword_lower in book.author.lower():
            highlighted = self._highlight_text(book.author, keyword)
            highlights.append(f"作者: {highlighted}")
        
        # 检查描述
        if book.description and keyword_lower in book.description.lower():
            # 提取包含关键词的句子
            sentences = self._extract_sentences_with_keyword(book.description, keyword, max_length)
            for sent in sentences:
                highlighted = self._highlight_text(sent, keyword)
                highlights.append(highlighted)
        
        return highlights
    
    def _highlight_text(self, text: str, keyword: str) -> str:
        """
        高亮文本中的关键词
        
        使用简单的标记方式（实际项目中可能使用HTML标签）。
        
        参数:
            text: 原始文本
            keyword: 关键词
            
        返回:
            高亮后的文本
        """
        # 简单实现：用【】包裹关键词
        # 不区分大小写替换
        pattern = re.compile(re.escape(keyword), re.IGNORECASE)
        return pattern.sub(lambda m: f"【{m.group()}】", text)
    
    def _extract_sentences_with_keyword(self, text: str, keyword: str, 
                                          max_length: int = 200) -> List[str]:
        """
        从文本中提取包含关键词的句子/片段
        
        参数:
            text: 原始文本
            keyword: 关键词
            max_length: 每个片段的最大长度
            
        返回:
            包含关键词的片段列表
        """
        if not text:
            return []
        
        keyword_lower = keyword.lower()
        text_lower = text.lower()
        
        # 查找关键词所有出现位置
        positions = []
        start = 0
        while True:
            pos = text_lower.find(keyword_lower, start)
            if pos == -1:
                break
            positions.append(pos)
            start = pos + 1
        
        if not positions:
            return []
        
        # 提取每个关键词周围的上下文
        fragments = []
        half_context = max_length // 2
        
        for pos in positions:
            # 计算片段的起始和结束位置
            start = max(0, pos - half_context)
            end = min(len(text), pos + len(keyword) + half_context)
            
            # 调整到完整的单词/句子边界
            if start > 0:
                # 向前找最近的空格或标点
                while start > 0 and not text[start - 1] in ' .,!?。，！？':
                    start -= 1
            
            if end < len(text):
                # 向后找最近的空格或标点
                while end < len(text) and not text[end] in ' .,!?。，！？':
                    end += 1
            
            fragment = text[start:end].strip()
            
            # 添加省略号
            if start > 0:
                fragment = '...' + fragment
            if end < len(text):
                fragment = fragment + '...'
            
            fragments.append(fragment)
        
        # 去重
        unique_fragments = []
        seen = set()
        for frag in fragments:
            if frag not in seen:
                seen.add(frag)
                unique_fragments.append(frag)
        
        return unique_fragments[:3]  # 最多返回3个片段
    
    # ========== Whoosh全文检索（可选） ==========
    
    def _init_whoosh_index(self):
        """
        初始化Whoosh检索索引
        
        如果Whoosh库可用，创建或打开检索索引。
        """
        if not self._whoosh_available:
            return
        
        try:
            from whoosh.index import create_in, open_dir
            from whoosh.fields import Schema, TEXT, ID, STORED, NUMERIC, DATETIME
            from whoosh.analysis import StemmingAnalyzer
            
            # 确保索引目录存在
            self._index_dir.mkdir(parents=True, exist_ok=True)
            
            # 检查索引是否已存在
            if not os.listdir(self._index_dir):
                # 创建新索引
                schema = Schema(
                    id=ID(stored=True, unique=True),
                    title=TEXT(stored=True, analyzer=StemmingAnalyzer()),
                    author=TEXT(stored=True, analyzer=StemmingAnalyzer()),
                    description=TEXT(stored=True, analyzer=StemmingAnalyzer()),
                    content=TEXT(analyzer=StemmingAnalyzer()),
                    file_format=ID(stored=True),
                    category_id=NUMERIC(stored=True),
                    import_date=DATETIME(stored=True),
                    rating=NUMERIC(stored=True)
                )
                
                self._index = create_in(str(self._index_dir), schema)
            else:
                # 打开现有索引
                self._index = open_dir(str(self._index_dir))
                
        except Exception:
            self._index = None
    
    def index_book(self, book: Book):
        """
        将书籍添加到全文检索索引
        
        参数:
            book: 书籍对象
        """
        if not self._whoosh_available:
            return
        
        try:
            writer = self._index.writer()
            writer.add_document(
                id=str(book.id),
                title=book.title or '',
                author=book.author or '',
                description=book.description or '',
                file_format=book.file_format or '',
                category_id=book.category_id,
                import_date=book.import_date,
                rating=book.rating
            )
            writer.commit()
        except Exception:
            pass
    
    def rebuild_index(self):
        """
        重建全文检索索引
        
        遍历所有书籍，重新构建索引。
        """
        if not self._whoosh_available:
            return
        
        # 删除旧索引
        import shutil
        if self._index_dir.exists():
            shutil.rmtree(self._index_dir)
        
        # 重新初始化
        self._init_whoosh_index()
        
        # 索引所有书籍
        books = self.session.query(Book).filter(Book.is_archived == False).all()
        for book in books:
            self.index_book(book)
