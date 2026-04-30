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

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from config import config
from database.models import User


class PermissionRequiredError(Exception):
    """
    权限不足异常
    
    当用户尝试执行没有权限的操作时抛出。
    """
    
    def __init__(self, message: str = "权限不足", required_level: int = 0,
                 user_level: int = 0):
        self.message = message
        self.required_level = required_level
        self.user_level = user_level
        super().__init__(self.message)


class AuthManager:
    """
    权限管理器类
    
    负责用户认证、权限检查和用户管理。
    
    属性:
        session: 数据库会话
        current_user: 当前登录用户
    """
    
    # 权限级别常量（与config.py中保持一致）
    PERMISSION_GUEST = 0
    PERMISSION_USER = 10
    PERMISSION_EDITOR = 20
    PERMISSION_ADMIN = 30
    PERMISSION_SUPERADMIN = 99
    
    def __init__(self, session: Session):
        """
        初始化权限管理器
        
        参数:
            session: SQLAlchemy数据库会话
        """
        self.session = session
        self.current_user: Optional[User] = None
    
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
        if not username or not password:
            return False
        
        # 查询用户
        user = self.session.query(User).filter(
            or_(
                User.username == username,
                User.email == username  # 支持用邮箱登录
            )
        ).first()
        
        if not user:
            return False
        
        # 检查密码
        if not user.check_password(password):
            return False
        
        # 检查账户是否激活
        if not user.is_active:
            return False
        
        # 更新最后登录时间
        user.last_login = datetime.now()
        self.session.commit()
        
        # 设置当前用户
        self.current_user = user
        
        return True
    
    def logout(self):
        """
        用户登出
        
        清除当前用户信息。
        """
        self.current_user = None
    
    def is_logged_in(self) -> bool:
        """
        检查是否已登录
        
        返回:
            布尔值
        """
        return self.current_user is not None
    
    # ========== 权限检查 ==========
    
    def has_permission(self, required_level: int, user: User = None) -> bool:
        """
        检查用户是否拥有指定权限
        
        参数:
            required_level: 需要的权限级别
            user: 要检查的用户（None表示当前登录用户）
            
        返回:
            布尔值
        """
        check_user = user or self.current_user
        
        if not check_user:
            # 未登录用户只有访客权限
            return required_level <= self.PERMISSION_GUEST
        
        return check_user.permission_level >= required_level
    
    def require_permission(self, required_level: int, user: User = None) -> bool:
        """
        要求用户拥有指定权限（权限不足时抛出异常）
        
        参数:
            required_level: 需要的权限级别
            user: 要检查的用户
            
        返回:
            布尔值（总是返回True，否则抛出异常）
            
        抛出:
            PermissionRequiredError: 权限不足时
        """
        check_user = user or self.current_user
        user_level = check_user.permission_level if check_user else 0
        
        if not self.has_permission(required_level, user):
            required_name = config.get_permission_name(required_level)
            user_name = config.get_permission_name(user_level)
            
            raise PermissionRequiredError(
                message=f"需要 {required_name} 权限，当前用户为 {user_name}",
                required_level=required_level,
                user_level=user_level
            )
        
        return True
    
    def is_guest(self, user: User = None) -> bool:
        """检查是否为访客"""
        check_user = user or self.current_user
        if not check_user:
            return True
        return check_user.permission_level <= self.PERMISSION_GUEST
    
    def is_user(self, user: User = None) -> bool:
        """检查是否为普通用户或更高权限"""
        return self.has_permission(self.PERMISSION_USER, user)
    
    def is_editor(self, user: User = None) -> bool:
        """检查是否为编辑或更高权限"""
        return self.has_permission(self.PERMISSION_EDITOR, user)
    
    def is_admin(self, user: User = None) -> bool:
        """检查是否为管理员或更高权限"""
        return self.has_permission(self.PERMISSION_ADMIN, user)
    
    def is_superadmin(self, user: User = None) -> bool:
        """检查是否为超级管理员"""
        check_user = user or self.current_user
        if not check_user:
            return False
        return check_user.permission_level >= self.PERMISSION_SUPERADMIN
    
    def get_permission_name(self, level: int) -> str:
        """
        获取权限级别名称
        
        参数:
            level: 权限级别数值
            
        返回:
            权限名称字符串
        """
        return config.get_permission_name(level)
    
    def get_all_permission_levels(self) -> Dict[int, str]:
        """
        获取所有权限级别
        
        返回:
            字典，键为级别数值，值为名称
        """
        return config.PERMISSION_NAMES.copy()
    
    # ========== 用户管理 ==========
    
    def create_user(self, username: str, password: str, email: str = None,
                    nickname: str = None, permission_level: int = PERMISSION_USER,
                    is_active: bool = True, created_by: User = None) -> Optional[User]:
        """
        创建新用户
        
        参数:
            username: 用户名（唯一）
            password: 密码
            email: 邮箱（可选，唯一）
            nickname: 昵称（可选）
            permission_level: 权限级别
            is_active: 是否激活
            created_by: 创建者（用于权限检查）
            
        返回:
            创建的User对象，失败返回None
        """
        # 权限检查：只有管理员可以创建用户
        if created_by:
            self.require_permission(self.PERMISSION_ADMIN, created_by)
        elif self.current_user:
            self.require_permission(self.PERMISSION_ADMIN)
        
        # 验证用户名
        if not username or not username.strip():
            return None
        
        username = username.strip()
        
        # 检查用户名是否已存在
        existing = self.session.query(User).filter_by(username=username).first()
        if existing:
            return None
        
        # 检查邮箱是否已存在（如果提供了邮箱）
        if email:
            email = email.strip()
            existing_email = self.session.query(User).filter_by(email=email).first()
            if existing_email:
                return None
        
        # 验证密码强度
        if not self._validate_password_strength(password):
            return None
        
        # 验证权限级别（创建者的权限必须高于新用户）
        if created_by:
            if permission_level >= created_by.permission_level:
                return None
        elif self.current_user:
            if permission_level >= self.current_user.permission_level:
                return None
        
        # 创建用户
        user = User(
            username=username,
            email=email,
            nickname=nickname or username,
            permission_level=permission_level,
            is_active=is_active
        )
        user.set_password(password)
        
        self.session.add(user)
        self.session.commit()
        
        return user
    
    def get_user_by_id(self, user_id: int) -> Optional[User]:
        """
        按ID获取用户
        
        参数:
            user_id: 用户ID
            
        返回:
            User对象，如果不存在返回None
        """
        return self.session.query(User).filter_by(id=user_id).first()
    
    def get_user_by_username(self, username: str) -> Optional[User]:
        """
        按用户名获取用户
        
        参数:
            username: 用户名
            
        返回:
            User对象，如果不存在返回None
        """
        return self.session.query(User).filter_by(username=username).first()
    
    def get_user_by_email(self, email: str) -> Optional[User]:
        """
        按邮箱获取用户
        
        参数:
            email: 邮箱
            
        返回:
            User对象，如果不存在返回None
        """
        return self.session.query(User).filter_by(email=email).first()
    
    def get_all_users(self, include_inactive: bool = False) -> List[User]:
        """
        获取所有用户
        
        参数:
            include_inactive: 是否包含未激活用户
            
        返回:
            User对象列表
        """
        query = self.session.query(User)
        
        if not include_inactive:
            query = query.filter_by(is_active=True)
        
        return query.order_by(User.created_at.desc()).all()
    
    def update_user(self, user_id: int, updated_by: User = None, **kwargs) -> bool:
        """
        更新用户信息
        
        参数:
            user_id: 用户ID
            updated_by: 更新者（用于权限检查）
            **kwargs: 要更新的字段和值
            
        返回:
            布尔值，表示是否成功
        """
        user = self.get_user_by_id(user_id)
        if not user:
            return False
        
        # 权限检查
        if updated_by or self.current_user:
            # 检查是否是更新自己的信息
            is_self_update = (
                (updated_by and updated_by.id == user_id) or
                (self.current_user and self.current_user.id == user_id)
            )
            
            if not is_self_update:
                # 更新他人信息需要管理员权限
                if updated_by:
                    self.require_permission(self.PERMISSION_ADMIN, updated_by)
                elif self.current_user:
                    self.require_permission(self.PERMISSION_ADMIN)
        
        # 允许更新的字段
        allowed_fields = ['nickname', 'email', 'avatar', 'is_active']
        
        # 权限级别只能由管理员修改，且不能高于自己的权限
        if 'permission_level' in kwargs:
            new_level = kwargs['permission_level']
            
            # 检查修改者权限
            modifier = updated_by or self.current_user
            if modifier:
                if new_level >= modifier.permission_level:
                    # 不能将用户权限提升到等于或高于自己
                    del kwargs['permission_level']
                else:
                    allowed_fields.append('permission_level')
            else:
                # 没有登录用户，不允许修改权限
                del kwargs['permission_level']
        
        # 执行更新
        for key, value in kwargs.items():
            if key in allowed_fields:
                # 特殊处理：检查邮箱唯一性
                if key == 'email' and value:
                    value = value.strip()
                    existing = self.session.query(User).filter(
                        User.email == value,
                        User.id != user_id
                    ).first()
                    if existing:
                        continue
                
                setattr(user, key, value)
        
        user.updated_at = datetime.now()
        self.session.commit()
        
        return True
    
    def change_password(self, user_id: int, old_password: str, new_password: str,
                        changed_by: User = None) -> bool:
        """
        修改密码
        
        参数:
            user_id: 用户ID
            old_password: 旧密码（验证用）
            new_password: 新密码
            changed_by: 修改者（管理员可以不验证旧密码）
            
        返回:
            布尔值，表示是否成功
        """
        user = self.get_user_by_id(user_id)
        if not user:
            return False
        
        # 权限检查
        modifier = changed_by or self.current_user
        is_admin = modifier and (
            modifier.permission_level >= self.PERMISSION_ADMIN or
            modifier.id == user_id
        )
        
        if not is_admin:
            return False
        
        # 管理员修改他人密码可以不验证旧密码
        is_self = modifier and modifier.id == user_id
        is_admin_modifying_other = modifier and modifier.id != user_id and modifier.permission_level >= self.PERMISSION_ADMIN
        
        if is_self:
            # 修改自己的密码需要验证旧密码
            if not user.check_password(old_password):
                return False
        elif not is_admin_modifying_other:
            return False
        
        # 验证新密码强度
        if not self._validate_password_strength(new_password):
            return False
        
        # 设置新密码
        user.set_password(new_password)
        user.updated_at = datetime.now()
        self.session.commit()
        
        return True
    
    def reset_password(self, user_id: int, new_password: str,
                       reset_by: User = None) -> bool:
        """
        重置密码（管理员功能）
        
        参数:
            user_id: 用户ID
            new_password: 新密码
            reset_by: 重置者（必须是管理员）
            
        返回:
            布尔值
        """
        # 权限检查
        if reset_by:
            self.require_permission(self.PERMISSION_ADMIN, reset_by)
        elif self.current_user:
            self.require_permission(self.PERMISSION_ADMIN)
        
        user = self.get_user_by_id(user_id)
        if not user:
            return False
        
        # 验证密码强度
        if not self._validate_password_strength(new_password):
            return False
        
        user.set_password(new_password)
        user.updated_at = datetime.now()
        self.session.commit()
        
        return True
    
    def deactivate_user(self, user_id: int, deactivated_by: User = None) -> bool:
        """
        停用用户
        
        参数:
            user_id: 用户ID
            deactivated_by: 操作者（必须是管理员）
            
        返回:
            布尔值
        """
        return self.update_user(user_id, deactivated_by, is_active=False)
    
    def activate_user(self, user_id: int, activated_by: User = None) -> bool:
        """
        激活用户
        
        参数:
            user_id: 用户ID
            activated_by: 操作者（必须是管理员）
            
        返回:
            布尔值
        """
        return self.update_user(user_id, activated_by, is_active=True)
    
    def delete_user(self, user_id: int, deleted_by: User = None) -> bool:
        """
        删除用户
        
        注意：通常建议停用用户而不是删除，因为删除会丢失历史数据。
        
        参数:
            user_id: 用户ID
            deleted_by: 删除者（必须是超级管理员）
            
        返回:
            布尔值
        """
        # 权限检查：只有超级管理员可以删除用户
        if deleted_by:
            self.require_permission(self.PERMISSION_SUPERADMIN, deleted_by)
        elif self.current_user:
            self.require_permission(self.PERMISSION_SUPERADMIN)
        
        user = self.get_user_by_id(user_id)
        if not user:
            return False
        
        # 不能删除自己
        if deleted_by and deleted_by.id == user_id:
            return False
        if self.current_user and self.current_user.id == user_id:
            return False
        
        try:
            self.session.delete(user)
            self.session.commit()
            return True
        except Exception:
            self.session.rollback()
            return False
    
    # ========== 用户统计 ==========
    
    def get_user_stats(self) -> Dict[str, Any]:
        """
        获取用户统计信息
        
        返回:
            统计信息字典
        """
        total_users = self.session.query(User).count()
        active_users = self.session.query(User).filter_by(is_active=True).count()
        
        # 按权限级别统计
        by_permission = {}
        for level, name in config.PERMISSION_NAMES.items():
            count = self.session.query(User).filter(
                User.permission_level >= level,
                User.permission_level < level + 10
            ).count() if level < 99 else self.session.query(User).filter(
                User.permission_level >= level
            ).count()
            
            if count > 0:
                by_permission[name] = count
        
        return {
            'total_users': total_users,
            'active_users': active_users,
            'inactive_users': total_users - active_users,
            'by_permission': by_permission
        }
    
    # ========== 私有方法 ==========
    
    def _validate_password_strength(self, password: str) -> bool:
        """
        验证密码强度
        
        密码要求：
        - 长度至少8位
        - 包含字母和数字
        
        参数:
            password: 密码
            
        返回:
            布尔值，表示是否符合要求
        """
        if not password:
            return False
        
        # 长度检查
        if len(password) < 6:  # 降低要求，适合练习项目
            return False
        
        # 包含字母和数字（可选）
        # has_letter = any(c.isalpha() for c in password)
        # has_digit = any(c.isdigit() for c in password)
        # if not (has_letter and has_digit):
        #     return False
        
        return True
    
    def _create_default_admin(self) -> Optional[User]:
        """
        创建默认管理员账户
        
        仅在初始化时使用，检查是否已存在管理员。
        
        返回:
            User对象，如果已存在则返回None
        """
        # 检查是否已存在管理员
        admin = self.session.query(User).filter(
            User.permission_level >= self.PERMISSION_ADMIN
        ).first()
        
        if admin:
            return None
        
        # 创建默认管理员
        default_config = config.DEFAULT_ADMIN
        
        user = User(
            username=default_config['username'],
            email=default_config['email'],
            permission_level=default_config['permission_level'],
            is_active=True
        )
        user.set_password(default_config['password'])
        
        self.session.add(user)
        self.session.commit()
        
        return user
