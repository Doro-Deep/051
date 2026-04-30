#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
权限管理器模块

功能说明：
    - 用户认证（登录/登出）
    - 权限分级检查
    - 用户管理（增删改查）
    - 密码加密和验证
    - 登录会话管理

权限级别说明：
    - GUEST (0): 访客，仅可查看公开书籍
    - USER (10): 普通用户，可管理自己的书籍、记录阅读进度
    - EDITOR (20): 编辑，可管理所有书籍、分类、标签
    - ADMIN (30): 管理员，可管理用户、系统配置
    - SUPERADMIN (99): 超级管理员，拥有所有权限

重构说明：
    - 继承BaseManager，统一会话管理
    - 添加权限检查装饰器
    - 添加统一异常处理

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from config import config
from database.models import User
from managers.base_manager import (
    BaseManager,
    PermissionError,
    DatabaseError,
    ValidationError,
    requires_user,
    requires_editor,
    requires_admin,
    requires_superadmin
)


class PermissionRequiredError(Exception):
    """
    权限不足异常
    
    当用户尝试执行没有权限的操作时抛出。
    保留旧异常类用于向后兼容。
    """
    
    def __init__(self, message: str = "权限不足", required_level: int = 0,
                 user_level: int = 0):
        self.message = message
        self.required_level = required_level
        self.user_level = user_level
        super().__init__(self.message)


