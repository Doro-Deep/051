#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
个人海量电子书库分类检索管理系统
命令行界面（CLI）主程序

功能说明：
    - 系统初始化和配置
    - 用户登录认证
    - 交互式命令菜单
    - 所有功能模块的命令行接口

使用方法：
    python cli.py          # 启动交互式模式
    python cli.py --help   # 查看帮助信息

作者：电子书管理系统开发团队
日期：2026-04-30
"""

import os
import sys
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

import argparse
from datetime import datetime
from typing import Optional, List

from config import config
from database.session import init_db, get_session_factory
from database.models import User
from managers.base_manager import PermissionError, ValidationError, DatabaseError
from managers.auth_manager import AuthManager, PermissionRequiredError
from managers.book_manager import BookManager
from managers.category_manager import CategoryManager
from managers.tag_manager import TagManager
from managers.search_manager import SearchManager, SearchQuery
from managers.reading_manager import ReadingManager
from managers.convert_manager import ConvertManager
from managers.collection_manager import CollectionManager
from managers.stats_manager import StatsManager


class EBookLibraryCLI:
    """
    电子书库管理系统CLI主类
    
    提供交互式命令行界面和功能菜单。
    
    属性:
        current_user: 当前登录用户
        session: 数据库会话
    """
    
    def __init__(self):
        """初始化CLI"""
        self.current_user: Optional[User] = None
        self._session_factory = None
        self._managers = {}
    
    def _init_system(self):
        """初始化系统（数据库等）"""
        print("正在初始化系统...")
        config.ensure_directories()
        init_db()
        self._session_factory = get_session_factory()
        print("系统初始化完成。")
    
    def _get_manager(self, manager_class):
        """获取管理器实例（懒加载）
        
        当current_user变化时，需要清空_managers重新创建。
        """
        if manager_class not in self._managers:
            if manager_class == AuthManager:
                self._managers[manager_class] = manager_class(self._session_factory)
            else:
                self._managers[manager_class] = manager_class(
                    self._session_factory,
                    self.current_user
                )
        return self._managers[manager_class]
    
    def _clear_managers(self):
        """清空管理器缓存（登录/登出时调用）"""
        self._managers = {}
    
    @property
    def auth_manager(self):
        return self._get_manager(AuthManager)
    
    @property
    def book_manager(self):
        return self._get_manager(BookManager)
    
    @property
    def category_manager(self):
        return self._get_manager(CategoryManager)
    
    @property
    def tag_manager(self):
        return self._get_manager(TagManager)
    
    @property
    def search_manager(self):
        return self._get_manager(SearchManager)
    
    @property
    def reading_manager(self):
        return self._get_manager(ReadingManager)
    
    @property
    def convert_manager(self):
        return self._get_manager(ConvertManager)
    
    @property
    def collection_manager(self):
        return self._get_manager(CollectionManager)
    
    @property
    def stats_manager(self):
        return self._get_manager(StatsManager)
    
    # ========== 工具方法 ==========
    
    def _print_header(self):
        """打印系统标题"""
        print("\n" + "=" * 60)
        print("       个人海量电子书库分类检索管理系统 v1.0.0")
        print("=" * 60)
        if self.current_user:
            print(f"当前用户: {self.current_user.username} "
                  f"({config.get_permission_name(self.current_user.permission_level)})")
        else:
            print("当前用户: 未登录（访客模式）")
        print("-" * 60)
    
    def _print_menu(self, title: str, options: List[tuple]):
        """
        打印菜单
        
        参数:
            title: 菜单标题
            options: 选项列表，每个元素为(编号, 描述)
        """
        print(f"\n【{title}】")
        for num, desc in options:
            print(f"  {num}. {desc}")
    
    def _get_input(self, prompt: str, default: str = None) -> str:
        """
        获取用户输入
        
        参数:
            prompt: 提示文本
            default: 默认值
            
        返回:
            用户输入的字符串
        """
        if default:
            prompt = f"{prompt} [{default}]: "
        else:
            prompt = f"{prompt}: "
        
        user_input = input(prompt).strip()
        
        if not user_input and default:
            return default
        
        return user_input
    
    def _get_choice(self, prompt: str, valid_choices: List[str]) -> str:
        """
        获取用户选择（限制在有效选项内）
        
        参数:
            prompt: 提示文本
            valid_choices: 有效选项列表
            
        返回:
            用户选择
        """
        while True:
            choice = self._get_input(prompt)
            if choice in valid_choices:
                return choice
            print(f"无效输入，请选择: {', '.join(valid_choices)}")
    
    def _pause(self):
        """暂停等待用户按键"""
        input("\n按回车键继续...")
    
    def _print_book_list(self, books, page: int = 1, total: int = 0):
        """
        打印书籍列表
        
        参数:
            books: 书籍列表
            page: 当前页码
            total: 总记录数
        """
        if not books:
            print("\n没有找到符合条件的书籍。")
            return
        
        print(f"\n共找到 {total} 本书籍（第 {page} 页）：")
        print("-" * 60)
        
        for i, book in enumerate(books, 1):
            idx = (page - 1) * 20 + i
            author = book.author or "未知作者"
            category = book.category.name if book.category else "未分类"
            format_info = book.file_format.upper() if book.file_format else ""
            favorite = "★" if book.is_favorite else ""
            
            print(f"{idx:3d}. {favorite} {book.title}")
            print(f"      作者: {author} | 分类: {category} | 格式: {format_info}")
            if book.rating:
                print(f"      评分: {book.get_rating_display()}")
            print()
    
    def _print_category_tree(self, categories: List[dict], indent: int = 0):
        """
        递归打印分类树
        
        参数:
            categories: 分类列表（字典格式）
            indent: 缩进级别
        """
        prefix = "  " * indent
        
        for cat in categories:
            book_count = cat.get('total_book_count', 0)
            print(f"{prefix}├── {cat['category_name']} ({book_count}本书)")
            
            if cat.get('children'):
                self._print_category_tree(cat['children'], indent + 1)
    
    # ========== 登录模块 ==========
    
    def login_menu(self):
        """登录菜单"""
        while True:
            self._print_header()
            self._print_menu("登录菜单", [
                ("1", "用户登录"),
                ("2", "访客模式（仅查看公开内容）"),
                ("0", "退出系统")
            ])
            
            choice = self._get_choice("请选择", ["1", "2", "0"])
            
            if choice == "1":
                self._do_login()
            elif choice == "2":
                self.current_user = None
                self._clear_managers()
                print("\n已进入访客模式。")
                self._pause()
                self.main_menu()
                break
            elif choice == "0":
                print("\n感谢使用，再见！")
                sys.exit(0)
    
    def _do_login(self):
        """执行登录"""
        print("\n【用户登录】")
        username = self._get_input("用户名")
        password = self._get_input("密码")
        
        if self.auth_manager.login(username, password):
            self.current_user = self.auth_manager.current_user
            self._clear_managers()
            print(f"\n登录成功！欢迎回来，{self.current_user.username}")
            self._pause()
            self.main_menu()
        else:
            print("\n登录失败：用户名或密码错误。")
            print("提示: 默认管理员账户 - 用户名: admin, 密码: admin123")
            self._pause()
    
    # ========== 主菜单 ==========
    
    def main_menu(self):
        """主菜单"""
        while True:
            self._print_header()
            
            # 根据权限显示不同的菜单
            menu_options = [
                ("1", "书籍管理"),
                ("2", "分类管理"),
                ("3", "标签管理"),
                ("4", "搜索书籍"),
                ("5", "阅读进度"),
                ("6", "收藏与归档"),
                ("7", "格式转换"),
                ("8", "统计分析"),
            ]
            
            # 管理员菜单
            if self.auth_manager.is_admin(self.current_user):
                menu_options.append(("9", "用户管理"))
                menu_options.append(("A", "系统设置"))
            
            menu_options.append(("0", "退出登录"))
            
            self._print_menu("主菜单", menu_options)
            
            choice = self._get_choice("请选择", [str(i) for i in range(10)] + ["A", "a", "0"])
            choice = choice.upper()
            
            if choice == "1":
                self.book_management_menu()
            elif choice == "2":
                self.category_management_menu()
            elif choice == "3":
                self.tag_management_menu()
            elif choice == "4":
                self.search_menu()
            elif choice == "5":
                self.reading_menu()
            elif choice == "6":
                self.collection_menu()
            elif choice == "7":
                self.convert_menu()
            elif choice == "8":
                self.stats_menu()
            elif choice == "9" and self.auth_manager.is_admin(self.current_user):
                self.user_management_menu()
            elif choice == "A" and self.auth_manager.is_admin(self.current_user):
                self.system_settings_menu()
            elif choice == "0":
                self.auth_manager.logout()
                self.current_user = None
                self._clear_managers()
                print("\n已退出登录。")
                break
    
    # ========== 书籍管理菜单 ==========
    
    def book_management_menu(self):
        """书籍管理菜单"""
        while True:
            self._print_header()
            self._print_menu("书籍管理", [
                ("1", "导入单本电子书"),
                ("2", "批量导入电子书"),
                ("3", "浏览所有书籍"),
                ("4", "查看书籍详情"),
                ("5", "编辑书籍信息"),
                ("6", "删除书籍"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", [str(i) for i in range(7)])
            
            if choice == "1":
                self._import_single_book()
            elif choice == "2":
                self._import_batch_books()
            elif choice == "3":
                self._browse_books()
            elif choice == "4":
                self._view_book_detail()
            elif choice == "5":
                self._edit_book()
            elif choice == "6":
                self._delete_book()
            elif choice == "0":
                break
    
    def _import_single_book(self):
        """导入单本电子书"""
        print("\n【导入单本电子书】")
        file_path = self._get_input("请输入电子书文件路径")
        
        if not os.path.exists(file_path):
            print(f"错误: 文件不存在 - {file_path}")
            self._pause()
            return
        
        # 显示分类列表供选择
        categories = self.category_manager.get_root_categories()
        if categories:
            print("\n可选分类:")
            for i, cat in enumerate(categories, 1):
                print(f"  {i}. {cat.name}")
            print("  0. 不分类")
            
            cat_choice = self._get_input("请选择分类编号", "0")
            try:
                cat_idx = int(cat_choice) - 1
                category_id = categories[cat_idx].id if 0 <= cat_idx < len(categories) else None
            except ValueError:
                category_id = None
        else:
            category_id = None
        
        print("\n正在导入...")
        result = self.book_manager.import_book(
            file_path=file_path,
            category_id=category_id,
            copy_file=True
        )
        
        if result.success:
            print(f"\n导入成功！")
            print(f"  书名: {result.title}")
            print(f"  作者: {result.author or '未知'}")
            print(f"  书籍ID: {result.book_id}")
        elif result.is_duplicate:
            print(f"\n导入失败：书籍已存在")
            print(f"  书名: {result.title}")
        else:
            print(f"\n导入失败: {result.error_message}")
        
        self._pause()
    
    def _import_batch_books(self):
        """批量导入电子书"""
        print("\n【批量导入电子书】")
        dir_path = self._get_input("请输入包含电子书的目录路径")
        
        if not os.path.isdir(dir_path):
            print(f"错误: 目录不存在 - {dir_path}")
            self._pause()
            return
        
        recursive = self._get_choice("是否递归扫描子目录？(y/n)", ["y", "Y", "n", "N"]).lower() == "y"
        
        print("\n正在扫描目录...")
        stats = self.book_manager.import_batch(
            directory_path=dir_path,
            category_id=None,
            recursive=recursive
        )
        
        print("\n" + "-" * 50)
        print("批量导入完成！")
        print(f"  总文件数: {stats.total_files}")
        print(f"  成功导入: {stats.success_count}")
        print(f"  失败数量: {stats.fail_count}")
        print(f"  重复跳过: {stats.duplicate_count}")
        
        if stats.fail_files:
            print(f"\n失败详情:")
            for fail in stats.fail_files[:5]:  # 最多显示5个
                print(f"  - {fail.file_path}: {fail.error_message}")
            if len(stats.fail_files) > 5:
                print(f"  ... 还有 {len(stats.fail_files) - 5} 个错误")
        
        self._pause()
    
    def _browse_books(self):
        """浏览书籍列表"""
        page = 1
        page_size = config.BOOK_LIST_PAGE_SIZE
        
        while True:
            books, total = self.book_manager.search_books(
                page=page,
                page_size=page_size,
                sort_by='import_date',
                sort_order='desc'
            )
            
            total_pages = (total + page_size - 1) // page_size
            
            print(f"\n【书籍列表】第 {page}/{total_pages} 页，共 {total} 本")
            self._print_book_list(books, page, total)
            
            if total_pages > 1:
                print("\n导航: [P]上一页 [N]下一页 [G]跳转页码")
            print("[V]查看详情 [0]返回")
            
            choice = self._get_input("请选择", "0").upper()
            
            if choice == "0":
                break
            elif choice == "P" and page > 1:
                page -= 1
            elif choice == "N" and page < total_pages:
                page += 1
            elif choice == "G":
                try:
                    new_page = int(self._get_input("请输入页码"))
                    if 1 <= new_page <= total_pages:
                        page = new_page
                except ValueError:
                    pass
            elif choice == "V":
                self._view_book_detail()
    
    def _view_book_detail(self):
        """查看书籍详情"""
        try:
            book_id = int(self._get_input("请输入书籍ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        book = self.book_manager.get_book_by_id(book_id)
        if not book:
            print(f"错误: 找不到ID为 {book_id} 的书籍")
            self._pause()
            return
        
        print("\n" + "=" * 60)
        print(f"【书籍详情】ID: {book.id}")
        print("=" * 60)
        print(f"书名: {book.title}")
        print(f"作者: {book.author or '未知'}")
        print(f"出版社: {book.publisher or '未知'}")
        print(f"出版日期: {book.publish_date or '未知'}")
        print(f"ISBN: {book.isbn or '未知'}")
        print()
        print(f"分类: {book.category.name if book.category else '未分类'}")
        print(f"格式: {book.file_format.upper() if book.file_format else '未知'}")
        print(f"文件大小: {book.get_file_size_display()}")
        print(f"页数: {book.page_count or '未知'}")
        print(f"字数: {book.word_count or '未知'}")
        print(f"语言: {book.language or '未知'}")
        print()
        print(f"评分: {book.get_rating_display()}")
        print(f"收藏: {'是' if book.is_favorite else '否'}")
        print(f"归档: {'是' if book.is_archived else '否'}")
        print(f"导入日期: {book.import_date}")
        print(f"最后阅读: {book.last_read_date or '从未'}")
        print(f"阅读次数: {book.read_count}")
        print()
        
        # 显示标签
        tags = self.tag_manager.get_book_tags(book_id)
        if tags:
            print(f"标签: {', '.join(t.name for t in tags)}")
        else:
            print("标签: 无")
        
        print()
        if book.description:
            print(f"简介: {book.description[:200]}{'...' if len(book.description) > 200 else ''}")
        
        print("=" * 60)
        self._pause()
    
    def _edit_book(self):
        """编辑书籍信息"""
        try:
            book_id = int(self._get_input("请输入要编辑的书籍ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        book = self.book_manager.get_book_by_id(book_id)
        if not book:
            print(f"错误: 找不到ID为 {book_id} 的书籍")
            self._pause()
            return
        
        print(f"\n【编辑书籍】{book.title}")
        print("直接回车保持原值不变。")
        
        updates = {}
        
        new_title = self._get_input("书名", book.title)
        if new_title != book.title:
            updates['title'] = new_title
        
        new_author = self._get_input("作者", book.author or "")
        if new_author != (book.author or ""):
            updates['author'] = new_author or None
        
        new_publisher = self._get_input("出版社", book.publisher or "")
        if new_publisher != (book.publisher or ""):
            updates['publisher'] = new_publisher or None
        
        new_isbn = self._get_input("ISBN", book.isbn or "")
        if new_isbn != (book.isbn or ""):
            updates['isbn'] = new_isbn or None
        
        # 评分
        if book.rating:
            rating_str = self._get_input("评分(1-5)", str(book.rating))
        else:
            rating_str = self._get_input("评分(1-5，回车跳过)", "")
        
        if rating_str:
            try:
                rating = int(rating_str)
                if 1 <= rating <= 5:
                    updates['rating'] = rating
            except ValueError:
                pass
        
        if updates:
            if self.book_manager.update_book(book_id, **updates):
                print("\n更新成功！")
            else:
                print("\n更新失败！")
        else:
            print("\n没有修改任何内容。")
        
        self._pause()
    
    def _delete_book(self):
        """删除书籍"""
        try:
            book_id = int(self._get_input("请输入要删除的书籍ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        book = self.book_manager.get_book_by_id(book_id)
        if not book:
            print(f"错误: 找不到ID为 {book_id} 的书籍")
            self._pause()
            return
        
        print(f"\n【删除确认】")
        print(f"书名: {book.title}")
        print(f"作者: {book.author or '未知'}")
        
        delete_file = self._get_choice("是否同时删除文件？(y/n)", ["y", "Y", "n", "N"]).lower() == "y"
        confirm = self._get_choice("确认删除？(y/n)", ["y", "Y", "n", "N"]).lower() == "y"
        
        if confirm:
            if self.book_manager.delete_book(book_id, delete_file=delete_file):
                print("\n删除成功！")
            else:
                print("\n删除失败！")
        else:
            print("\n已取消删除。")
        
        self._pause()
    
    # ========== 分类管理菜单 ==========
    
    def category_management_menu(self):
        """分类管理菜单"""
        while True:
            self._print_header()
            self._print_menu("分类管理", [
                ("1", "查看分类树"),
                ("2", "创建新分类"),
                ("3", "编辑分类"),
                ("4", "删除分类"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", [str(i) for i in range(5)])
            
            if choice == "1":
                self._view_category_tree()
            elif choice == "2":
                self._create_category()
            elif choice == "3":
                self._edit_category()
            elif choice == "4":
                self._delete_category()
            elif choice == "0":
                break
    
    def _view_category_tree(self):
        """查看分类树"""
        print("\n【分类树】")
        tree = self.category_manager.get_category_tree_stats()
        
        if not tree:
            print("暂无分类。")
        else:
            total_books = self.book_manager.get_book_count()
            print(f"总书籍数: {total_books}")
            print()
            self._print_category_tree(tree)
        
        self._pause()
    
    def _create_category(self):
        """创建新分类"""
        print("\n【创建新分类】")
        name = self._get_input("分类名称")
        
        if not name:
            print("错误: 分类名称不能为空")
            self._pause()
            return
        
        description = self._get_input("分类描述（可选）", "")
        
        # 选择父分类
        categories = self.category_manager.get_all_categories()
        if categories:
            print("\n可选父分类:")
            print("  0. 根分类（无父分类）")
            for i, cat in enumerate(categories, 1):
                print(f"  {i}. {cat.name}")
            
            try:
                parent_choice = int(self._get_input("请选择父分类编号", "0"))
                parent_id = categories[parent_choice - 1].id if parent_choice > 0 else None
            except (ValueError, IndexError):
                parent_id = None
        else:
            parent_id = None
        
        category = self.category_manager.create_category(
            name=name,
            description=description,
            parent_id=parent_id
        )
        
        if category:
            print(f"\n创建成功！分类ID: {category.id}")
        else:
            print(f"\n创建失败：可能分类名称已存在。")
        
        self._pause()
    
    def _edit_category(self):
        """编辑分类"""
        try:
            cat_id = int(self._get_input("请输入分类ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        category = self.category_manager.get_category_by_id(cat_id)
        if not category:
            print(f"错误: 找不到ID为 {cat_id} 的分类")
            self._pause()
            return
        
        print(f"\n【编辑分类】{category.name}")
        
        new_name = self._get_input("分类名称", category.name)
        new_desc = self._get_input("分类描述", category.description or "")
        
        updates = {}
        if new_name != category.name:
            updates['name'] = new_name
        if new_desc != (category.description or ""):
            updates['description'] = new_desc
        
        if updates:
            if self.category_manager.update_category(cat_id, **updates):
                print("\n更新成功！")
            else:
                print("\n更新失败！")
        else:
            print("\n没有修改任何内容。")
        
        self._pause()
    
    def _delete_category(self):
        """删除分类"""
        try:
            cat_id = int(self._get_input("请输入要删除的分类ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        category = self.category_manager.get_category_by_id(cat_id)
        if not category:
            print(f"错误: 找不到ID为 {cat_id} 的分类")
            self._pause()
            return
        
        stats = self.category_manager.get_category_stats(cat_id)
        print(f"\n【删除确认】")
        print(f"分类名称: {category.name}")
        print(f"书籍数量: {stats.get('direct_book_count', 0)}")
        print(f"子分类数量: {stats.get('children_count', 0)}")
        
        delete_children = self._get_choice("是否同时删除子分类？(y/n)", ["y", "Y", "n", "N"]).lower() == "y"
        
        confirm = self._get_choice("确认删除？(y/n)", ["y", "Y", "n", "N"]).lower() == "y"
        
        if confirm:
            if self.category_manager.delete_category(
                cat_id,
                delete_children=delete_children,
                move_books_to=None  # 取消分类
            ):
                print("\n删除成功！")
            else:
                print("\n删除失败！可能是因为存在子分类。")
        else:
            print("\n已取消删除。")
        
        self._pause()
    
    # ========== 标签管理菜单 ==========
    
    def tag_management_menu(self):
        """标签管理菜单"""
        while True:
            self._print_header()
            self._print_menu("标签管理", [
                ("1", "查看所有标签"),
                ("2", "查看热门标签"),
                ("3", "创建新标签"),
                ("4", "为书籍添加标签"),
                ("5", "编辑标签"),
                ("6", "删除标签"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", [str(i) for i in range(7)])
            
            if choice == "1":
                self._view_all_tags()
            elif choice == "2":
                self._view_popular_tags()
            elif choice == "3":
                self._create_tag()
            elif choice == "4":
                self._add_tag_to_book()
            elif choice == "5":
                self._edit_tag()
            elif choice == "6":
                self._delete_tag()
            elif choice == "0":
                break
    
    def _view_all_tags(self):
        """查看所有标签"""
        tags = self.tag_manager.get_all_tags()
        
        print("\n【所有标签】")
        if not tags:
            print("暂无标签。")
        else:
            print(f"共 {len(tags)} 个标签:")
            for i, tag in enumerate(tags, 1):
                print(f"  {i:3d}. {tag.name} ({tag.use_count}本书)")
                if tag.description:
                    print(f"       {tag.description}")
        
        self._pause()
    
    def _view_popular_tags(self):
        """查看热门标签"""
        tags = self.tag_manager.get_popular_tags(limit=config.POPULAR_TAGS_LIMIT)
        
        print("\n【热门标签】")
        if not tags:
            print("暂无热门标签。")
        else:
            for i, tag in enumerate(tags, 1):
                print(f"  {i:2d}. {tag.name} ({tag.use_count}本书)")
        
        self._pause()
    
    def _create_tag(self):
        """创建新标签"""
        print("\n【创建新标签】")
        name = self._get_input("标签名称")
        
        if not name:
            print("错误: 标签名称不能为空")
            self._pause()
            return
        
        description = self._get_input("标签描述（可选）", "")
        color = self._get_input("标签颜色（十六进制，如#3498db）", "#3498db")
        
        tag = self.tag_manager.create_tag(
            name=name,
            description=description,
            color=color
        )
        
        if tag:
            print(f"\n创建成功！标签ID: {tag.id}")
        else:
            print(f"\n标签已存在: {name}")
        
        self._pause()
    
    def _add_tag_to_book(self):
        """为书籍添加标签"""
        print("\n【为书籍添加标签】")
        
        try:
            book_id = int(self._get_input("请输入书籍ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        book = self.book_manager.get_book_by_id(book_id)
        if not book:
            print(f"错误: 找不到ID为 {book_id} 的书籍")
            self._pause()
            return
        
        # 显示现有标签
        current_tags = self.tag_manager.get_book_tags(book_id)
        if current_tags:
            print(f"\n当前标签: {', '.join(t.name for t in current_tags)}")
        else:
            print("\n当前标签: 无")
        
        # 输入标签名称
        tag_names_input = self._get_input("请输入标签名称（多个标签用逗号分隔）")
        tag_names = [n.strip() for n in tag_names_input.split(',') if n.strip()]
        
        if not tag_names:
            print("错误: 请输入至少一个标签名称")
            self._pause()
            return
        
        added_count = self.tag_manager.add_tags_to_book(book_id, tag_names)
        print(f"\n成功添加 {added_count} 个标签！")
        
        self._pause()
    
    def _edit_tag(self):
        """编辑标签"""
        try:
            tag_id = int(self._get_input("请输入标签ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        tag = self.tag_manager.get_tag_by_id(tag_id)
        if not tag:
            print(f"错误: 找不到ID为 {tag_id} 的标签")
            self._pause()
            return
        
        print(f"\n【编辑标签】{tag.name}")
        
        new_name = self._get_input("标签名称", tag.name)
        new_desc = self._get_input("标签描述", tag.description or "")
        new_color = self._get_input("标签颜色", tag.color)
        
        updates = {}
        if new_name != tag.name:
            updates['name'] = new_name
        if new_desc != (tag.description or ""):
            updates['description'] = new_desc
        if new_color != tag.color:
            updates['color'] = new_color
        
        if updates:
            if self.tag_manager.update_tag(tag_id, **updates):
                print("\n更新成功！")
            else:
                print("\n更新失败！")
        else:
            print("\n没有修改任何内容。")
        
        self._pause()
    
    def _delete_tag(self):
        """删除标签"""
        try:
            tag_id = int(self._get_input("请输入要删除的标签ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        tag = self.tag_manager.get_tag_by_id(tag_id)
        if not tag:
            print(f"错误: 找不到ID为 {tag_id} 的标签")
            self._pause()
            return
        
        print(f"\n【删除确认】")
        print(f"标签名称: {tag.name}")
        print(f"使用次数: {tag.use_count}")
        
        confirm = self._get_choice("确认删除？(y/n)", ["y", "Y", "n", "N"]).lower() == "y"
        
        if confirm:
            if self.tag_manager.delete_tag(tag_id, remove_from_books=True):
                print("\n删除成功！")
            else:
                print("\n删除失败！")
        else:
            print("\n已取消删除。")
        
        self._pause()
    
    # ========== 搜索菜单 ==========
    
    def search_menu(self):
        """搜索菜单"""
        while True:
            self._print_header()
            self._print_menu("搜索书籍", [
                ("1", "简单关键词搜索"),
                ("2", "高级搜索"),
                ("3", "按分类浏览"),
                ("4", "按标签浏览"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", [str(i) for i in range(5)])
            
            if choice == "1":
                self._simple_search()
            elif choice == "2":
                self._advanced_search()
            elif choice == "3":
                self._browse_by_category()
            elif choice == "4":
                self._browse_by_tag()
            elif choice == "0":
                break
    
    def _simple_search(self):
        """简单关键词搜索"""
        print("\n【简单关键词搜索】")
        keyword = self._get_input("请输入搜索关键词")
        
        if not keyword:
            print("错误: 关键词不能为空")
            self._pause()
            return
        
        page = 1
        page_size = config.SEARCH_PAGE_SIZE
        
        while True:
            results, total = self.search_manager.simple_search(
                keyword=keyword,
                page=page,
                page_size=page_size
            )
            
            total_pages = (total + page_size - 1) // page_size
            
            print(f"\n搜索结果（第 {page}/{total_pages} 页，共 {total} 条）:")
            self._print_book_list([r.book for r in results], page, total)
            
            if total_pages > 1:
                print("\n导航: [P]上一页 [N]下一页")
            print("[V]查看详情 [0]返回")
            
            choice = self._get_input("请选择", "0").upper()
            
            if choice == "0":
                break
            elif choice == "P" and page > 1:
                page -= 1
            elif choice == "N" and page < total_pages:
                page += 1
            elif choice == "V":
                self._view_book_detail()
    
    def _advanced_search(self):
        """高级搜索"""
        print("\n【高级搜索】")
        print("直接回车跳过该条件。")
        
        query = SearchQuery()
        
        keyword = self._get_input("关键词", "")
        if keyword:
            query.keyword = keyword
        
        title_keyword = self._get_input("书名关键词", "")
        if title_keyword:
            query.title_keyword = title_keyword
        
        author_keyword = self._get_input("作者关键词", "")
        if author_keyword:
            query.author_keyword = author_keyword
        
        # 格式选择
        formats = ['pdf', 'txt', 'epub']
        print("\n格式: [0]全部 [1]PDF [2]TXT [3]EPUB")
        fmt_choice = self._get_input("请选择格式", "0")
        if fmt_choice in ['1', '2', '3']:
            query.file_format = formats[int(fmt_choice) - 1]
        
        # 执行搜索
        page = 1
        page_size = config.SEARCH_PAGE_SIZE
        
        while True:
            results, total = self.search_manager.advanced_search(
                search_query=query,
                page=page,
                page_size=page_size
            )
            
            total_pages = (total + page_size - 1) // page_size
            
            print(f"\n搜索结果（第 {page}/{total_pages} 页，共 {total} 条）:")
            self._print_book_list([r.book for r in results], page, total)
            
            if total_pages > 1:
                print("\n导航: [P]上一页 [N]下一页")
            print("[0]返回")
            
            choice = self._get_input("请选择", "0").upper()
            
            if choice == "0":
                break
            elif choice == "P" and page > 1:
                page -= 1
            elif choice == "N" and page < total_pages:
                page += 1
    
    def _browse_by_category(self):
        """按分类浏览"""
        print("\n【按分类浏览】")
        
        # 显示分类树
        categories = self.category_manager.get_root_categories()
        if not categories:
            print("暂无分类。")
            self._pause()
            return
        
        print("请选择分类:")
        print("  0. 全部书籍")
        for i, cat in enumerate(categories, 1):
            count = self.category_manager.get_book_count(cat.id, include_children=True)
            print(f"  {i}. {cat.name} ({count}本书)")
        
        try:
            choice = int(self._get_input("请选择", "0"))
            if choice == 0:
                # 全部书籍
                self._browse_books()
            else:
                cat = categories[choice - 1]
                books, total = self.book_manager.get_books_by_category(
                    cat.id, include_children=True
                )
                self._print_book_list(books, 1, total)
                self._pause()
        except (ValueError, IndexError):
            print("无效选择")
            self._pause()
    
    def _browse_by_tag(self):
        """按标签浏览"""
        print("\n【按标签浏览】")
        
        tags = self.tag_manager.get_popular_tags(limit=config.POPULAR_TAGS_LIMIT)
        if not tags:
            print("暂无标签。")
            self._pause()
            return
        
        print("请选择标签:")
        for i, tag in enumerate(tags, 1):
            print(f"  {i}. {tag.name} ({tag.use_count}本书)")
        
        try:
            choice = int(self._get_input("请选择"))
            if 1 <= choice <= len(tags):
                tag = tags[choice - 1]
                books, total = self.tag_manager.get_books_by_tag(tag.id)
                print(f"\n标签「{tag.name}」下的书籍（共 {total} 本）:")
                self._print_book_list(books, 1, total)
                self._pause()
        except ValueError:
            print("无效选择")
            self._pause()
    
    # ========== 阅读进度菜单 ==========
    
    def reading_menu(self):
        """阅读进度菜单"""
        while True:
            self._print_header()
            self._print_menu("阅读进度", [
                ("1", "最近阅读"),
                ("2", "正在阅读"),
                ("3", "已读完"),
                ("4", "更新阅读进度"),
                ("5", "阅读统计"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", [str(i) for i in range(6)])
            
            if choice == "1":
                self._view_recent_reading()
            elif choice == "2":
                self._view_in_progress()
            elif choice == "3":
                self._view_completed()
            elif choice == "4":
                self._update_reading_progress()
            elif choice == "5":
                self._view_reading_stats()
            elif choice == "0":
                break
    
    def _view_recent_reading(self):
        """查看最近阅读"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        recent = self.reading_manager.get_recent_books(self.current_user.id, limit=config.RECENT_READING_LIMIT)
        
        print("\n【最近阅读】")
        if not recent:
            print("暂无阅读记录。")
        else:
            for i, item in enumerate(recent, 1):
                book = item['book']
                progress = item['progress']
                print(f"{i:2d}. {book.title}")
                print(f"    进度: {item['progress_display']}")
                print(f"    最后阅读: {progress.last_read_at}")
                print()
        
        self._pause()
    
    def _view_in_progress(self):
        """查看正在阅读"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        # 简化实现：获取所有阅读记录，过滤出进行中的
        history, total = self.reading_manager.get_reading_history(
            self.current_user.id, page=1, page_size=100
        )
        
        in_progress = [h for h in history if not h['progress'].is_completed and h['progress'].progress_percent > 0]
        
        print("\n【正在阅读】")
        if not in_progress:
            print("暂无进行中的阅读。")
        else:
            for i, item in enumerate(in_progress, 1):
                print(f"{i:2d}. {item['book'].title}")
                print(f"    进度: {item['progress_display']}")
                print()
        
        self._pause()
    
    def _view_completed(self):
        """查看已读完"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        completed, total = self.reading_manager.get_completed_books(
            self.current_user.id, page=1, page_size=100
        )
        
        print(f"\n【已读完】共 {total} 本")
        if not completed:
            print("暂无已读完的书籍。")
        else:
            for i, item in enumerate(completed, 1):
                print(f"{i:2d}. {item['book'].title}")
                print(f"    完成时间: {item['completed_at']}")
                print()
        
        self._pause()
    
    def _update_reading_progress(self):
        """更新阅读进度"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        try:
            book_id = int(self._get_input("请输入书籍ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        book = self.book_manager.get_book_by_id(book_id)
        if not book:
            print(f"错误: 找不到ID为 {book_id} 的书籍")
            self._pause()
            return
        
        # 获取当前进度
        progress = self.reading_manager.get_progress(self.current_user.id, book_id)
        
        print(f"\n【更新阅读进度】{book.title}")
        if progress:
            print(f"当前进度: 第 {progress.current_page} 页 ({progress.progress_percent:.1f}%)")
        
        try:
            current_page = int(self._get_input("当前页码", str(progress.current_page) if progress else "0"))
            progress_percent = float(self._get_input("进度百分比(0-100)", 
                f"{progress.progress_percent:.1f}" if progress else "0"))
            
            # 阅读时长
            duration_input = self._get_input("本次阅读时长（分钟，可选）", "")
            read_duration_add = int(duration_input) * 60 if duration_input else None
            
            success = self.reading_manager.update_progress(
                user_id=self.current_user.id,
                book_id=book_id,
                current_page=current_page,
                progress_percent=progress_percent,
                read_duration_add=read_duration_add
            )
            
            if success:
                print("\n进度更新成功！")
            else:
                print("\n更新失败！")
                
        except ValueError:
            print("错误: 请输入有效的数字")
        
        self._pause()
    
    def _view_reading_stats(self):
        """查看阅读统计"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        stats = self.reading_manager.get_reading_stats(self.current_user.id)
        
        print("\n" + "=" * 50)
        print("【阅读统计】")
        print("=" * 50)
        print(f"总阅读书籍: {stats['total_reading_records']} 本")
        print(f"已读完: {stats['completed_books']} 本")
        print(f"正在阅读: {stats['in_progress_books']} 本")
        print(f"完成率: {stats['completion_rate']}%")
        print()
        print(f"总阅读时长: {stats['total_duration_display']}")
        print(f"本月阅读: {stats['month_duration_display']}")
        print(f"平均进度: {stats['average_progress_percent']}%")
        print("=" * 50)
        
        self._pause()
    
    # ========== 收藏归档菜单 ==========
    
    def collection_menu(self):
        """收藏与归档菜单"""
        while True:
            self._print_header()
            self._print_menu("收藏与归档", [
                ("1", "我的收藏"),
                ("2", "添加到收藏"),
                ("3", "我的归档"),
                ("4", "归档书籍"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", [str(i) for i in range(5)])
            
            if choice == "1":
                self._view_favorites()
            elif choice == "2":
                self._add_to_favorites()
            elif choice == "3":
                self._view_archives()
            elif choice == "4":
                self._archive_book()
            elif choice == "0":
                break
    
    def _view_favorites(self):
        """查看收藏"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        favorites, total = self.collection_manager.get_user_favorites(
            self.current_user.id, page=1, page_size=100
        )
        
        print(f"\n【我的收藏】共 {total} 本")
        if not favorites:
            print("暂无收藏的书籍。")
        else:
            for i, fav in enumerate(favorites, 1):
                book = fav['book']
                print(f"{i:2d}. {book.title}")
                print(f"    作者: {book.author or '未知'}")
                print(f"    收藏时间: {fav['collected_at']}")
                print()
        
        self._pause()
    
    def _add_to_favorites(self):
        """添加到收藏"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        try:
            book_id = int(self._get_input("请输入书籍ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        book = self.book_manager.get_book_by_id(book_id)
        if not book:
            print(f"错误: 找不到ID为 {book_id} 的书籍")
            self._pause()
            return
        
        if self.collection_manager.add_to_favorites(self.current_user.id, book_id):
            print(f"\n已添加「{book.title}」到收藏！")
        else:
            print(f"\n「{book.title}」已在收藏中。")
        
        self._pause()
    
    def _view_archives(self):
        """查看归档"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        archives, total = self.collection_manager.get_user_archives(
            self.current_user.id, page=1, page_size=100
        )
        
        print(f"\n【我的归档】共 {total} 本")
        if not archives:
            print("暂无归档的书籍。")
        else:
            for i, arch in enumerate(archives, 1):
                book = arch['book']
                print(f"{i:2d}. {book.title}")
                print(f"    作者: {book.author or '未知'}")
                if arch['archive_reason']:
                    print(f"    归档原因: {arch['archive_reason']}")
                print(f"    归档时间: {arch['archived_at']}")
                print()
        
        self._pause()
    
    def _archive_book(self):
        """归档书籍"""
        if not self.current_user:
            print("\n请先登录！")
            self._pause()
            return
        
        try:
            book_id = int(self._get_input("请输入书籍ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        book = self.book_manager.get_book_by_id(book_id)
        if not book:
            print(f"错误: 找不到ID为 {book_id} 的书籍")
            self._pause()
            return
        
        reason = self._get_input("归档原因（可选）", "")
        
        if self.collection_manager.archive_book(self.current_user.id, book_id, reason):
            print(f"\n已归档「{book.title}」！")
        else:
            print(f"\n「{book.title}」已归档或归档失败。")
        
        self._pause()
    
    # ========== 格式转换菜单 ==========
    
    def convert_menu(self):
        """格式转换菜单"""
        while True:
            self._print_header()
            self._print_menu("格式转换", [
                ("1", "查看支持的转换格式"),
                ("2", "转换书籍格式"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", ["1", "2", "0"])
            
            if choice == "1":
                self._view_supported_formats()
            elif choice == "2":
                self._convert_book_format()
            elif choice == "0":
                break
    
    def _view_supported_formats(self):
        """查看支持的转换格式"""
        print("\n【支持的转换格式】")
        print("-" * 50)
        
        for source in ['pdf', 'txt', 'epub']:
            targets = self.convert_manager.get_supported_target_formats(source)
            if targets:
                print(f"{source.upper()} 可转换为: {', '.join(t.upper() for t in targets)}")
        
        print()
        print("提示: 安装 Calibre 可获得更完整的格式转换支持！")
        print("      安装命令: pip install calibre (或从官网下载)")
        self._pause()
    
    def _convert_book_format(self):
        """转换书籍格式"""
        try:
            book_id = int(self._get_input("请输入书籍ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        book = self.book_manager.get_book_by_id(book_id)
        if not book:
            print(f"错误: 找不到ID为 {book_id} 的书籍")
            self._pause()
            return
        
        source_format = book.file_format.lower()
        targets = self.convert_manager.get_supported_target_formats(source_format)
        
        if not targets:
            print(f"\n{source_format.upper()} 格式暂不支持转换。")
            self._pause()
            return
        
        print(f"\n【格式转换】{book.title}")
        print(f"当前格式: {source_format.upper()}")
        print(f"可转换为: {', '.join(t.upper() for t in targets)}")
        
        target_format = self._get_input("请输入目标格式").lower()
        
        if target_format not in targets:
            print(f"错误: 不支持转换为 {target_format.upper()}")
            self._pause()
            return
        
        print(f"\n正在转换为 {target_format.upper()} 格式...")
        print("(这可能需要一些时间，请耐心等待)")
        
        result = self.convert_manager.convert_book(book_id, target_format)
        
        if result.success:
            print(f"\n转换成功！")
            print(f"输出文件: {result.output_path}")
            print(f"文件大小: {result.file_size} 字节")
        else:
            print(f"\n转换失败: {result.error_message}")
            print("\n提示: 安装 Calibre 可获得更好的格式转换支持！")
        
        self._pause()
    
    # ========== 统计分析菜单 ==========
    
    def stats_menu(self):
        """统计分析菜单"""
        while True:
            self._print_header()
            self._print_menu("统计分析", [
                ("1", "基础统计"),
                ("2", "格式统计"),
                ("3", "分类统计"),
                ("4", "热门标签"),
                ("5", "导入趋势"),
                ("6", "导出统计数据"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", [str(i) for i in range(7)])
            
            if choice == "1":
                self._show_basic_stats()
            elif choice == "2":
                self._show_format_stats()
            elif choice == "3":
                self._show_category_stats()
            elif choice == "4":
                self._show_tag_stats()
            elif choice == "5":
                self._show_import_trend()
            elif choice == "6":
                self._export_stats()
            elif choice == "0":
                break
    
    def _show_basic_stats(self):
        """显示基础统计"""
        stats = self.stats_manager.get_basic_stats()
        
        print("\n" + "=" * 50)
        print("【基础统计】")
        print("=" * 50)
        print(f"总书籍数: {stats['total_books']}")
        print(f"  - 有效书籍: {stats['active_books']}")
        print(f"  - 已归档: {stats['archived_books']}")
        print()
        print(f"总分类数: {stats['total_categories']}")
        print(f"总标签数: {stats['total_tags']} (已使用: {stats['used_tags']})")
        print()
        print(f"总用户数: {stats['total_users']}")
        print(f"  - 活跃用户: {stats['active_users']}")
        print()
        print(f"总收藏数: {stats['total_collections']}")
        print(f"总阅读记录: {stats['total_reading_progress']}")
        print()
        print(f"总文件大小: {stats['total_size_display']}")
        print(f"总字数: {stats['total_words_display']}")
        print("=" * 50)
        
        self._pause()
    
    def _show_format_stats(self):
        """显示格式统计"""
        stats = self.stats_manager.get_format_stats()
        
        print("\n" + "=" * 50)
        print("【格式统计】")
        print("=" * 50)
        
        if not stats:
            print("暂无数据")
        else:
            for fmt in stats:
                print(f"{fmt['format_name']}:")
                print(f"  书籍数: {fmt['book_count']} 本 ({fmt['percentage']}%)")
                print(f"  总大小: {fmt['total_size_display']}")
                print()
        
        print("=" * 50)
        self._pause()
    
    def _show_category_stats(self):
        """显示分类统计"""
        stats = self.stats_manager.get_category_stats(include_empty=False)
        
        print("\n" + "=" * 50)
        print("【分类统计】")
        print("=" * 50)
        
        if not stats:
            print("暂无数据")
        else:
            for cat in stats:
                print(f"{cat['category_name']}: {cat['book_count']} 本")
        
        print("=" * 50)
        self._pause()
    
    def _show_tag_stats(self):
        """显示标签统计"""
        stats = self.stats_manager.get_tag_stats(limit=config.POPULAR_TAGS_LIMIT)
        
        print("\n" + "=" * 50)
        print("【热门标签TOP20】")
        print("=" * 50)
        
        if not stats:
            print("暂无数据")
        else:
            for i, tag in enumerate(stats, 1):
                print(f"{i:2d}. {tag['tag_name']}: {tag['use_count']} 本")
        
        print("=" * 50)
        self._pause()
    
    def _show_import_trend(self):
        """显示导入趋势"""
        trend = self.stats_manager.get_import_trend(days=config.IMPORT_TREND_DAYS)
        
        print("\n" + "=" * 50)
        print("【近7天导入趋势】")
        print("=" * 50)
        
        max_count = max(item['book_count'] for item in trend) if trend else 0
        
        for item in trend:
            count = item['book_count']
            # 简单的柱状图
            bar = '█' * (count * 2) if max_count > 0 else ''
            print(f"{item['date']}: {count:2d} 本 {bar}")
        
        print("=" * 50)
        self._pause()
    
    def _export_stats(self):
        """导出统计数据"""
        print("\n【导出统计数据】")
        print("导出格式: [1]JSON [2]CSV [0]取消")
        
        choice = self._get_choice("请选择", ["1", "2", "0"])
        
        if choice == "1":
            output_path = self.stats_manager.export_to_json()
            print(f"\n已导出到: {output_path}")
        elif choice == "2":
            output_path = self.stats_manager.export_books_to_csv()
            print(f"\n已导出到: {output_path}")
        else:
            print("\n已取消导出。")
            return
        
        self._pause()
    
    # ========== 用户管理菜单（管理员） ==========
    
    def user_management_menu(self):
        """用户管理菜单（管理员专用）"""
        if not self.auth_manager.is_admin(self.current_user):
            print("\n权限不足，需要管理员权限！")
            self._pause()
            return
        
        while True:
            self._print_header()
            self._print_menu("用户管理", [
                ("1", "查看所有用户"),
                ("2", "创建新用户"),
                ("3", "编辑用户"),
                ("4", "重置用户密码"),
                ("5", "停用/激活用户"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", [str(i) for i in range(6)])
            
            if choice == "1":
                self._view_all_users()
            elif choice == "2":
                self._create_user()
            elif choice == "3":
                self._edit_user()
            elif choice == "4":
                self._reset_user_password()
            elif choice == "5":
                self._toggle_user_active()
            elif choice == "0":
                break
    
    def _view_all_users(self):
        """查看所有用户"""
        users = self.auth_manager.get_all_users(include_inactive=True)
        
        print("\n【用户列表】")
        if not users:
            print("暂无用户。")
        else:
            print(f"{'ID':<5} {'用户名':<15} {'权限':<10} {'状态':<6} {'最后登录'}")
            print("-" * 60)
            for user in users:
                perm_name = config.get_permission_name(user.permission_level)
                status = "活跃" if user.is_active else "停用"
                last_login = user.last_login.strftime('%Y-%m-%d') if user.last_login else "从未"
                print(f"{user.id:<5} {user.username:<15} {perm_name:<10} {status:<6} {last_login}")
        
        self._pause()
    
    def _create_user(self):
        """创建新用户"""
        print("\n【创建新用户】")
        
        username = self._get_input("用户名")
        if not username:
            print("错误: 用户名不能为空")
            self._pause()
            return
        
        password = self._get_input("密码")
        if not password:
            print("错误: 密码不能为空")
            self._pause()
            return
        
        email = self._get_input("邮箱（可选）", "")
        nickname = self._get_input("昵称（可选）", username)
        
        # 权限级别选择
        print("\n权限级别:")
        print("  1. 普通用户 (USER)")
        print("  2. 编辑 (EDITOR)")
        print("  3. 管理员 (ADMIN)")
        
        perm_choice = self._get_input("请选择权限级别", "1")
        permission_map = {
            "1": AuthManager.PERMISSION_USER,
            "2": AuthManager.PERMISSION_EDITOR,
            "3": AuthManager.PERMISSION_ADMIN
        }
        permission_level = permission_map.get(perm_choice, AuthManager.PERMISSION_USER)
        
        user = self.auth_manager.create_user(
            username=username,
            password=password,
            email=email or None,
            nickname=nickname,
            permission_level=permission_level,
            created_by=self.current_user
        )
        
        if user:
            print(f"\n创建成功！用户ID: {user.id}")
        else:
            print(f"\n创建失败：可能用户名已存在。")
        
        self._pause()
    
    def _edit_user(self):
        """编辑用户"""
        try:
            user_id = int(self._get_input("请输入用户ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        user = self.auth_manager.get_user_by_id(user_id)
        if not user:
            print(f"错误: 找不到ID为 {user_id} 的用户")
            self._pause()
            return
        
        print(f"\n【编辑用户】{user.username}")
        
        new_nickname = self._get_input("昵称", user.nickname or user.username)
        new_email = self._get_input("邮箱", user.email or "")
        
        updates = {}
        if new_nickname != (user.nickname or user.username):
            updates['nickname'] = new_nickname
        if new_email != (user.email or ""):
            updates['email'] = new_email or None
        
        if updates:
            if self.auth_manager.update_user(user_id, self.current_user, **updates):
                print("\n更新成功！")
            else:
                print("\n更新失败！")
        else:
            print("\n没有修改任何内容。")
        
        self._pause()
    
    def _reset_user_password(self):
        """重置用户密码"""
        try:
            user_id = int(self._get_input("请输入用户ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        user = self.auth_manager.get_user_by_id(user_id)
        if not user:
            print(f"错误: 找不到ID为 {user_id} 的用户")
            self._pause()
            return
        
        print(f"\n【重置密码】{user.username}")
        new_password = self._get_input("请输入新密码")
        
        if not new_password:
            print("错误: 密码不能为空")
            self._pause()
            return
        
        if self.auth_manager.reset_password(user_id, new_password, self.current_user):
            print("\n密码重置成功！")
        else:
            print("\n密码重置失败！")
        
        self._pause()
    
    def _toggle_user_active(self):
        """停用/激活用户"""
        try:
            user_id = int(self._get_input("请输入用户ID"))
        except ValueError:
            print("错误: 请输入有效的数字ID")
            self._pause()
            return
        
        user = self.auth_manager.get_user_by_id(user_id)
        if not user:
            print(f"错误: 找不到ID为 {user_id} 的用户")
            self._pause()
            return
        
        current_status = "活跃" if user.is_active else "停用"
        print(f"\n【用户状态】{user.username}")
        print(f"当前状态: {current_status}")
        
        if user.is_active:
            action = self._get_choice("是否停用该用户？(y/n)", ["y", "Y", "n", "N"]).lower() == "y"
            if action:
                self.auth_manager.deactivate_user(user_id, self.current_user)
                print("\n已停用用户。")
        else:
            action = self._get_choice("是否激活该用户？(y/n)", ["y", "Y", "n", "N"]).lower() == "y"
            if action:
                self.auth_manager.activate_user(user_id, self.current_user)
                print("\n已激活用户。")
        
        self._pause()
    
    # ========== 系统设置菜单（管理员） ==========
    
    def system_settings_menu(self):
        """系统设置菜单"""
        if not self.auth_manager.is_admin(self.current_user):
            print("\n权限不足，需要管理员权限！")
            self._pause()
            return
        
        while True:
            self._print_header()
            self._print_menu("系统设置", [
                ("1", "初始化默认分类"),
                ("2", "初始化默认标签"),
                ("3", "查看系统统计"),
                ("0", "返回主菜单")
            ])
            
            choice = self._get_choice("请选择", ["1", "2", "3", "0"])
            
            if choice == "1":
                self._init_default_categories()
            elif choice == "2":
                self._init_default_tags()
            elif choice == "3":
                self._show_system_stats()
            elif choice == "0":
                break
    
    def _init_default_categories(self):
        """初始化默认分类"""
        print("\n【初始化默认分类】")
        count = self.category_manager.create_default_categories()
        print(f"创建了 {count} 个分类。")
        self._pause()
    
    def _init_default_tags(self):
        """初始化默认标签"""
        print("\n【初始化默认标签】")
        count = self.tag_manager.create_default_tags()
        print(f"创建了 {count} 个标签。")
        self._pause()
    
    def _show_system_stats(self):
        """显示系统统计"""
        basic = self.stats_manager.get_basic_stats()
        user_stats = self.auth_manager.get_user_stats()
        
        print("\n" + "=" * 60)
        print("【系统统计】")
        print("=" * 60)
        print(f"系统版本: {config.SYSTEM_VERSION}")
        print(f"数据目录: {config.DATA_DIR}")
        print()
        print(f"总书籍数: {basic['total_books']}")
        print(f"总分类数: {basic['total_categories']}")
        print(f"总标签数: {basic['total_tags']}")
        print(f"总用户数: {basic['total_users']}")
        print()
        print(f"总文件大小: {basic['total_size_display']}")
        print("=" * 60)
        self._pause()


# ========== 主程序入口 ==========

def main():
    """主程序入口"""
    print("\n" + "=" * 60)
    print("       个人海量电子书库分类检索管理系统 v1.0.0")
    print("=" * 60)
    
    # 创建CLI实例
    cli = EBookLibraryCLI()
    
    # 初始化系统
    try:
        cli._init_system()
    except Exception as e:
        print(f"\n系统初始化失败: {e}")
        print("请检查依赖是否正确安装。")
        sys.exit(1)
    
    # 显示欢迎信息
    print("\n欢迎使用电子书库管理系统！")
    print("默认管理员账户: 用户名=admin, 密码=admin123")
    print("首次登录后请及时修改密码。")
    
    # 进入登录菜单
    cli.login_menu()


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description='个人海量电子书库分类检索管理系统',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
使用示例:
  python cli.py              启动交互式模式
  python cli.py --help       显示帮助信息
        '''
    )
    
    parser.add_argument(
        '--version', '-v',
        action='version',
        version=f'电子书库管理系统 v{config.SYSTEM_VERSION}'
    )
    
    return parser.parse_args()


if __name__ == '__main__':
    args = parse_args()
    main()