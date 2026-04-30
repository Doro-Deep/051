#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
统计分析管理器模块

功能说明：
    - 库数据统计分析
    - 分类统计
    - 格式统计
    - 阅读统计
    - 趋势分析
    - 数据导出

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import json
import csv
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, and_, case, extract

from config import config
from database.models import Book, Category, Tag, ReadingProgress, User, book_tag, book_collection


class StatsManager:
    """
    统计分析管理器类
    
    提供各类统计分析功能，包括：
    - 基础统计（书籍总数、分类数、标签数等）
    - 分类统计（按分类分布）
    - 格式统计（按文件格式分布）
    - 阅读统计（阅读进度、时长等）
    - 趋势分析（导入趋势、阅读趋势）
    
    属性:
        session: 数据库会话
    """
    
    def __init__(self, session: Session):
        """
        初始化统计分析管理器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
    
    # ========== 基础统计 ==========
    
    def get_basic_stats(self) -> Dict[str, Any]:
        """
        获取基础统计信息
        
        返回:
            基础统计字典
        """
        # 书籍总数
        total_books = self.session.query(func.count(Book.id)).scalar() or 0
        active_books = self.session.query(func.count(Book.id)).filter(
            Book.is_archived == False
        ).scalar() or 0
        archived_books = total_books - active_books
        
        # 分类总数
        total_categories = self.session.query(func.count(Category.id)).scalar() or 0
        
        # 标签总数
        total_tags = self.session.query(func.count(Tag.id)).scalar() or 0
        used_tags = self.session.query(func.count(Tag.id)).filter(
            Tag.use_count > 0
        ).scalar() or 0
        
        # 用户总数
        total_users = self.session.query(func.count(User.id)).scalar() or 0
        active_users = self.session.query(func.count(User.id)).filter(
            User.is_active == True
        ).scalar() or 0
        
        # 收藏总数
        total_collections = self.session.execute(book_collection.select()).rowcount
        
        # 阅读记录总数
        total_reading_progress = self.session.query(func.count(ReadingProgress.id)).scalar() or 0
        
        # 总文件大小
        total_size = self.session.query(func.sum(Book.file_size)).scalar() or 0
        
        # 总字数
        total_words = self.session.query(func.sum(Book.word_count)).filter(
            Book.word_count > 0
        ).scalar() or 0
        
        return {
            'total_books': total_books,
            'active_books': active_books,
            'archived_books': archived_books,
            'total_categories': total_categories,
            'total_tags': total_tags,
            'used_tags': used_tags,
            'total_users': total_users,
            'active_users': active_users,
            'total_collections': total_collections,
            'total_reading_progress': total_reading_progress,
            'total_size_bytes': total_size,
            'total_size_display': self._format_file_size(total_size),
            'total_words': total_words,
            'total_words_display': self._format_word_count(total_words)
        }
    
    # ========== 分类统计 ==========
    
    def get_category_stats(self, include_empty: bool = False) -> List[Dict[str, Any]]:
        """
        获取分类统计（按书籍数量排序）
        
        参数:
            include_empty: 是否包含没有书籍的分类
            
        返回:
            分类统计列表
        """
        # 查询每个分类的书籍数量
        query = self.session.query(
            Category.id,
            Category.name,
            Category.description,
            Category.parent_id,
            func.count(Book.id).label('book_count')
        ).outerjoin(
            Book, Category.id == Book.category_id
        ).filter(
            or_(Book.is_archived == False, Book.id.is_(None))
        ).group_by(
            Category.id
        ).order_by(
            desc('book_count'),
            Category.sort_order
        )
        
        results = query.all()
        
        stats = []
        for row in results:
            if not include_empty and row.book_count == 0:
                continue
            
            stats.append({
                'category_id': row.id,
                'category_name': row.name,
                'description': row.description,
                'parent_id': row.parent_id,
                'book_count': row.book_count
            })
        
        return stats
    
    def get_category_tree_stats(self) -> List[Dict[str, Any]]:
        """
        获取分类树结构的统计（包含子分类汇总）
        
        返回:
            嵌套的分类统计列表
        """
        # 获取所有分类
        categories = self.session.query(Category).order_by(
            Category.sort_order, Category.id
        ).all()
        
        # 构建ID到分类的映射
        id_to_category = {cat.id: cat for cat in categories}
        
        # 构建树形结构
        def build_tree(parent_id=None):
            tree = []
            for cat in categories:
                if cat.parent_id == parent_id:
                    # 计算该分类及所有子分类的书籍总数
                    total_books = self._get_category_total_books(cat.id, id_to_category)
                    
                    # 直接子分类的书籍数
                    direct_books = self.session.query(func.count(Book.id)).filter(
                        Book.category_id == cat.id,
                        Book.is_archived == False
                    ).scalar() or 0
                    
                    node = {
                        'category_id': cat.id,
                        'category_name': cat.name,
                        'description': cat.description,
                        'sort_order': cat.sort_order,
                        'direct_book_count': direct_books,
                        'total_book_count': total_books,
                        'children': build_tree(cat.id)
                    }
                    tree.append(node)
            return tree
        
        return build_tree(None)
    
    def _get_category_total_books(self, category_id: int, 
                                   id_to_category: Dict[int, Category]) -> int:
        """
        递归计算分类及其所有子分类的书籍总数
        
        参数:
            category_id: 分类ID
            id_to_category: ID到分类的映射
            
        返回:
            书籍总数
        """
        # 直接书籍数
        direct_count = self.session.query(func.count(Book.id)).filter(
            Book.category_id == category_id,
            Book.is_archived == False
        ).scalar() or 0
        
        # 子分类书籍数
        children_count = 0
        for cat in id_to_category.values():
            if cat.parent_id == category_id:
                children_count += self._get_category_total_books(cat.id, id_to_category)
        
        return direct_count + children_count
    
    # ========== 格式统计 ==========
    
    def get_format_stats(self) -> List[Dict[str, Any]]:
        """
        获取按文件格式的统计
        
        返回:
            格式统计列表
        """
        # 查询每种格式的书籍数量和总大小
        query = self.session.query(
            Book.file_format,
            func.count(Book.id).label('book_count'),
            func.sum(Book.file_size).label('total_size')
        ).filter(
            Book.is_archived == False
        ).group_by(
            Book.file_format
        ).order_by(
            desc('book_count')
        )
        
        results = query.all()
        
        stats = []
        total_count = 0
        total_size = 0
        
        for row in results:
            book_count = row.book_count or 0
            size = row.total_size or 0
            
            total_count += book_count
            total_size += size
            
            stats.append({
                'format': row.file_format or 'unknown',
                'format_name': config.SUPPORTED_FORMATS.get(
                    f'.{row.file_format}' if row.file_format else '',
                    row.file_format or '未知格式'
                ),
                'book_count': book_count,
                'total_size_bytes': size,
                'total_size_display': self._format_file_size(size),
                'percentage': 0.0  # 稍后计算
            })
        
        # 计算百分比
        for stat in stats:
            if total_count > 0:
                stat['percentage'] = round(stat['book_count'] / total_count * 100, 1)
        
        return stats
    
    # ========== 标签统计 ==========
    
    def get_tag_stats(self, limit: int = 20) -> List[Dict[str, Any]]:
        """
        获取标签统计（按使用次数排序）
        
        参数:
            limit: 返回数量限制
            
        返回:
            标签统计列表
        """
        query = self.session.query(Tag).filter(
            Tag.use_count > 0
        ).order_by(
            desc(Tag.use_count),
            Tag.name
        ).limit(limit)
        
        tags = query.all()
        
        stats = []
        for tag in tags:
            stats.append({
                'tag_id': tag.id,
                'tag_name': tag.name,
                'description': tag.description,
                'color': tag.color,
                'use_count': tag.use_count
            })
        
        return stats
    
    def get_tag_cloud(self, max_count: int = 50) -> List[Dict[str, Any]]:
        """
        获取标签云数据
        
        参数:
            max_count: 最大返回数量
            
        返回:
            标签云数据列表，包含权重信息
        """
        tags = self.session.query(Tag).filter(
            Tag.use_count > 0
        ).order_by(
            desc(Tag.use_count)
        ).limit(max_count).all()
        
        if not tags:
            return []
        
        # 计算最大和最小使用次数
        max_use = max(tag.use_count for tag in tags)
        min_use = min(tag.use_count for tag in tags)
        
        cloud_data = []
        for tag in tags:
            # 计算权重（1-5级，用于字体大小）
            if max_use == min_use:
                weight = 3
            else:
                weight = int(1 + (tag.use_count - min_use) / (max_use - min_use) * 4)
            
            cloud_data.append({
                'tag_id': tag.id,
                'tag_name': tag.name,
                'use_count': tag.use_count,
                'weight': weight,
                'color': tag.color
            })
        
        return cloud_data
    
    # ========== 阅读统计 ==========
    
    def get_reading_stats(self) -> Dict[str, Any]:
        """
        获取阅读统计信息
        
        返回:
            阅读统计字典
        """
        # 总阅读记录数
        total_progress = self.session.query(func.count(ReadingProgress.id)).scalar() or 0
        
        # 已完成的阅读记录
        completed_progress = self.session.query(func.count(ReadingProgress.id)).filter(
            ReadingProgress.is_completed == True
        ).scalar() or 0
        
        # 进行中的阅读记录
        in_progress = self.session.query(func.count(ReadingProgress.id)).filter(
            ReadingProgress.is_completed == False,
            ReadingProgress.progress_percent > 0
        ).scalar() or 0
        
        # 总阅读时长
        total_duration = self.session.query(
            func.sum(ReadingProgress.read_duration)
        ).scalar() or 0
        
        # 平均阅读进度
        avg_progress = self.session.query(
            func.avg(ReadingProgress.progress_percent)
        ).filter(
            ReadingProgress.progress_percent > 0
        ).scalar() or 0
        
        # 最近30天的阅读统计
        month_ago = datetime.now() - timedelta(days=30)
        month_duration = self.session.query(
            func.sum(ReadingProgress.read_duration)
        ).filter(
            ReadingProgress.last_read_at >= month_ago
        ).scalar() or 0
        
        return {
            'total_reading_records': total_progress,
            'completed_books': completed_progress,
            'in_progress_books': in_progress,
            'not_started_books': total_progress - completed_progress - in_progress,
            'completion_rate': round(completed_progress / total_progress * 100, 1) if total_progress > 0 else 0,
            'total_duration_seconds': total_duration,
            'total_duration_display': self._format_duration(total_duration),
            'month_duration_seconds': month_duration,
            'month_duration_display': self._format_duration(month_duration),
            'average_progress_percent': round(avg_progress, 1)
        }
    
    def get_user_reading_ranking(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取用户阅读排行榜（按阅读时长）
        
        参数:
            limit: 返回数量限制
            
        返回:
            用户排行榜列表
        """
        query = self.session.query(
            User.id,
            User.username,
            User.nickname,
            func.sum(ReadingProgress.read_duration).label('total_duration'),
            func.count(ReadingProgress.id).label('book_count')
        ).join(
            ReadingProgress, User.id == ReadingProgress.user_id
        ).filter(
            User.is_active == True
        ).group_by(
            User.id
        ).order_by(
            desc('total_duration')
        ).limit(limit)
        
        results = query.all()
        
        ranking = []
        for i, row in enumerate(results, 1):
            ranking.append({
                'rank': i,
                'user_id': row.id,
                'username': row.username,
                'nickname': row.nickname,
                'total_duration_seconds': row.total_duration or 0,
                'total_duration_display': self._format_duration(row.total_duration or 0),
                'book_count': row.book_count or 0
            })
        
        return ranking
    
    # ========== 趋势分析 ==========
    
    def get_import_trend(self, days: int = 30) -> List[Dict[str, Any]]:
        """
        获取书籍导入趋势（按天统计）
        
        参数:
            days: 统计天数
            
        返回:
            每日导入统计列表
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        # 按日期分组统计
        # SQLite的日期处理
        results = []
        
        # 生成日期范围
        for i in range(days):
            date = end_date - timedelta(days=i)
            date_start = datetime(date.year, date.month, date.day)
            date_end = date_start + timedelta(days=1)
            
            count = self.session.query(func.count(Book.id)).filter(
                Book.import_date >= date_start,
                Book.import_date < date_end
            ).scalar() or 0
            
            results.append({
                'date': date.strftime('%Y-%m-%d'),
                'book_count': count
            })
        
        # 按日期正序排列
        return list(reversed(results))
    
    def get_monthly_stats(self, months: int = 12) -> List[Dict[str, Any]]:
        """
        获取月度统计
        
        参数:
            months: 统计月数
            
        返回:
            月度统计列表
        """
        end_date = datetime.now()
        
        results = []
        for i in range(months):
            # 计算月份
            month = end_date.month - i
            year = end_date.year
            
            while month <= 0:
                month += 12
                year -= 1
            
            # 该月的第一天和最后一天
            month_start = datetime(year, month, 1)
            if month == 12:
                month_end = datetime(year + 1, 1, 1)
            else:
                month_end = datetime(year, month + 1, 1)
            
            # 统计该月导入的书籍
            book_count = self.session.query(func.count(Book.id)).filter(
                Book.import_date >= month_start,
                Book.import_date < month_end
            ).scalar() or 0
            
            results.append({
                'year': year,
                'month': month,
                'month_label': f"{year}年{month}月",
                'book_count': book_count
            })
        
        return list(reversed(results))
    
    # ========== 用户统计 ==========
    
    def get_user_stats(self) -> Dict[str, Any]:
        """
        获取用户统计信息
        
        返回:
            用户统计字典
        """
        total_users = self.session.query(func.count(User.id)).scalar() or 0
        active_users = self.session.query(func.count(User.id)).filter(
            User.is_active == True
        ).scalar() or 0
        
        # 按权限级别统计
        permission_stats = {}
        for level, name in config.PERMISSION_NAMES.items():
            count = self.session.query(func.count(User.id)).filter(
                User.permission_level >= level,
                User.permission_level < level + 10 if level < 99 else 999
            ).scalar() or 0
            
            if count > 0:
                permission_stats[name] = count
        
        # 最近7天活跃用户（有登录记录）
        week_ago = datetime.now() - timedelta(days=7)
        recent_active = self.session.query(func.count(User.id)).filter(
            User.last_login >= week_ago
        ).scalar() or 0
        
        return {
            'total_users': total_users,
            'active_users': active_users,
            'inactive_users': total_users - active_users,
            'by_permission': permission_stats,
            'recent_active_users_7d': recent_active
        }
    
    # ========== 综合报表 ==========
    
    def get_dashboard_data(self) -> Dict[str, Any]:
        """
        获取仪表盘综合数据
        
        用于首页展示的综合统计数据。
        
        返回:
            仪表盘数据字典
        """
        basic = self.get_basic_stats()
        format_stats = self.get_format_stats()
        category_stats = self.get_category_stats(include_empty=False)
        reading_stats = self.get_reading_stats()
        import_trend = self.get_import_trend(days=7)
        popular_tags = self.get_tag_stats(limit=10)
        
        # 最近导入的书籍
        recent_books = self.session.query(Book).filter(
            Book.is_archived == False
        ).order_by(
            desc(Book.import_date)
        ).limit(10).all()
        
        # 最近阅读的书籍
        recent_reading = self.session.query(ReadingProgress).order_by(
            desc(ReadingProgress.last_read_at)
        ).limit(10).all()
        
        return {
            'basic_stats': basic,
            'format_stats': format_stats,
            'category_stats': category_stats[:10],  # 前10个分类
            'reading_stats': reading_stats,
            'import_trend_7d': import_trend,
            'popular_tags': popular_tags,
            'recent_books': recent_books,
            'recent_reading': recent_reading,
            'generated_at': datetime.now().isoformat()
        }
    
    # ========== 数据导出 ==========
    
    def export_to_json(self, output_path: str = None) -> str:
        """
        导出统计数据为JSON格式
        
        参数:
            output_path: 输出文件路径（None表示使用默认路径）
            
        返回:
            输出文件路径
        """
        data = {
            'basic_stats': self.get_basic_stats(),
            'category_stats': self.get_category_stats(),
            'format_stats': self.get_format_stats(),
            'tag_stats': self.get_tag_stats(limit=100),
            'reading_stats': self.get_reading_stats(),
            'user_stats': self.get_user_stats(),
            'exported_at': datetime.now().isoformat()
        }
        
        if output_path is None:
            output_dir = config.EXPORT_DIR
            output_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = str(output_dir / f"stats_{timestamp}.json")
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        
        return output_path
    
    def export_books_to_csv(self, output_path: str = None) -> str:
        """
        导出书籍列表为CSV格式
        
        参数:
            output_path: 输出文件路径
            
        返回:
            输出文件路径
        """
        if output_path is None:
            output_dir = config.EXPORT_DIR
            output_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = str(output_dir / f"books_{timestamp}.csv")
        
        # 查询所有书籍
        books = self.session.query(Book).order_by(Book.id).all()
        
        with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            
            # 写入表头
            writer.writerow([
                'ID', '书名', '作者', '出版社', '出版日期', 'ISBN',
                '格式', '文件大小', '页数', '字数', '语言',
                '评分', '是否收藏', '是否归档', '导入日期', '最后阅读日期'
            ])
            
            # 写入数据
            for book in books:
                writer.writerow([
                    book.id,
                    book.title or '',
                    book.author or '',
                    book.publisher or '',
                    book.publish_date or '',
                    book.isbn or '',
                    book.file_format or '',
                    book.get_file_size_display() if book.file_size else '',
                    book.page_count or '',
                    book.word_count or '',
                    book.language or '',
                    book.get_rating_display() if book.rating else '',
                    '是' if book.is_favorite else '否',
                    '是' if book.is_archived else '否',
                    book.import_date.strftime('%Y-%m-%d %H:%M:%S') if book.import_date else '',
                    book.last_read_date.strftime('%Y-%m-%d %H:%M:%S') if book.last_read_date else ''
                ])
        
        return output_path
    
    # ========== 私有方法 ==========
    
    def _format_file_size(self, size_bytes: int) -> str:
        """
        格式化文件大小显示
        
        参数:
            size_bytes: 字节数
            
        返回:
            格式化的字符串，如 "2.5 MB"
        """
        if size_bytes <= 0:
            return "0 B"
        
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        
        return f"{size_bytes:.1f} PB"
    
    def _format_word_count(self, count: int) -> str:
        """
        格式化字数显示
        
        参数:
            count: 字数
            
        返回:
            格式化的字符串，如 "12.5万字"
        """
        if count <= 0:
            return "0"
        
        if count >= 10000:
            return f"{count / 10000:.1f}万字"
        else:
            return f"{count}字"
    
    def _format_duration(self, seconds: int) -> str:
        """
        格式化时长显示
        
        参数:
            seconds: 秒数
            
        返回:
            格式化的字符串，如 "2小时30分钟"
        """
        if seconds <= 0:
            return "0分钟"
        
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        
        parts = []
        if hours > 0:
            parts.append(f"{hours}小时")
        if minutes > 0:
            parts.append(f"{minutes}分钟")
        
        if not parts:
            return "不到1分钟"
        
        return "".join(parts)
