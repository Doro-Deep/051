#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
阅读进度管理器模块

功能说明：
    - 记录阅读进度
    - 恢复阅读位置
    - 阅读历史记录
    - 阅读时长统计
    - 阅读完成标记

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, func, desc

from database.models import ReadingProgress, Book, User


class ReadingManager:
    """
    阅读进度管理器类
    
    负责阅读进度的记录、查询和统计。
    
    每个用户对每本书有独立的阅读进度记录。
    
    属性:
        session: 数据库会话
    """
    
    def __init__(self, session: Session):
        """
        初始化阅读进度管理器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
    
    # ========== 阅读进度管理 ==========
    
    def get_or_create_progress(self, user_id: int, book_id: int) -> ReadingProgress:
        """
        获取或创建阅读进度记录
        
        如果用户对该书还没有阅读记录，则创建新记录。
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            ReadingProgress对象
        """
        # 查找现有记录
        progress = self.session.query(ReadingProgress).filter(
            ReadingProgress.user_id == user_id,
            ReadingProgress.book_id == book_id
        ).first()
        
        if progress:
            return progress
        
        # 创建新记录
        # 获取书籍总页数
        book = self.session.query(Book).filter_by(id=book_id).first()
        total_pages = book.page_count if book else None
        
        progress = ReadingProgress(
            user_id=user_id,
            book_id=book_id,
            current_page=0,
            progress_percent=0.0,
            total_pages=total_pages,
            is_completed=False,
            read_duration=0
        )
        
        self.session.add(progress)
        self.session.commit()
        
        return progress
    
    def update_progress(self, user_id: int, book_id: int, current_page: int = None,
                        progress_percent: float = None, last_read_position: str = None,
                        read_duration_add: int = None) -> bool:
        """
        更新阅读进度
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            current_page: 当前页码
            progress_percent: 阅读进度百分比（0-100）
            last_read_position: 最后阅读位置（用于精确定位）
            read_duration_add: 新增阅读时长（秒）
            
        返回:
            布尔值，表示是否成功
        """
        progress = self.get_or_create_progress(user_id, book_id)
        
        # 更新页码
        if current_page is not None:
            progress.current_page = max(0, current_page)
        
        # 更新进度百分比
        if progress_percent is not None:
            progress.progress_percent = max(0.0, min(100.0, progress_percent))
        elif current_page is not None and progress.total_pages:
            # 根据页码计算百分比
            progress.progress_percent = (current_page / progress.total_pages) * 100
        
        # 更新阅读位置
        if last_read_position:
            progress.last_read_position = last_read_position
        
        # 更新阅读时长
        if read_duration_add and read_duration_add > 0:
            progress.read_duration += read_duration_add
        
        # 更新最后阅读时间
        progress.last_read_at = datetime.now()
        progress.updated_at = datetime.now()
        
        # 检查是否完成（进度超过95%）
        if progress.progress_percent >= 95.0 and not progress.is_completed:
            progress.is_completed = True
        
        # 更新书籍的阅读统计
        self._update_book_read_stats(book_id)
        
        self.session.commit()
        
        return True
    
    def get_progress(self, user_id: int, book_id: int) -> Optional[ReadingProgress]:
        """
        获取用户对某本书的阅读进度
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            ReadingProgress对象，如果不存在返回None
        """
        return self.session.query(ReadingProgress).filter(
            ReadingProgress.user_id == user_id,
            ReadingProgress.book_id == book_id
        ).first()
    
    def delete_progress(self, user_id: int, book_id: int) -> bool:
        """
        删除阅读进度记录
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值，表示是否成功
        """
        progress = self.get_progress(user_id, book_id)
        if not progress:
            return False
        
        self.session.delete(progress)
        self.session.commit()
        
        return True
    
    # ========== 阅读历史 ==========
    
    def get_recent_books(self, user_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取用户最近阅读的书籍
        
        参数:
            user_id: 用户ID
            limit: 返回数量限制
            
        返回:
            字典列表，包含书籍信息和阅读进度
        """
        # 查询最近阅读的进度记录
        progresses = self.session.query(ReadingProgress).filter(
            ReadingProgress.user_id == user_id
        ).order_by(
            desc(ReadingProgress.last_read_at)
        ).limit(limit).all()
        
        results = []
        for progress in progresses:
            book = self.session.query(Book).filter_by(id=progress.book_id).first()
            if book:
                results.append({
                    'book': book,
                    'progress': progress,
                    'progress_display': self._format_progress(progress)
                })
        
        return results
    
    def get_reading_history(self, user_id: int, page: int = 1,
                            page_size: int = 20) -> Tuple[List[Dict[str, Any]], int]:
        """
        获取用户的阅读历史（分页）
        
        参数:
            user_id: 用户ID
            page: 页码
            page_size: 每页大小
            
        返回:
            (历史记录列表, 总记录数)
        """
        query = self.session.query(ReadingProgress).filter(
            ReadingProgress.user_id == user_id
        ).order_by(
            desc(ReadingProgress.last_read_at)
        )
        
        # 计算总数
        total = query.count()
        
        # 分页
        offset = (page - 1) * page_size
        progresses = query.offset(offset).limit(page_size).all()
        
        results = []
        for progress in progresses:
            book = self.session.query(Book).filter_by(id=progress.book_id).first()
            if book:
                results.append({
                    'book': book,
                    'progress': progress,
                    'progress_display': self._format_progress(progress),
                    'duration_display': self._format_duration(progress.read_duration)
                })
        
        return results, total
    
    def get_completed_books(self, user_id: int, page: int = 1,
                             page_size: int = 20) -> Tuple[List[Dict[str, Any]], int]:
        """
        获取用户已读完的书籍
        
        参数:
            user_id: 用户ID
            page: 页码
            page_size: 每页大小
            
        返回:
            (已读书籍列表, 总记录数)
        """
        query = self.session.query(ReadingProgress).filter(
            ReadingProgress.user_id == user_id,
            ReadingProgress.is_completed == True
        ).order_by(
            desc(ReadingProgress.last_read_at)
        )
        
        total = query.count()
        
        offset = (page - 1) * page_size
        progresses = query.offset(offset).limit(page_size).all()
        
        results = []
        for progress in progresses:
            book = self.session.query(Book).filter_by(id=progress.book_id).first()
            if book:
                results.append({
                    'book': book,
                    'progress': progress,
                    'completed_at': progress.last_read_at,
                    'total_duration': progress.read_duration
                })
        
        return results, total
    
    # ========== 阅读统计 ==========
    
    def get_reading_stats(self, user_id: int) -> Dict[str, Any]:
        """
        获取用户的阅读统计信息
        
        参数:
            user_id: 用户ID
            
        返回:
            统计信息字典
        """
        # 基础统计
        total_books = self.session.query(ReadingProgress).filter(
            ReadingProgress.user_id == user_id
        ).count()
        
        completed_books = self.session.query(ReadingProgress).filter(
            ReadingProgress.user_id == user_id,
            ReadingProgress.is_completed == True
        ).count()
        
        # 总阅读时长
        total_duration = self.session.query(
            func.sum(ReadingProgress.read_duration)
        ).filter(
            ReadingProgress.user_id == user_id
        ).scalar() or 0
        
        # 本周阅读时长
        week_ago = datetime.now() - timedelta(days=7)
        week_duration = self.session.query(
            func.sum(ReadingProgress.read_duration)
        ).filter(
            ReadingProgress.user_id == user_id,
            ReadingProgress.last_read_at >= week_ago
        ).scalar() or 0
        
        # 本月阅读时长
        month_ago = datetime.now() - timedelta(days=30)
        month_duration = self.session.query(
            func.sum(ReadingProgress.read_duration)
        ).filter(
            ReadingProgress.user_id == user_id,
            ReadingProgress.last_read_at >= month_ago
        ).scalar() or 0
        
        # 正在阅读的书籍（进度>0且<100%）
        reading_books = self.session.query(ReadingProgress).filter(
            ReadingProgress.user_id == user_id,
            ReadingProgress.progress_percent > 0,
            ReadingProgress.progress_percent < 100,
            ReadingProgress.is_completed == False
        ).count()
        
        return {
            'user_id': user_id,
            'total_books': total_books,
            'completed_books': completed_books,
            'reading_books': reading_books,
            'not_started_books': total_books - completed_books - reading_books,
            'total_duration': total_duration,
            'total_duration_display': self._format_duration(total_duration),
            'week_duration': week_duration,
            'week_duration_display': self._format_duration(week_duration),
            'month_duration': month_duration,
            'month_duration_display': self._format_duration(month_duration),
            'completion_rate': round(completed_books / total_books * 100, 1) if total_books > 0 else 0
        }
    
    def get_daily_reading_stats(self, user_id: int, days: int = 30) -> List[Dict[str, Any]]:
        """
        获取每日阅读统计（用于图表）
        
        参数:
            user_id: 用户ID
            days: 统计天数
            
        返回:
            每日统计列表
        """
        # 这是一个简化实现
        # 实际项目中可能需要单独的阅读记录表
        
        results = []
        end_date = datetime.now().date()
        
        for i in range(days):
            date = end_date - timedelta(days=i)
            
            # 简化：假设每天的阅读时长是随机的
            # 实际项目中应该从数据库查询
            results.append({
                'date': date.isoformat(),
                'duration': 0,  # 简化，实际需要查询
                'pages': 0
            })
        
        return list(reversed(results))  # 按日期正序排列
    
    # ========== 批量操作 ==========
    
    def mark_as_completed(self, user_id: int, book_id: int) -> bool:
        """
        标记书籍为已读完
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值
        """
        progress = self.get_or_create_progress(user_id, book_id)
        progress.is_completed = True
        progress.progress_percent = 100.0
        
        if progress.total_pages:
            progress.current_page = progress.total_pages
        
        progress.updated_at = datetime.now()
        
        self.session.commit()
        
        return True
    
    def mark_as_uncompleted(self, user_id: int, book_id: int) -> bool:
        """
        标记书籍为未读完
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值
        """
        progress = self.get_progress(user_id, book_id)
        if not progress:
            return False
        
        progress.is_completed = False
        progress.updated_at = datetime.now()
        
        self.session.commit()
        
        return True
    
    def reset_progress(self, user_id: int, book_id: int) -> bool:
        """
        重置阅读进度
        
        参数:
            user_id: 用户ID
            book_id: 书籍ID
            
        返回:
            布尔值
        """
        progress = self.get_progress(user_id, book_id)
        if not progress:
            return False
        
        progress.current_page = 0
        progress.progress_percent = 0.0
        progress.is_completed = False
        progress.last_read_position = None
        progress.updated_at = datetime.now()
        
        self.session.commit()
        
        return True
    
    # ========== 私有方法 ==========
    
    def _update_book_read_stats(self, book_id: int):
        """
        更新书籍的阅读统计
        
        更新书籍的阅读次数和最后阅读时间。
        
        参数:
            book_id: 书籍ID
        """
        book = self.session.query(Book).filter_by(id=book_id).first()
        if not book:
            return
        
        # 增加阅读次数
        book.read_count += 1
        book.last_read_date = datetime.now()
    
    def _format_progress(self, progress: ReadingProgress) -> str:
        """
        格式化阅读进度显示
        
        参数:
            progress: ReadingProgress对象
            
        返回:
            格式化的进度字符串，如 "第50页 (25%)"
        """
        parts = []
        
        if progress.current_page > 0:
            if progress.total_pages:
                parts.append(f"第 {progress.current_page}/{progress.total_pages} 页")
            else:
                parts.append(f"第 {progress.current_page} 页")
        
        if progress.progress_percent > 0:
            parts.append(f"{progress.progress_percent:.1f}%")
        
        if progress.is_completed:
            parts.append("【已读完】")
        
        return " ".join(parts) if parts else "未开始阅读"
    
    def _format_duration(self, seconds: int) -> str:
        """
        格式化时长显示
        
        参数:
            seconds: 秒数
            
        返回:
            格式化的时长字符串，如 "2小时30分钟"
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
        
        return "".join(parts) if parts else "不到1分钟"
    
    # ========== 全局统计 ==========
    
    def get_global_reading_stats(self) -> Dict[str, Any]:
        """
        获取全局阅读统计（管理员功能）
        
        返回:
            统计信息字典
        """
        # 总阅读记录数
        total_records = self.session.query(ReadingProgress).count()
        
        # 已读完的书籍数
        completed_records = self.session.query(ReadingProgress).filter(
            ReadingProgress.is_completed == True
        ).count()
        
        # 总阅读时长
        total_duration = self.session.query(
            func.sum(ReadingProgress.read_duration)
        ).scalar() or 0
        
        # 活跃用户数（有阅读记录的用户）
        active_users = self.session.query(
            func.count(func.distinct(ReadingProgress.user_id))
        ).scalar() or 0
        
        return {
            'total_records': total_records,
            'completed_records': completed_records,
            'completion_rate': round(completed_records / total_records * 100, 1) if total_records > 0 else 0,
            'total_duration': total_duration,
            'total_duration_display': self._format_duration(total_duration),
            'active_users': active_users
        }