class AuthManager(BaseManager):
    """
    权限管理器类
    
    负责用户认证、权限检查和用户管理。
    
    属性:
        _session_factory: 会话工厂函数
        _current_user: 当前登录用户
    """
    
    # 权限级别常量（与config.py中保持一致）
    PERMISSION_GUEST = 0
    PERMISSION_USER = 10
    PERMISSION_EDITOR = 20
    PERMISSION_ADMIN = 30
    PERMISSION_SUPERADMIN = 99
    
    def __init__(self, session_factory):
        """
        初始化权限管理器
        
        参数:
            session_factory: 会话工厂函数
        """
        super().__init__(session_factory, current_user=None)
    
    # ========== 用户认证 ==========
    
    def login(self, username: str, password: str) -> bool:
        """
        用户登录
        
        验证用户名和密码，设置当前用户。
        
        参数:
            username: 用户名
            password: 密码
            
        返回:
            布尔值，表示登录是否成功
        """
        try:
            self.validate_required(username, "用户名")
            self.validate_required(password, "密码")
            
            with self.get_session() as session:
                user = session.query(User).filter(
                    or_(
                        User.username == username,
                        User.email == username
                    )
                ).first()
                
                if not user:
                    self.log_warning(f"登录失败: 用户不存在 - {username}")
                    return False
                
                if not user.check_password(password):
                    self.log_warning(f"登录失败: 密码错误 - {username}")
                    return False
                
                if not user.is_active:
                    self.log_warning(f"登录失败: 账户已禁用 - {username}")
                    return False
                
                user.last_login = datetime.now()
                session.flush()
                session.expunge(user)
                
                self._current_user = user
                self.log_info(f"用户登录成功: {username} (ID: {user.id})")
                return True
                
        except ValidationError as e:
            self.log_warning(f"登录验证失败: {e.message}")
            return False
        except Exception as e:
            self.log_error("登录异常", e)
            return False
    
    def logout(self):
        """
        用户登出
        
        清除当前用户信息。
        """
        if self._current_user:
            self.log_info(f"用户登出: {self._current_user.username}")
        self._current_user = None
    
    def is_logged_in(self) -> bool:
        """
        检查是否已登录
        
        返回:
            布尔值
        """
        return self._current_user is not None
    
    # ========== 权限检查（增强版） ==========
    
    def has_permission(self, required_level: int, user: User = None) -> bool:
        """
        检查用户是否拥有指定权限
        
        参数:
            required_level: 需要的权限级别
            user: 要检查的用户（None表示当前登录用户）
            
        返回:
            布尔值
        """
        check_user = user or self._current_user
        
        if check_user is None:
            return required_level <= self.PERMISSION_GUEST
        
        return check_user.permission_level >= required_level
    
    def require_permission(self, required_level: int, user: User = None):
        """
        要求用户拥有指定权限（权限不足时抛出异常）
        
        参数:
            required_level: 需要的权限级别
            user: 要检查的用户（None表示当前登录用户）
            
        抛出:
            PermissionRequiredError: 权限不足时
        """
        if not self.has_permission(required_level, user):
            check_user = user or self._current_user
            user_level = check_user.permission_level if check_user else 0
            
            required_name = config.get_permission_name(required_level)
            user_name = config.get_permission_name(user_level)
            
            raise PermissionRequiredError(
                message=f"需要 {required_name} 权限，当前用户为 {user_name}",
                required_level=required_level,
                user_level=user_level
            )
    
    def get_current_permission_level(self) -> int:
        """
        获取当前用户的权限级别
        
        返回:
            权限级别数值（访客返回0）
        """
        if self._current_user is None:
            return self.PERMISSION_GUEST
        return self._current_user.permission_level
    
    def get_permission_name(self, level: int = None) -> str:
        """
        获取权限级别对应的名称
        
        参数:
            level: 权限级别（None表示当前用户）
            
        返回:
            权限名称字符串
        """
        if level is None:
            level = self.get_current_permission_level()
        return config.get_permission_name(level)
    
    # ========== 用户管理 ==========
    
    @requires_admin
    def create_user(self, username: str, password: str, email: str = None,
                    permission_level: int = None, is_active: bool = True) -> Optional[User]:
        """
        创建新用户
        
        需要管理员权限。
        
        参数:
            username: 用户名
            password: 密码
            email: 邮箱
            permission_level: 权限级别
            is_active: 是否激活
            
        返回:
            创建的User对象，失败返回None
        """
        try:
            self.validate_required(username, "用户名")
            self.validate_required(password, "密码")
            
            if len(password) < config.PASSWORD_MIN_LENGTH:
                raise ValidationError(
                    f"密码长度不能少于 {config.PASSWORD_MIN_LENGTH} 个字符",
                    field="密码"
                )
            
            if permission_level is None:
                permission_level = self.PERMISSION_USER
            
            if self._current_user and permission_level >= self._current_user.permission_level:
                raise ValidationError(
                    "不能创建权限级别等于或高于自己的用户",
                    field="权限级别"
                )
            
            with self.get_session() as session:
                existing = session.query(User).filter(
                    or_(User.username == username, User.email == email)
                ).first()
                
                if existing:
                    if existing.username == username:
                        raise ValidationError(f"用户名 '{username}' 已存在", field="用户名")
                    if existing.email == email and email:
                        raise ValidationError(f"邮箱 '{email}' 已被使用", field="邮箱")
                
                user = User(
                    username=username,
                    email=email,
                    permission_level=permission_level,
                    is_active=is_active
                )
                user.set_password(password)
                
                session.add(user)
                session.flush()
                session.expunge(user)
                
                self.log_info(f"用户已创建: {username} (ID: {user.id})")
                return user
                
        except ValidationError as e:
            self.log_warning(f"创建用户失败: {e.message}")
            return None
        except Exception as e:
            self.log_error("创建用户异常", e)
            return None
    
    def get_user_by_id(self, user_id: int) -> Optional[User]:
        """
        按ID获取用户
        
        参数:
            user_id: 用户ID
            
        返回:
            User对象，如果不存在返回None
        """
        try:
            with self.get_session() as session:
                user = session.query(User).filter_by(id=user_id).first()
                if user:
                    session.expunge(user)
                return user
        except Exception as e:
            self.log_error(f"获取用户失败: ID={user_id}", e)
            return None
    
    def get_user_by_username(self, username: str) -> Optional[User]:
        """
        按用户名获取用户
        
        参数:
            username: 用户名
            
        返回:
            User对象，如果不存在返回None
        """
        try:
            with self.get_session() as session:
                user = session.query(User).filter_by(username=username).first()
                if user:
                    session.expunge(user)
                return user
        except Exception as e:
            self.log_error(f"获取用户失败: username={username}", e)
            return None
    
    @requires_admin
    def get_all_users(self, page: int = 1, page_size: int = None) -> Tuple[List[User], int]:
        """
        获取所有用户（分页）
        
        需要管理员权限。
        
        参数:
            page: 页码
            page_size: 每页大小
            
        返回:
            (用户列表, 总记录数)
        """
        if page_size is None:
            page_size = config.USER_LIST_PAGE_SIZE
        
        try:
            with self.get_session() as session:
                query = session.query(User)
                
                total = query.count()
                
                offset = (page - 1) * page_size
                users = query.order_by(
                    User.permission_level.desc(),
                    User.created_at.desc()
                ).offset(offset).limit(page_size).all()
                
                for user in users:
                    session.expunge(user)
                
                return users, total
                
        except Exception as e:
            self.log_error("获取用户列表失败", e)
            return [], 0
    
    @requires_admin
    def update_user(self, user_id: int, **kwargs) -> bool:
        """
        更新用户信息
        
        需要管理员权限。
        
        参数:
            user_id: 用户ID
            **kwargs: 要更新的字段和值
            
        返回:
            布尔值，表示是否成功
        """
        try:
            allowed_fields = [
                'username', 'email', 'is_active', 'permission_level'
            ]
            
            with self.get_session() as session:
                user = session.query(User).filter_by(id=user_id).first()
                if not user:
                    self.log_warning(f"更新用户失败: 用户不存在 ID={user_id}")
                    return False
                
                if self._current_user:
                    if user.id == self._current_user.id and 'permission_level' in kwargs:
                        raise ValidationError("不能修改自己的权限级别", field="权限级别")
                    
                    if 'permission_level' in kwargs:
                        new_level = kwargs['permission_level']
                        if new_level >= self._current_user.permission_level:
                            raise ValidationError(
                                "不能将用户权限提升到等于或高于自己的级别",
                                field="权限级别"
                            )
                
                new_username = kwargs.get('username')
                if new_username and 'username' in kwargs:
                    existing = session.query(User).filter(
                        User.username == new_username,
                        User.id != user_id
                    ).first()
                    if existing:
                        raise ValidationError(f"用户名 '{new_username}' 已存在", field="用户名")
                
                new_email = kwargs.get('email')
                if new_email and 'email' in kwargs:
                    existing = session.query(User).filter(
                        User.email == new_email,
                        User.id != user_id
                    ).first()
                    if existing:
                        raise ValidationError(f"邮箱 '{new_email}' 已被使用", field="邮箱")
                
                for key, value in kwargs.items():
                    if key in allowed_fields:
                        setattr(user, key, value)
                
                user.updated_at = datetime.now()
                self.log_info(f"用户已更新: ID={user_id}")
                return True
                
        except ValidationError as e:
            self.log_warning(f"更新用户失败: {e.message}")
            return False
        except Exception as e:
            self.log_error(f"更新用户失败: ID={user_id}", e)
            return False
    
    def update_password(self, user_id: int, old_password: str, new_password: str) -> bool:
        """
        更新用户密码
        
        普通用户可以修改自己的密码，管理员可以修改任何人的密码（不需要旧密码）。
        
        参数:
            user_id: 用户ID
            old_password: 旧密码（管理员修改时可忽略）
            new_password: 新密码
            
        返回:
            布尔值，表示是否成功
        """
        try:
            self.validate_required(new_password, "新密码")
            
            if len(new_password) < config.PASSWORD_MIN_LENGTH:
                raise ValidationError(
                    f"密码长度不能少于 {config.PASSWORD_MIN_LENGTH} 个字符",
                    field="新密码"
                )
            
            with self.get_session() as session:
                user = session.query(User).filter_by(id=user_id).first()
                if not user:
                    self.log_warning(f"更新密码失败: 用户不存在 ID={user_id}")
                    return False
                
                is_admin = self.has_permission(self.PERMISSION_ADMIN)
                is_self = self._current_user and self._current_user.id == user_id
                
                if not is_admin and is_self:
                    if not user.check_password(old_password):
                        raise ValidationError("旧密码错误", field="旧密码")
                elif not is_admin and not is_self:
                    raise PermissionError("无权修改其他用户的密码")
                
                user.set_password(new_password)
                user.updated_at = datetime.now()
                
                self.log_info(f"用户密码已更新: ID={user_id}")
                return True
                
        except ValidationError as e:
            self.log_warning(f"更新密码失败: {e.message}")
            return False
        except PermissionError as e:
            self.log_warning(f"更新密码权限不足: {e.message}")
            return False
        except Exception as e:
            self.log_error(f"更新密码失败: ID={user_id}", e)
            return False
    
    @requires_admin
    def delete_user(self, user_id: int) -> bool:
        """
        删除用户
        
        需要管理员权限。
        不能删除自己，不能删除权限级别等于或高于自己的用户。
        
        参数:
            user_id: 用户ID
            
        返回:
            布尔值，表示是否成功
        """
        try:
            with self.get_session() as session:
                user = session.query(User).filter_by(id=user_id).first()
                if not user:
                    self.log_warning(f"删除用户失败: 用户不存在 ID={user_id}")
                    return False
                
                if self._current_user:
                    if user.id == self._current_user.id:
                        raise ValidationError("不能删除自己", field="用户")
                    
                    if user.permission_level >= self._current_user.permission_level:
                        raise ValidationError(
                            "不能删除权限级别等于或高于自己的用户",
                            field="用户"
                        )
                
                session.delete(user)
                self.log_info(f"用户已删除: ID={user_id}")
                return True
                
        except ValidationError as e:
            self.log_warning(f"删除用户失败: {e.message}")
            return False
        except Exception as e:
            self.log_error(f"删除用户失败: ID={user_id}", e)
            return False
    
    # ========== 统计信息 ==========
    
    @requires_admin
    def get_user_statistics(self) -> Dict[str, Any]:
        """
        获取用户统计信息
        
        需要管理员权限。
        
        返回:
            统计字典
        """
        try:
            with self.get_session() as session:
                total_users = session.query(func.count(User.id)).scalar() or 0
                active_users = session.query(func.count(User.id)).filter(
                    User.is_active == True
                ).scalar() or 0
                
                by_level = {}
                results = session.query(
                    User.permission_level,
                    func.count(User.id)
                ).group_by(User.permission_level).all()
                
                for level, count in results:
                    by_level[config.get_permission_name(level)] = count
                
                return {
                    'total': total_users,
                    'active': active_users,
                    'inactive': total_users - active_users,
                    'by_level': by_level
                }
                
        except Exception as e:
            self.log_error("获取用户统计失败", e)
            return {'total': 0, 'active': 0, 'inactive': 0, 'by_level': {}}
    
    # ========== 便捷属性 ==========
    
    @property
    def current_user(self) -> Optional[User]:
        """获取当前登录用户"""
        return self._current_user
    
    @current_user.setter
    def current_user(self, user: Optional[User]):
        """设置当前用户（用于登录后恢复状态）"""
        self._current_user = user
    
    def set_current_user(self, user: User):
        """
        设置当前用户（用于登录后恢复状态）
        
        参数:
            user: User对象
        """
        self._current_user = user
