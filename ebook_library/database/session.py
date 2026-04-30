#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
数据库会话管理模块

功能说明：
    - 创建和管理数据库连接
    - 提供会话上下文管理器
    - 初始化数据库表结构
    - 创建默认管理员账户

作者：电子书管理系统开发团队
日期：2026-04-30
"""

from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session

from config import config
from database.models import Base, User


class DatabaseManager:
    """
    数据库管理器类 - 负责数据库连接和会话管理
    
    属性:
        engine: SQLAlchemy数据库引擎
        Session: 会话工厂
        _scoped_session: 作用域会话（用于线程安全）
    """
    
    def __init__(self):
        """初始化数据库管理器"""
        self.engine = None
        self.Session = None
        self._scoped_session = None
        self._initialized = False
    
    def init_engine(self):
        """
        初始化数据库引擎
        
        创建SQLAlchemy引擎，配置连接参数。
        对于SQLite，启用外键约束。
        """
        # 创建数据库引擎
        self.engine = create_engine(
            config.DATABASE_URL,
            echo=config.SQLALCHEMY_ECHO,
            connect_args={"check_same_thread": False}  # SQLite线程安全配置
        )
        
        # 创建会话工厂
        self.Session = sessionmaker(bind=self.engine)
        
        # 创建作用域会话（线程安全）
        self._scoped_session = scoped_session(self.Session)
        
        self._initialized = True
    
    def create_tables(self):
        """
        创建所有数据库表
        
        使用Base.metadata.create_all()创建所有定义的表。
        如果表已存在，则不执行任何操作。
        """
        if not self._initialized:
            self.init_engine()
        
        Base.metadata.create_all(self.engine)
    
    def create_default_admin(self):
        """
        创建默认管理员账户
        
        如果数据库中不存在管理员账户，则创建默认管理员。
        默认账户信息从Config.DEFAULT_ADMIN读取。
        """
        session = self.get_session()
        try:
            # 检查是否已存在管理员账户
            admin = session.query(User).filter_by(
                username=config.DEFAULT_ADMIN["username"]
            ).first()
            
            if not admin:
                # 创建默认管理员
                default_admin = User(
                    username=config.DEFAULT_ADMIN["username"],
                    email=config.DEFAULT_ADMIN["email"],
                    permission_level=config.DEFAULT_ADMIN["permission_level"],
                    is_active=True
                )
                # 设置密码（使用hash）
                default_admin.set_password(config.DEFAULT_ADMIN["password"])
                
                session.add(default_admin)
                session.commit()
                print("默认管理员账户已创建:")
                print(f"  用户名: {config.DEFAULT_ADMIN['username']}")
                print(f"  密码: {config.DEFAULT_ADMIN['password']}")
                print("  提示: 首次登录后请立即修改密码！")
        except Exception as e:
            session.rollback()
            print(f"创建默认管理员失败: {e}")
        finally:
            self.close_session(session)
    
    def get_session(self):
        """
        获取数据库会话
        
        返回:
            一个新的数据库会话对象
        """
        if not self._initialized:
            self.init_engine()
        
        return self.Session()
    
    def get_scoped_session(self):
        """
        获取作用域会话（线程安全）
        
        返回:
            作用域会话对象
        """
        if not self._initialized:
            self.init_engine()
        
        return self._scoped_session
    
    def close_session(self, session):
        """
        关闭数据库会话
        
        参数:
            session: 要关闭的会话对象
        """
        if session:
            session.close()
    
    def remove_scoped_session(self):
        """
        移除当前线程的作用域会话
        
        在Web应用请求结束时调用，确保资源正确释放。
        """
        if self._scoped_session:
            self._scoped_session.remove()
    
    def dispose_engine(self):
        """
        释放数据库引擎资源
        
        在程序退出时调用，清理所有数据库连接。
        """
        if self.engine:
            self.engine.dispose()


# 全局数据库管理器实例
_db_manager = DatabaseManager()


def init_db():
    """
    初始化数据库
    
    执行完整的数据库初始化流程：
    1. 创建数据目录
    2. 初始化数据库引擎
    3. 创建所有表
    4. 创建默认管理员账户
    """
    # 确保数据目录存在
    config.ensure_directories()
    
    # 初始化数据库
    _db_manager.init_engine()
    _db_manager.create_tables()
    _db_manager.create_default_admin()


def get_session():
    """
    获取数据库会话（便捷函数）
    
    返回:
        数据库会话对象
    """
    return _db_manager.get_session()


def get_session_factory():
    """
    获取会话工厂函数
    
    返回:
        一个函数，调用时返回新的Session对象
    """
    # 确保引擎已初始化
    if not _db_manager._initialized:
        _db_manager.init_engine()
    
    return _db_manager.Session


@contextmanager
def session_scope():
    """
    会话上下文管理器
    
    使用with语句自动管理会话的创建、提交和回滚。
    
    示例:
        with session_scope() as session:
            book = Book(title="测试书籍")
            session.add(book)
    """
    session = _db_manager.get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
