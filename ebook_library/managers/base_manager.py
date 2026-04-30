#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
管理器基类模块

功能说明：
    - 统一的会话管理（上下文管理器）
    - 统一的权限检查装饰器
    - 统一的异常处理
    - 日志记录功能
    - 所有管理器的基类

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import traceback
import logging
from functools import wraps
from abc import ABC
from typing import Any, Callable, TypeVar, Optional, Dict, List
from contextlib import contextmanager

from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError

from config import config
from database.models import User


# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('EBookLibrary')


class PermissionError(Exception):
    """权限不足异常"""
    
    def __init__(self, message: str = "权限不足", required_level: int = 0,
                 user_level: int = 0):
        self.message = message
        self.required_level = required_level
        self.user_level = user_level
        super().__init__(self.message)


class DatabaseError(Exception):
    """数据库操作异常"""
    
    def __init__(self, message: str = "数据库操作失败", original_error: Exception = None):
        self.message = message
        self.original_error = original_error
        super().__init__(self.message)


class ValidationError(Exception):
    """数据验证异常"""
    
    def __init__(self, message: str = "数据验证失败", field: str = None):
        self.message = message
        self.field = field
        super().__init__(self.message)


T = TypeVar('T')


class BaseManager(ABC):
    """
    管理器基类
    
    所有功能管理器的基类，提供：
    1. 统一的会话管理
    2. 统一的权限检查
    3. 统一的异常处理
    4. 日志记录
    
    属性:
        _session_factory: 会话工厂函数
        _current_user: 当前操作的用户
        _logger: 日志记录器
    """
    
    # 权限级别常量
    PERMISSION_GUEST = 0
    PERMISSION_USER = 10
    PERMISSION_EDITOR = 20
    PERMISSION_ADMIN = 30
    PERMISSION_SUPERADMIN = 99
    
    def __init__(self, session_factory: Callable[[], Session], current_user: User = None):
        """
        初始化管理器
        
        参数:
            session_factory: 会话工厂函数，调用时返回新的Session
            current_user: 当前操作用户（可选）
        """
        self._session_factory = session_factory
        self._current_user = current_user
        self._logger = logging.getLogger(self.__class__.__name__)
    
    @property
    def current_user(self) -> Optional[User]:
        """获取当前用户"""
        return self._current_user
    
    @current_user.setter
    def current_user(self, user: Optional[User]):
        """设置当前用户"""
        self._current_user = user
    
    @contextmanager
    def get_session(self):
        """
        获取数据库会话（上下文管理器）
        
        使用方式：
            with self.get_session() as session:
                # 使用session进行操作
        
        确保会话正确关闭，异常自动回滚。
        """
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except IntegrityError as e:
            session.rollback()
            self._logger.error(f"数据完整性错误: {str(e)}")
            raise DatabaseError(f"数据操作失败: 数据已存在或约束冲突", e)
        except OperationalError as e:
            session.rollback()
            self._logger.error(f"数据库连接错误: {str(e)}")
            raise DatabaseError(f"数据库连接失败，请稍后重试", e)
        except SQLAlchemyError as e:
            session.rollback()
            self._logger.error(f"数据库错误: {str(e)}")
            raise DatabaseError(f"数据库操作失败", e)
        except Exception as e:
            session.rollback()
            self._logger.error(f"未知错误: {str(e)}\n{traceback.format_exc()}")
            raise
        finally:
            session.close()
    
    # ========== 权限检查方法 ==========
    
    def has_permission(self, required_level: int) -> bool:
        """
        检查当前用户是否拥有指定权限
        
        参数:
            required_level: 需要的权限级别
            
        返回:
            布尔值
        """
        if self._current_user is None:
            # 未登录用户只有访客权限
            return required_level <= self.PERMISSION_GUEST
        
        return self._current_user.permission_level >= required_level
    
    def require_permission(self, required_level: int):
        """
        要求用户拥有指定权限（权限不足时抛出异常）
        
        参数:
            required_level: 需要的权限级别
            
        抛出:
            PermissionError: 权限不足时
        """
        if not self.has_permission(required_level):
            user_level = self._current_user.permission_level if self._current_user else 0
            required_name = config.get_permission_name(required_level)
            user_name = config.get_permission_name(user_level)
            
            raise PermissionError(
                message=f"需要 {required_name} 权限，当前用户为 {user_name}",
                required_level=required_level,
                user_level=user_level
            )
    
    def is_guest(self) -> bool:
        """检查是否为访客"""
        return self.has_permission(self.PERMISSION_GUEST) and not self.has_permission(self.PERMISSION_USER)
    
    def is_user(self) -> bool:
        """检查是否为普通用户或更高权限"""
        return self.has_permission(self.PERMISSION_USER)
    
    def is_editor(self) -> bool:
        """检查是否为编辑或更高权限"""
        return self.has_permission(self.PERMISSION_EDITOR)
    
    def is_admin(self) -> bool:
        """检查是否为管理员或更高权限"""
        return self.has_permission(self.PERMISSION_ADMIN)
    
    def is_superadmin(self) -> bool:
        """检查是否为超级管理员"""
        return self.has_permission(self.PERMISSION_SUPERADMIN)
    
    # ========== 权限装饰器（静态方法） ==========
    
    @staticmethod
    def requires_permission(required_level: int) -> Callable[[Callable[..., T]], Callable[..., T]]:
        """
        权限检查装饰器
        
        使用方式：
            @requires_permission(PERMISSION_ADMIN)
            def some_admin_method(self, ...):
                pass
        
        参数:
            required_level: 需要的权限级别
            
        返回:
            装饰器函数
        """
        def decorator(func: Callable[..., T]) -> Callable[..., T]:
            @wraps(func)
            def wrapper(self: 'BaseManager', *args, **kwargs) -> T:
                self.require_permission(required_level)
                return func(self, *args, **kwargs)
            return wrapper
        return decorator
    
    # ========== 日志方法 ==========
    
    def log_info(self, message: str):
        """记录信息日志"""
        self._logger.info(message)
    
    def log_warning(self, message: str):
        """记录警告日志"""
        self._logger.warning(message)
    
    def log_error(self, message: str, exc: Exception = None):
        """记录错误日志"""
        if exc:
            self._logger.error(f"{message}: {str(exc)}\n{traceback.format_exc()}")
        else:
            self._logger.error(message)
    
    # ========== 验证方法 ==========
    
    def validate_required(self, value: Any, field_name: str, message: str = None):
        """
        验证必填字段
        
        参数:
            value: 要验证的值
            field_name: 字段名称
            message: 自定义错误消息
            
        抛出:
            ValidationError: 值为空时
        """
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValidationError(
                message or f"{field_name} 不能为空",
                field=field_name
            )
    
    def validate_range(self, value: int, min_val: int, max_val: int,
                        field_name: str, message: str = None):
        """
        验证数值范围
        
        参数:
            value: 要验证的值
            min_val: 最小值
            max_val: 最大值
            field_name: 字段名称
            message: 自定义错误消息
            
        抛出:
            ValidationError: 值不在范围内时
        """
        if value < min_val or value > max_val:
            raise ValidationError(
                message or f"{field_name} 必须在 {min_val} 和 {max_val} 之间",
                field=field_name
            )
    
    def validate_file_exists(self, file_path: str, field_name: str = "文件路径"):
        """
        验证文件存在
        
        参数:
            file_path: 文件路径
            field_name: 字段名称
            
        抛出:
            ValidationError: 文件不存在时
        """
        import os
        if not os.path.exists(file_path):
            raise ValidationError(f"{field_name} 不存在: {file_path}", field=field_name)
    
    def validate_file_format(self, file_path: str, supported_formats: List[str],
                              field_name: str = "文件格式"):
        """
        验证文件格式是否支持
        
        参数:
            file_path: 文件路径
            supported_formats: 支持的格式列表
            field_name: 字段名称
            
        抛出:
            ValidationError: 格式不支持时
        """
        from pathlib import Path
        ext = Path(file_path).suffix.lower()
        
        if ext not in [f.lower() if f.startswith('.') else f'.{f.lower()}' for f in supported_formats]:
            raise ValidationError(
                f"{field_name} 不支持: {ext}。支持的格式: {', '.join(supported_formats)}",
                field=field_name
            )


# ========== 便捷装饰器 ==========

# 预定义的权限装饰器
requires_guest = BaseManager.requires_permission(BaseManager.PERMISSION_GUEST)
requires_user = BaseManager.requires_permission(BaseManager.PERMISSION_USER)
requires_editor = BaseManager.requires_permission(BaseManager.PERMISSION_EDITOR)
requires_admin = BaseManager.requires_permission(BaseManager.PERMISSION_ADMIN)
requires_superadmin = BaseManager.requires_permission(BaseManager.PERMISSION_SUPERADMIN)
