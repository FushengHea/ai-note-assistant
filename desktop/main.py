import json
import os
import base64
import threading
import webbrowser
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox, simpledialog, ttk
from pathlib import Path

import requests


class RoundedCard(tk.Canvas):
    """Canvas-backed rounded container with a regular Frame for child widgets."""

    def __init__(self, parent, card_bg="#ffffff", radius=10):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, borderwidth=0)
        self.card_bg = card_bg
        self.radius = radius
        self.body = tk.Frame(self, bg=card_bg)
        self._window = self.create_window(1, 1, anchor="nw", window=self.body)
        self.bind("<Configure>", self._redraw)
        self.body.bind("<Configure>", self._sync_request)

    def _sync_request(self, _event=None):
        requested = self.body.winfo_reqheight() + 20
        if requested > 20 and self.winfo_reqheight() != requested:
            self.configure(height=requested)

    def _redraw(self, _event=None):
        width, height = max(self.winfo_width(), 2), max(self.winfo_height(), 2)
        self.delete("card-bg")
        radius = min(self.radius, width // 2, height // 2)
        points = [
            radius, 1, width-radius, 1, width-1, 1, width-1, radius,
            width-1, height-radius, width-1, height-1, width-radius, height-1,
            radius, height-1, 1, height-1, 1, height-radius, 1, radius, 1, 1,
        ]
        self.create_polygon(
            points, smooth=True, splinesteps=20, fill=self.card_bg,
            outline="#dfe5ef", tags="card-bg"
        )
        self.tag_lower("card-bg")
        self.coords(self._window, 10, 10)
        self.itemconfigure(self._window, width=max(width - 20, 1), height=max(height - 20, 1))

    def set_colors(self, outer_bg, card_bg):
        self.card_bg = card_bg
        self.configure(bg=outer_bg)
        self.body.configure(bg=card_bg)
        self._redraw()


@dataclass
class NoteDraft:
    text: str = ""
    citations: list[dict] = field(default_factory=list)


class AINoteAssistant:
    def __init__(self, root):
        self.root = root
        self._preferences_path = Path(__file__).with_name("preferences.json")
        self.preferences = self._load_preferences()
        self.theme_mode = self.preferences.get("theme", "system")
        self.root.title("AI 笔记助手")
        self.root.geometry("1280x820")
        self.root.minsize(1120, 700)

        self.api_base = os.getenv("AI_NOTE_API_BASE", "http://localhost:8000/api")
        self.web_portal_url = os.getenv("AI_NOTE_WEB_URL", "http://localhost:8000")

        self.file_path = None
        self.generated_file_path = None
        self._note_drafts: dict[int | None, NoteDraft] = {}

        # AI 提供商数据
        self._provider_ids: list[str] = []
        self._provider_labels: list[str] = []

        # 异步处理状态
        self._thread_error: str | None = None
        self._process_thread: threading.Thread | None = None

        # 笔记数据缓存
        self._notes_data: list[dict] = []
        self._knowledge_data: list[dict] = []
        self._qa_thread: threading.Thread | None = None
        self._qa_result: dict | None = None
        self._qa_error: str | None = None
        self._conversation_data: list[dict] = []
        self._conversation_id: int | None = None
        self._qa_citations: list[dict] = []
        self._nav_buttons = {}
        self._background_thread: threading.Thread | None = None
        self._background_result = None
        self._background_error: str | None = None
        self._background_success = None
        self._background_failure = None
        self._pdf_document_id = None
        self._pdf_page = 1
        self._preview_photo = None
        self._search_results = []
        self._active_course_id = None
        self._course_source_id = None
        self._course_conversation_id = None
        self._course_citations = []
        self._course_tool_buttons = {}
        self._course_tool_views = {}

        self._configure_window()
        self.create_widgets()
        self._apply_theme()
        self._bind_shortcuts()
        self.refresh_providers()

    def _load_preferences(self):
        try:
            return json.loads(self._preferences_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {"theme": "system"}

    def _save_preferences(self):
        self._preferences_path.write_text(
            json.dumps(self.preferences, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    @staticmethod
    def _system_theme():
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
        except Exception:
            return "light"

    def _resolved_theme(self):
        return self._system_theme() if self.theme_mode == "system" else self.theme_mode

    def _configure_window(self):
        self.root.configure(bg="#f5f7fb")
        self.root.option_add("*Font", ("Microsoft YaHei UI", 10))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#f5f7fb")
        style.configure("Header.TFrame", background="#111827")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("TLabel", background="#f4f6fb", foreground="#24324a")
        style.configure("Header.TLabel", background="#1f2a44", foreground="#ffffff")
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 20, "bold"), background="#1f2a44", foreground="#ffffff")
        style.configure("Subtitle.TLabel", font=("Microsoft YaHei UI", 10), background="#1f2a44", foreground="#d7e1f2")
        style.configure("Accent.TButton", font=("Microsoft YaHei UI", 10, "bold"), padding=(16, 11), borderwidth=0)
        style.map("Accent.TButton", background=[("active", "#4f46e5"), ("!disabled", "#6366f1")], foreground=[("!disabled", "#ffffff")])
        style.configure("Ghost.TButton", font=("Microsoft YaHei UI", 10), padding=(12, 10))
        style.map("Ghost.TButton", background=[("active", "#e8eef9"), ("!disabled", "#eef3fb")], foreground=[("!disabled", "#24324a")])
        style.configure("Danger.TButton", font=("Microsoft YaHei UI", 10), padding=(12, 10), borderwidth=0)
        style.map("Danger.TButton", background=[("active", "#b91c1c"), ("!disabled", "#dc2626")], foreground=[("!disabled", "#ffffff")])
        style.configure("TNotebook", background="#f4f6fb", borderwidth=0)
        # 页面由左侧工作区导航切换；隐藏 Notebook 自带标签，避免重复导航。
        style.layout("TNotebook.Tab", [])
        style.configure("Status.TLabel", background="#eef2ff", foreground="#475569", padding=(14, 8))
        style.configure("Treeview", background="#ffffff", fieldbackground="#ffffff", foreground="#334155", rowheight=34, borderwidth=0)
        style.configure("Treeview.Heading", background="#f1f5f9", foreground="#334155", font=("Microsoft YaHei UI", 10, "bold"), padding=8)
        style.layout("Nav.TNotebook", [("Notebook.client", {"sticky": "nswe"})])
        style.configure("Nav.TNotebook", tabmargins=0, borderwidth=0)

    def _bind_shortcuts(self):
        self.root.bind_all("<Control-k>", lambda _e: (self._open_global_search(), "break")[1])
        self.root.bind_all("<Control-n>", lambda _e: (self._create_note(), "break")[1])
        self.root.bind_all("<Control-Return>", lambda _e: (self._shortcut_send_question(), "break")[1])
        self.root.bind_all("<F5>", lambda _e: self._refresh_current_workspace())

    def _refresh_current_workspace(self):
        selected = self.tab_control.select()
        if selected == str(self.home_tab):
            self._load_dashboard()
        elif selected == str(self.notes_tab):
            self._load_notes()
        elif selected == str(self.plan_tab):
            self._refresh_study_plans()
        elif selected in (str(self.knowledge_tab), str(self.qa_tab)):
            self._load_knowledge_bases()
        elif selected == str(self.course_detail_tab):
            self._load_knowledge_bases()
            self._refresh_course_workspace()

    def _shortcut_send_question(self):
        self._select_workspace(self.qa_tab)
        if self.qa_question.get().strip():
            self._ask_agent()
        else:
            self.qa_question.focus_set()

    def _apply_theme(self):
        palettes = {
            "light": {
                "app": "#f5f7fb", "surface": "#ffffff", "muted": "#f8fafc",
                "soft": "#eef2ff", "text": "#1e293b", "secondary": "#64748b",
                "border": "#dfe5ef", "brand": "#4f46e5",
            },
            "dark": {
                "app": "#0f172a", "surface": "#182235", "muted": "#111c2f",
                "soft": "#202c46", "text": "#e5e7eb", "secondary": "#94a3b8",
                "border": "#334155", "brand": "#6366f1",
            },
        }
        palette = palettes[self._resolved_theme()]
        self.colors = palette
        self.root.configure(bg=palette["app"])
        style = ttk.Style()
        style.configure("TFrame", background=palette["app"])
        style.configure("TLabel", background=palette["app"], foreground=palette["text"])
        style.configure("TNotebook", background=palette["app"])
        style.configure("Treeview", background=palette["surface"], fieldbackground=palette["surface"], foreground=palette["text"])
        style.configure("Treeview.Heading", background=palette["soft"], foreground=palette["text"])
        style.configure("Status.TLabel", background=palette["soft"], foreground=palette["secondary"])
        style.map("Accent.TButton", background=[("active", palette["brand"]), ("!disabled", palette["brand"])], foreground=[("!disabled", "#ffffff")])
        style.map("Ghost.TButton", background=[("active", palette["border"]), ("!disabled", palette["soft"])], foreground=[("!disabled", palette["text"])])
        bg_semantics = {
            "#f5f7fb": "app", "#f4f6fb": "app", "#0f172a": "app",
            "#ffffff": "surface", "#182235": "surface",
            "#f8fafc": "muted", "#fbfcfe": "muted", "#111c2f": "muted",
            "#eef2ff": "soft", "#eaf0fb": "soft", "#202c46": "soft",
        }
        fg_semantics = {
            "#1d2433": "text", "#1e293b": "text", "#0f172a": "text",
            "#1f2a44": "text", "#24324a": "text", "#334155": "text",
            "#e5e7eb": "text", "#475569": "secondary", "#64748b": "secondary",
            "#6a7485": "secondary", "#94a3b8": "secondary",
        }

        def recolor(widget):
            if isinstance(widget, RoundedCard):
                widget.set_colors(palette["app"], palette["surface"])
            else:
                try:
                    current = str(widget.cget("bg")).lower()
                    if current in bg_semantics:
                        widget.configure(bg=palette[bg_semantics[current]])
                except (tk.TclError, AttributeError):
                    pass
            try:
                current_fg = str(widget.cget("fg")).lower()
                if current_fg in fg_semantics:
                    widget.configure(fg=palette[fg_semantics[current_fg]])
            except (tk.TclError, AttributeError):
                pass
            if isinstance(widget, (tk.Text, tk.Entry)):
                try:
                    widget.configure(insertbackground=palette["text"])
                except tk.TclError:
                    pass
            if isinstance(widget, tk.Listbox):
                widget.configure(selectbackground=palette["brand"], selectforeground="#ffffff")
            for child in widget.winfo_children():
                recolor(child)

        recolor(self.root)
        if hasattr(self, "tab_control"):
            selected = self.tab_control.select()
            if selected == str(getattr(self, "course_detail_tab", "")):
                selected = str(self.knowledge_tab)
            for key, button in self._nav_buttons.items():
                button.configure(bg=palette["brand"] if key == selected else "#172033")
        if getattr(self, "_active_course_tool", None):
            self._select_course_tool(self._active_course_tool)

    def open_appearance_settings(self):
        win = tk.Toplevel(self.root)
        win.title("外观设置")
        win.geometry("390x280")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()
        win.configure(bg=self.colors["surface"])
        tk.Label(
            win, text="界面主题", font=("Microsoft YaHei UI", 15, "bold"),
            bg=self.colors["surface"], fg=self.colors["text"],
        ).pack(anchor="w", padx=24, pady=(24, 6))
        tk.Label(
            win, text="跟随系统会读取 Windows 的应用颜色模式。",
            bg=self.colors["surface"], fg=self.colors["secondary"],
        ).pack(anchor="w", padx=24, pady=(0, 14))
        value = tk.StringVar(value=self.theme_mode)
        for text, mode in (("跟随系统", "system"), ("浅色模式", "light"), ("深色模式", "dark")):
            tk.Radiobutton(
                win, text=text, variable=value, value=mode,
                bg=self.colors["surface"], fg=self.colors["text"],
                selectcolor=self.colors["soft"], activebackground=self.colors["surface"],
            ).pack(anchor="w", padx=28, pady=5)

        def save():
            self.theme_mode = value.get()
            self.preferences["theme"] = self.theme_mode
            self._save_preferences()
            self._apply_theme()
            win.destroy()

        ttk.Button(win, text="应用", style="Accent.TButton", command=save).pack(side=tk.RIGHT, padx=24, pady=20)

    def create_widgets(self):
        header = tk.Frame(self.root, bg="#111827", height=104)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        header_left = tk.Frame(header, bg="#111827")
        header_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=24, pady=18)

        tk.Label(
            header_left,
            text="✦  AI 学习空间",
            font=("Microsoft YaHei UI", 22, "bold"),
            bg="#111827",
            fg="#ffffff"
        ).pack(anchor="w")
        tk.Label(
            header_left,
            text="课程学习 · 资料工作区 · 智能问答",
            font=("Microsoft YaHei UI", 10),
            bg="#111827",
            fg="#a5b4fc"
        ).pack(anchor="w", pady=(8, 0))

        header_right = tk.Frame(header, bg="#111827")
        header_right.pack(side=tk.RIGHT, padx=20, pady=26)
        ttk.Button(header_right, text="打开网页端", style="Ghost.TButton", command=self.open_web_portal).pack(side=tk.RIGHT, padx=6)
        ttk.Button(header_right, text="检查后端连接", style="Ghost.TButton", command=self.check_backend).pack(side=tk.RIGHT, padx=6)

        main = tk.Frame(self.root, bg="#f5f7fb")
        main.pack(fill=tk.BOTH, expand=True)

        sidebar = tk.Frame(main, bg="#172033", width=190)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        workspace = tk.Frame(main, bg="#f5f7fb")
        workspace.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=18, pady=16)

        content_card = self._create_card(workspace)
        content_card.pack(fill=tk.BOTH, expand=True)

        self._build_content_section(content_card.body)
        self._build_sidebar(sidebar)

        # 进度条（处理中显示）
        self.progress = ttk.Progressbar(
            self.root, mode="indeterminate", length=200
        )

        self.status_var = tk.StringVar(value="就绪。请选择文件并开始处理。")
        status = ttk.Label(self.root, textvariable=self.status_var, style="Status.TLabel", anchor="w")
        status.pack(fill=tk.X, side=tk.BOTTOM)
        self.root.after(200, self._load_dashboard)

    def _create_card(self, parent):
        return RoundedCard(parent, card_bg="#ffffff", radius=10)

    def _build_sidebar(self, parent):
        tk.Label(
            parent, text="工作区", font=("Microsoft YaHei UI", 10, "bold"),
            bg="#172033", fg="#94a3b8"
        ).pack(anchor="w", padx=20, pady=(22, 10))
        entries = [
            ("首页", self.home_tab),
            ("我的课程", self.knowledge_tab),
            ("AI 问答", self.qa_tab),
            ("笔记", self.notes_tab),
            ("学习计划", self.plan_tab),
            ("设置", self.settings_tab),
        ]
        for label, page in entries:
            button = tk.Button(
                parent, text=label, anchor="w", relief=tk.FLAT, borderwidth=0,
                font=("Microsoft YaHei UI", 10, "bold"), bg="#172033", fg="#cbd5e1",
                activebackground="#273449", activeforeground="#ffffff",
                command=lambda target=page: self._select_workspace(target),
                padx=20, pady=11, cursor="hand2",
            )
            button.pack(fill=tk.X, padx=8, pady=2)
            self._nav_buttons[str(page)] = button
        tk.Label(
            parent, text="Ctrl+K 搜索  ·  Ctrl+N 笔记", bg="#172033", fg="#64748b",
            font=("Microsoft YaHei UI", 8),
        ).pack(side=tk.BOTTOM, anchor="w", padx=18, pady=18)
        self._select_workspace(self.home_tab)

    def _select_workspace(self, page, nav_page=None):
        self.tab_control.select(page)
        selected = str(nav_page or (self.knowledge_tab if page == getattr(self, "course_detail_tab", None) else page))
        brand = getattr(self, "colors", {}).get("brand", "#4f46e5")
        for key, button in self._nav_buttons.items():
            button.config(
                bg=brand if key == selected else "#172033",
                fg="#ffffff" if key == selected else "#cbd5e1",
            )

    def _build_control_section(self, parent):
        top = tk.Frame(parent, bg="#ffffff")
        top.pack(fill=tk.X, padx=18, pady=(16, 10))

        left = tk.Frame(top, bg="#ffffff")
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(left, text="当前文件", font=("Microsoft YaHei UI", 11, "bold"), bg="#ffffff", fg="#1f2a44").pack(anchor="w")
        self.selected_file_label = tk.Label(left, text="未选择文件", bg="#ffffff", fg="#6a7485", anchor="w")
        self.selected_file_label.pack(fill=tk.X, pady=(6, 0))

        right = tk.Frame(top, bg="#ffffff")
        right.pack(side=tk.RIGHT)

        ttk.Button(right, text="浏览文件", style="Ghost.TButton", command=self.select_file).pack(side=tk.LEFT, padx=6)
        ttk.Button(right, text="上传并处理", style="Accent.TButton", command=self.upload_and_process).pack(side=tk.LEFT, padx=6)
        self.save_file_button = ttk.Button(right, text="保存生成文档", style="Ghost.TButton", command=self.save_docx_file, state=tk.DISABLED)
        self.save_file_button.pack(side=tk.LEFT, padx=6)

        # ── AI 选择行 ──
        ai_row = tk.Frame(parent, bg="#ffffff")
        ai_row.pack(fill=tk.X, padx=18, pady=(0, 16))

        ai_left = tk.Frame(ai_row, bg="#ffffff")
        ai_left.pack(side=tk.LEFT)
        tk.Label(
            ai_left, text="AI 模型",
            font=("Microsoft YaHei UI", 11, "bold"),
            bg="#ffffff", fg="#1f2a44"
        ).pack(side=tk.LEFT)

        self.ai_var = tk.StringVar()
        self.ai_selector = ttk.Combobox(
            ai_left, textvariable=self.ai_var,
            state="readonly", width=28,
            font=("Microsoft YaHei UI", 10)
        )
        self.ai_selector.pack(side=tk.LEFT, padx=(12, 0))

        ai_right = tk.Frame(ai_row, bg="#ffffff")
        ai_right.pack(side=tk.RIGHT)
        ttk.Button(
            ai_right, text="管理 AI 配置",
            style="Ghost.TButton",
            command=self.open_settings
        ).pack(side=tk.LEFT)

    def _build_content_section(self, parent):
        self.tab_control = ttk.Notebook(parent, style="Nav.TNotebook")
        self.tab_control.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        self.home_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.knowledge_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.course_detail_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.qa_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.notes_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.plan_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.settings_tab = tk.Frame(self.tab_control, bg="#ffffff")
        # 兼容原有文档处理流程；处理结果现在显示在课程工作区内。
        self.text_tab = self.course_detail_tab
        self.summary_tab = self.course_detail_tab

        self.tab_control.add(self.home_tab, text="  首页  ")
        self.tab_control.add(self.knowledge_tab, text="  我的课程  ")
        self.tab_control.add(self.course_detail_tab, text="  课程工作区  ")
        self.tab_control.add(self.qa_tab, text="  AI 问答  ")
        self.tab_control.add(self.notes_tab, text="  笔记  ")
        self.tab_control.add(self.plan_tab, text="  学习计划  ")
        self.tab_control.add(self.settings_tab, text="  设置  ")
        self.tab_control.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self._build_home_tab()
        self._build_knowledge_tab()
        self._build_course_detail_tab()
        self._build_qa_tab()
        self._build_notes_tab()
        self._build_plan_tab()
        self._build_settings_tab()

    def _build_notes_tab(self):
        notes_toolbar = tk.Frame(self.notes_tab, bg="#ffffff")
        notes_toolbar.pack(fill=tk.X, padx=12, pady=(12, 6))

        tk.Label(
            notes_toolbar, text="历史笔记",
            font=("Microsoft YaHei UI", 12, "bold"),
            bg="#ffffff", fg="#1f2a44"
        ).pack(side=tk.LEFT)

        ttk.Button(
            notes_toolbar, text="删除选中", style="Danger.TButton",
            command=self._delete_note
        ).pack(side=tk.RIGHT, padx=4)
        ttk.Button(
            notes_toolbar, text="查看详情", style="Ghost.TButton",
            command=self._view_note
        ).pack(side=tk.RIGHT, padx=4)
        ttk.Button(
            notes_toolbar, text="刷新列表", style="Ghost.TButton",
            command=self._load_notes
        ).pack(side=tk.RIGHT, padx=4)
        ttk.Button(
            notes_toolbar, text="＋ 新建笔记", style="Accent.TButton",
            command=self._create_note
        ).pack(side=tk.RIGHT, padx=4)

        columns = ("标题", "时间", "摘要预览")
        self.notes_tree = ttk.Treeview(
            self.notes_tab, columns=columns,
            show="headings", height=10
        )
        for col in columns:
            self.notes_tree.heading(col, text=col)
        self.notes_tree.column("标题", width=180)
        self.notes_tree.column("时间", width=150)
        self.notes_tree.column("摘要预览", width=320)
        self.notes_tree.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))
        self.notes_empty = tk.Label(
            self.notes_tab, text="还没有笔记\n\n点击“新建笔记”记录第一个想法",
            font=("Microsoft YaHei UI", 11), bg="#ffffff", fg="#64748b", justify="center"
        )

        # 双击查看笔记详情
        self.notes_tree.bind("<Double-1>", lambda e: self._view_note())

    def _build_course_detail_tab(self):
        head = tk.Frame(self.course_detail_tab, bg="#ffffff")
        head.pack(fill=tk.X, padx=18, pady=(14, 10))
        ttk.Button(
            head, text="← 返回课程", style="Ghost.TButton",
            command=lambda: self._select_workspace(self.knowledge_tab),
        ).pack(side=tk.LEFT, padx=(0, 12))
        title_box = tk.Frame(head, bg="#ffffff")
        title_box.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.course_title_var = tk.StringVar(value="课程工作区")
        self.course_description_var = tk.StringVar(value="从“我的课程”选择课程后开始学习")
        tk.Label(
            title_box, textvariable=self.course_title_var,
            font=("Microsoft YaHei UI", 15, "bold"), bg="#ffffff", fg="#0f172a",
        ).pack(anchor="w")
        tk.Label(
            title_box, textvariable=self.course_description_var,
            font=("Microsoft YaHei UI", 9), bg="#ffffff", fg="#64748b",
        ).pack(anchor="w", pady=(3, 0))
        ttk.Button(head, text="添加资料", style="Accent.TButton", command=self._add_knowledge_file).pack(side=tk.RIGHT)

        body = tk.Frame(self.course_detail_tab, bg="#ffffff")
        body.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 16))

        sources = tk.Frame(body, bg="#f8fafc", width=205, highlightthickness=1, highlightbackground="#e2e8f0")
        sources.pack(side=tk.LEFT, fill=tk.Y)
        sources.pack_propagate(False)
        tk.Label(sources, text="资料来源", font=("Microsoft YaHei UI", 11, "bold"), bg="#f8fafc", fg="#1e293b").pack(anchor="w", padx=12, pady=(12, 3))
        tk.Label(sources, text="勾选要用于摘要或问答的资料", bg="#f8fafc", fg="#64748b", font=("Microsoft YaHei UI", 8)).pack(anchor="w", padx=12, pady=(0, 8))
        self.course_sources = tk.Listbox(
            sources, selectmode=tk.MULTIPLE, exportselection=False, relief=tk.FLAT,
            bg="#f8fafc", fg="#334155", selectbackground="#c7d2fe", activestyle="underline",
        )
        self.course_sources.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.course_sources.bind("<ButtonRelease-1>", self._preview_course_source)
        self.course_sources.bind("<Return>", lambda _e: self._preview_course_source())
        self.course_sources.bind("<<ListboxSelect>>", lambda _e: self._update_course_scope_label())
        self.course_sources.bind("<Double-1>", lambda _e: self._open_course_source())
        source_actions = tk.Frame(sources, bg="#f8fafc")
        source_actions.pack(fill=tk.X, padx=8, pady=(0, 8))
        ttk.Button(source_actions, text="全选", style="Ghost.TButton", command=self._select_all_course_sources).pack(side=tk.LEFT)
        ttk.Button(source_actions, text="打开", style="Ghost.TButton", command=self._open_course_source).pack(side=tk.RIGHT)
        self.delete_course_source_button = ttk.Button(
            sources, text="删除当前资料", style="Danger.TButton",
            command=self._delete_course_source, state=tk.DISABLED,
        )
        self.delete_course_source_button.pack(fill=tk.X, padx=8, pady=(0, 8))

        middle = tk.Frame(body, bg="#ffffff", highlightthickness=1, highlightbackground="#e2e8f0")
        middle.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10)
        process = tk.Frame(middle, bg="#ffffff")
        process.pack(fill=tk.X, padx=10, pady=(10, 6))
        self.selected_file_label = tk.Label(process, text="本地文档（可选）", bg="#ffffff", fg="#64748b", anchor="w")
        self.selected_file_label.pack(side=tk.LEFT)
        ttk.Button(process, text="处理", style="Accent.TButton", command=self.upload_and_process).pack(side=tk.RIGHT, padx=4)
        ttk.Button(process, text="选择", style="Ghost.TButton", command=self.select_file).pack(side=tk.RIGHT, padx=4)

        model_row = tk.Frame(middle, bg="#ffffff")
        model_row.pack(fill=tk.X, padx=10, pady=(0, 8))
        tk.Label(model_row, text="AI 模型", bg="#ffffff", fg="#64748b").pack(side=tk.LEFT)
        self.ai_var = tk.StringVar()
        self.ai_selector = ttk.Combobox(model_row, textvariable=self.ai_var, state="readonly", width=23)
        self.ai_selector.pack(side=tk.LEFT, padx=8)

        tools = tk.Frame(middle, bg="#eef2ff")
        tools.pack(fill=tk.X, padx=10)
        for key, label in (("source", "资料预览"), ("summary", "摘要与笔记"), ("quiz", "测验"), ("mindmap", "导图")):
            button = tk.Button(
                tools, text=label, relief=tk.FLAT, borderwidth=0, cursor="hand2",
                bg="#eef2ff", fg="#475569", padx=10, pady=7,
                command=lambda target=key: self._select_course_tool(target),
            )
            button.pack(side=tk.LEFT)
            self._course_tool_buttons[key] = button

        host = tk.Frame(middle, bg="#fbfcfe")
        host.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        for key in ("source", "summary", "quiz", "mindmap"):
            view = tk.Frame(host, bg="#fbfcfe")
            view.place(relx=0, rely=0, relwidth=1, relheight=1)
            self._course_tool_views[key] = view

        self.text_preview = tk.Text(self._course_tool_views["source"], wrap=tk.WORD, bg="#fbfcfe", fg="#1d2433", relief=tk.FLAT, padx=14, pady=12, insertbackground="#1d2433")
        self.text_preview.pack(fill=tk.BOTH, expand=True)
        self.text_preview.insert("1.0", "从左侧选择资料，在这里查看已提取的正文。")

        note_view = self._course_tool_views["summary"]
        summary_actions = tk.Frame(note_view, bg="#fbfcfe")
        summary_actions.pack(fill=tk.X, padx=10, pady=(8, 0))
        ttk.Button(summary_actions, text="生成所选资料摘要", style="Accent.TButton", command=self._summarize_course_source).pack(side=tk.LEFT)
        self.save_file_button = ttk.Button(summary_actions, text="导出 Word", style="Ghost.TButton", command=self.save_docx_file, state=tk.DISABLED)
        self.save_file_button.pack(side=tk.RIGHT)
        ttk.Button(summary_actions, text="保存到笔记", style="Ghost.TButton", command=self._save_course_note).pack(side=tk.RIGHT, padx=4)
        self.course_note_editor = tk.Text(note_view, wrap=tk.WORD, bg="#fbfcfe", fg="#1d2433", relief=tk.FLAT, padx=14, pady=12, insertbackground="#1d2433", undo=True)
        self.note_citations_panel = tk.Frame(note_view, bg="#fbfcfe")
        tk.Label(self.note_citations_panel, text="引用来源", bg="#fbfcfe", fg="#334155").pack(side=tk.LEFT, anchor="n")
        ttk.Button(self.note_citations_panel, text="查看来源", style="Ghost.TButton", command=self._view_note_citation).pack(side=tk.RIGHT, anchor="n")
        self.note_citations = tk.Listbox(
            self.note_citations_panel, height=3, exportselection=False,
            bg="#fbfcfe", fg="#334155", relief=tk.FLAT,
        )
        self.note_citations.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        self.note_citations.bind("<Double-1>", lambda _event: self._view_note_citation())
        self.note_citations.bind("<Return>", lambda _event: self._view_note_citation())
        self.course_note_editor.pack(fill=tk.BOTH, expand=True)
        self.course_note_editor.bind("<<Modified>>", self._on_note_draft_modified)

        for key, action, placeholder in (
            ("quiz", "生成测验", "点击“生成测验”，Agent 会基于已勾选资料出题并附参考答案。"),
            ("mindmap", "生成知识导图", "点击“生成知识导图”，Agent 会输出可复习的层级知识结构。"),
        ):
            row = tk.Frame(self._course_tool_views[key], bg="#fbfcfe")
            row.pack(fill=tk.X, padx=10, pady=(8, 0))
            ttk.Button(row, text=action, style="Accent.TButton", command=lambda kind=key: self._generate_course_material(kind)).pack(side=tk.RIGHT)
            output = tk.Text(self._course_tool_views[key], wrap=tk.WORD, bg="#fbfcfe", fg="#1d2433", relief=tk.FLAT, padx=14, pady=12)
            output.pack(fill=tk.BOTH, expand=True)
            output.insert("1.0", placeholder)
            setattr(self, f"course_{key}_output", output)

        assistant = tk.Frame(body, bg="#f8fafc", width=260, highlightthickness=1, highlightbackground="#e2e8f0")
        assistant.pack(side=tk.RIGHT, fill=tk.Y)
        assistant.pack_propagate(False)
        tk.Label(assistant, text="AI 助手", font=("Microsoft YaHei UI", 11, "bold"), bg="#f8fafc", fg="#1e293b").pack(anchor="w", padx=12, pady=(12, 2))
        self.course_scope_var = tk.StringVar(value="未选择资料")
        tk.Label(assistant, textvariable=self.course_scope_var, bg="#f8fafc", fg="#64748b", font=("Microsoft YaHei UI", 8)).pack(anchor="w", padx=12, pady=(0, 8))
        assistant_actions = tk.Frame(assistant, bg="#f8fafc")
        assistant_actions.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(0, 8))
        ttk.Button(assistant_actions, text="保存回答", style="Ghost.TButton", command=self._save_course_answer).pack(side=tk.LEFT)
        self.course_send = ttk.Button(assistant_actions, text="发送 ➜", style="Accent.TButton", command=self._ask_course_agent)
        self.course_send.pack(side=tk.RIGHT)
        self.course_question = tk.Entry(assistant, font=("Microsoft YaHei UI", 10), relief=tk.SOLID, borderwidth=1)
        self.course_question.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(4, 6), ipady=7)
        self.course_question.bind("<Return>", lambda _e: self._ask_course_agent())
        self.course_sources_citations = tk.Listbox(assistant, height=3, relief=tk.FLAT, bg="#eef2ff", fg="#475569", selectbackground="#c7d2fe", activestyle="none")
        self.course_sources_citations.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(6, 4))
        self.course_sources_citations.bind("<Double-1>", lambda _e: self._open_course_citation())
        self.course_answer = tk.Text(assistant, wrap=tk.WORD, bg="#ffffff", fg="#1e293b", relief=tk.FLAT, padx=12, pady=10)
        self.course_answer.pack(fill=tk.BOTH, expand=True, padx=8)
        self.course_answer.insert("1.0", "围绕本课程追问，回答会引用左侧勾选的资料。")
        self.course_answer.config(state=tk.DISABLED)
        self._select_course_tool("source")

    def _build_plan_tab(self):
        head = self._section_title(self.plan_tab, "学习计划", "把课程目标拆成可完成的学习任务。")
        ttk.Button(head, text="＋ 添加计划", style="Accent.TButton", command=self._add_study_plan).pack(side=tk.RIGHT)
        self.plan_list = ttk.Treeview(self.plan_tab, columns=("状态", "任务", "课程", "截止日期"), show="headings")
        for column in ("状态", "任务", "课程", "截止日期"):
            self.plan_list.heading(column, text=column)
        self.plan_list.column("状态", width=70, anchor="center")
        self.plan_list.column("任务", width=360)
        self.plan_list.column("课程", width=180)
        self.plan_list.column("截止日期", width=130, anchor="center")
        self.plan_list.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 8))
        self.plan_list.bind("<Double-1>", lambda _e: self._toggle_study_plan())
        actions = tk.Frame(self.plan_tab, bg="#ffffff")
        actions.pack(fill=tk.X, padx=20, pady=(0, 18))
        ttk.Button(actions, text="完成 / 恢复", style="Ghost.TButton", command=self._toggle_study_plan).pack(side=tk.RIGHT)
        ttk.Button(actions, text="删除", style="Danger.TButton", command=self._delete_study_plan).pack(side=tk.RIGHT, padx=8)
        self._refresh_study_plans()

    def _build_settings_tab(self):
        self._section_title(self.settings_tab, "设置", "统一管理模型、外观、数据与连接。")
        grid = tk.Frame(self.settings_tab, bg="#ffffff")
        grid.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 20))
        cards = (
            ("AI 模型", "添加、测试或切换 OpenAI 兼容模型。", "管理模型", self.open_settings),
            ("外观", "切换浅色、深色或跟随系统主题。", "外观设置", self.open_appearance_settings),
            ("学习数据", "导入或导出课程、资料、笔记与会话。", "导出备份", self._export_backup),
            ("服务连接", "检查本地后端服务是否可以正常访问。", "检查连接", self.check_backend),
        )
        for index, (title, desc, action, command) in enumerate(cards):
            card = tk.Frame(grid, bg="#f8fafc", highlightthickness=1, highlightbackground="#e2e8f0")
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=7, pady=7)
            grid.grid_columnconfigure(index % 2, weight=1)
            grid.grid_rowconfigure(index // 2, weight=1)
            tk.Label(card, text=title, font=("Microsoft YaHei UI", 12, "bold"), bg="#f8fafc", fg="#1e293b").pack(anchor="w", padx=18, pady=(18, 6))
            tk.Label(card, text=desc, bg="#f8fafc", fg="#64748b", wraplength=330, justify="left").pack(anchor="w", padx=18)
            ttk.Button(card, text=action, style="Accent.TButton", command=command).pack(anchor="e", padx=18, pady=18)
        ttk.Button(grid, text="导入备份", style="Ghost.TButton", command=self._restore_backup).grid(row=2, column=0, sticky="w", padx=20, pady=12)
        ttk.Button(grid, text="打开网页端", style="Ghost.TButton", command=self.open_web_portal).grid(row=2, column=1, sticky="e", padx=20, pady=12)

    def _select_course_tool(self, key):
        view = self._course_tool_views.get(key)
        if view is None:
            return
        self._active_course_tool = key
        view.tkraise()
        brand = getattr(self, "colors", {}).get("brand", "#4f46e5")
        for name, button in self._course_tool_buttons.items():
            button.config(
                bg=brand if name == key else "#eef2ff",
                fg="#ffffff" if name == key else "#475569",
            )

    def _active_course(self):
        return next(
            (item for item in self._knowledge_data if item["id"] == self._active_course_id),
            None,
        )

    def _open_course(self, course_id):
        course_id = int(course_id)
        changed = self._active_course_id != course_id
        if changed:
            self._read_note_draft()
            self._course_source_id = None
            self._course_conversation_id = None
            self._course_citations = []
            if hasattr(self, "course_sources_citations"):
                self.course_sources_citations.delete(0, tk.END)
                self._set_course_answer("围绕本课程追问，回答会引用左侧勾选的资料。")
        self._active_course_id = course_id
        if changed:
            self._render_note_draft()
            self.text_preview.delete("1.0", tk.END)
            self.text_preview.insert("1.0", "从左侧选择资料查看正文。")
        course_key = str(course_id)
        if self.kb_tree.exists(course_key):
            self.kb_tree.selection_set(course_key)
            self.kb_tree.focus(course_key)
        self._refresh_course_workspace()
        self._select_workspace(self.course_detail_tab, self.knowledge_tab)

    def _open_selected_course(self):
        course = self._selected_knowledge_base()
        if not course:
            messagebox.showinfo("选择课程", "请先选择一门课程。")
            return
        self._open_course(course["id"])

    def _refresh_course_workspace(self, *, selected_ids=None):
        if not hasattr(self, "course_sources"):
            return
        course = self._active_course()
        self.course_sources.delete(0, tk.END)
        if not course:
            self._course_source_id = None
            self.delete_course_source_button.state(["disabled"])
            self.course_title_var.set("课程工作区")
            self.course_description_var.set("从“我的课程”选择课程后开始学习")
            self._update_course_scope_label()
            return
        self.course_title_var.set(course["name"])
        self.course_description_var.set(course.get("description") or "集中学习资料、笔记、测验与问答")
        documents = course.get("documents", [])
        source_index = None
        for index, document in enumerate(documents):
            has_warning = document.get("extraction_warnings") or document.get("status") not in (None, "ready")
            state = "⚠" if has_warning else "●"
            self.course_sources.insert(tk.END, f"{state}  {document['filename']}")
            if selected_ids is None or document["id"] in selected_ids:
                self.course_sources.selection_set(index)
            if document["id"] == self._course_source_id:
                source_index = index
        self._update_course_scope_label()
        if source_index is not None:
            self.course_sources.activate(source_index)
            self.delete_course_source_button.state(["!disabled"])
        else:
            self.delete_course_source_button.state(["disabled"])
            if documents:
                self.course_sources.activate(0)
            if self._course_source_id is not None or not documents:
                message = "从左侧选择资料查看正文。" if documents else "这门课程还没有资料。点击右上角“添加资料”上传文件。"
                self.text_preview.delete("1.0", tk.END)
                self.text_preview.insert("1.0", message)
            self._course_source_id = None

    def _select_all_course_sources(self):
        if not hasattr(self, "course_sources"):
            return
        self.course_sources.selection_set(0, tk.END)
        self._update_course_scope_label()

    def _selected_course_document_ids(self):
        course = self._active_course()
        if not course:
            return []
        documents = course.get("documents", [])
        return [documents[index]["id"] for index in self.course_sources.curselection() if index < len(documents)]

    def _active_course_document(self):
        course = self._active_course()
        if not course or not course.get("documents"):
            return None
        try:
            index = self.course_sources.index(tk.ACTIVE)
        except tk.TclError:
            index = 0
        documents = course["documents"]
        return documents[index] if 0 <= index < len(documents) else None

    def _update_course_scope_label(self):
        total = len((self._active_course() or {}).get("documents", []))
        selected = len(self.course_sources.curselection()) if hasattr(self, "course_sources") else 0
        self.course_scope_var.set(f"本次使用 {selected}/{total} 份资料")

    def _preview_course_source(self, event=None):
        if event is not None:
            index = self.course_sources.nearest(event.y)
            bounds = self.course_sources.bbox(index)
            if not bounds or not bounds[1] <= event.y < bounds[1] + bounds[3]:
                return
            self.course_sources.activate(index)
        document = self._active_course_document()
        if not document:
            return
        self._course_source_id = document["id"]
        self.delete_course_source_button.state(["!disabled"])
        self.text_preview.delete("1.0", tk.END)
        try:
            response = requests.get(
                f"{self.api_base}/knowledge-documents/{document['id']}/content", timeout=12
            )
            if response.status_code >= 400:
                raise requests.exceptions.RequestException(response.text)
            data = response.json()
            content = data.get("content") or "未提取到正文。"
            warnings = data.get("extraction_warnings", [])
            if warnings:
                content = "资料提取提醒\n" + "\n".join(warnings) + "\n\n" + content
            self.text_preview.insert("1.0", content)
            self._select_course_tool("source")
            self.set_status(f"正在查看：{document['filename']}")
        except Exception as exc:
            self.text_preview.insert("1.0", "暂时无法预览这份资料。")
            self.set_status(f"资料预览失败：{exc}")

    def _open_course_source(self):
        document = self._active_course_document()
        if document:
            self._open_document(document["id"])

    def _delete_course_source(self):
        course = self._active_course()
        if not course:
            return
        document = next(
            (item for item in course.get("documents", []) if item["id"] == self._course_source_id),
            None,
        )
        if document:
            self._remove_knowledge_document(course, document)

    def _provider_id(self, selector=None):
        selector = selector or self.ai_selector
        if self._provider_ids and 0 <= selector.current() < len(self._provider_ids):
            return self._provider_ids[selector.current()]
        return None

    @staticmethod
    def _response_detail(response):
        try:
            return response.json().get("detail", response.text)
        except ValueError:
            return response.text

    def _read_note_draft(self):
        draft = self._note_drafts.setdefault(self._active_course_id, NoteDraft())
        draft.text = self.course_note_editor.get("1.0", "end-1c")
        return draft

    def _on_note_draft_modified(self, _event=None):
        if self.course_note_editor.edit_modified():
            self.course_note_editor.edit_modified(False)
            self._update_note_export_button()

    def _update_note_export_button(self):
        has_content = self.course_note_editor.get("1.0", "end-1c").strip()
        self.save_file_button.config(state=tk.NORMAL if has_content else tk.DISABLED)

    def _render_note_draft(self):
        draft = self._note_drafts.setdefault(self._active_course_id, NoteDraft())
        editor = self.course_note_editor
        editor.delete("1.0", tk.END)
        editor.insert("1.0", draft.text)
        editor.edit_reset()
        editor.edit_modified(False)
        self._update_note_export_button()

        self.note_citations.delete(0, tk.END)
        for item in draft.citations:
            self.note_citations.insert(tk.END, self._note_source_label(item))
        if draft.citations:
            if not self.note_citations_panel.winfo_manager():
                self.note_citations_panel.pack(fill=tk.X, padx=10, pady=(4, 8), before=editor)
        else:
            self.note_citations_panel.pack_forget()

    def _show_generated_draft(self, course_id, data):
        if course_id is not None and not any(base["id"] == course_id for base in self._knowledge_data):
            return
        draft = self._read_note_draft() if course_id == self._active_course_id else self._note_drafts.get(course_id)
        if draft and draft.text.strip() and not messagebox.askyesno(
            "替换笔记草稿", "摘要已生成。要用新摘要替换该课程当前的笔记草稿吗？",
        ):
            self.set_status("已保留原笔记草稿")
            return
        self._note_drafts[course_id] = NoteDraft(self.format_summary(data), data.get("citations", []))
        if course_id == self._active_course_id:
            self._render_note_draft()
            self._select_course_tool("summary")

    @staticmethod
    def _note_source_label(source):
        filename = source["filename"]
        page = source.get("page_number")
        if page:
            location = f"第 {page} 张幻灯片" if filename.lower().endswith(".pptx") else f"第 {page} 页"
        else:
            location = f"片段 {source.get('chunk_index', 0) + 1}"
        return f"[{source['id']}] {filename} · {location}"

    def _view_note_citation(self):
        selection = self.note_citations.curselection()
        if not selection:
            return
        source = self._note_drafts[self._active_course_id].citations[selection[0]]
        window = tk.Toplevel(self.root)
        window.title(self._note_source_label(source))
        window.transient(self.root)
        window.geometry("640x420")
        excerpt = tk.Text(window, wrap=tk.WORD, padx=14, pady=12)
        excerpt.insert("1.0", source.get("excerpt", ""))
        excerpt.config(state=tk.DISABLED)
        excerpt.pack(fill=tk.BOTH, expand=True)
        page = source.get("page_number") if source["filename"].lower().endswith(".pdf") else None
        if source.get("document_id") is not None:
            open_source = lambda: self._open_document(source["document_id"], page)
        elif source.get("local_path"):
            url = Path(source["local_path"]).resolve().as_uri()
            open_source = lambda: webbrowser.open(url + (f"#page={page}" if page else ""))
        else:
            return
        ttk.Button(window, text="打开原文件", command=open_source).pack(anchor="e", padx=12, pady=8)

    def _summarize_course_source(self):
        course = self._active_course()
        document_ids = self._selected_course_document_ids()
        if not course or not document_ids:
            messagebox.showinfo("选择资料", "请先勾选需要总结的课程资料。")
            return
        provider_id = self._provider_id()
        course_id = course["id"]

        def worker():
            response = requests.post(
                f"{self.api_base}/knowledge-bases/{course_id}/summarize",
                json={"document_ids": document_ids, "provider_id": provider_id}, timeout=300,
            )
            if response.status_code >= 400:
                raise requests.exceptions.RequestException(self._response_detail(response))
            return response.json()

        def success(data):
            self.set_status(f"已生成《{course['name']}》资料摘要")
            self._show_generated_draft(course_id, data)

        self._start_background_task("正在生成课程摘要…", worker, success)

    def _save_note_payload(self, title, content, summary=None):
        response = requests.post(
            f"{self.api_base}/notes",
            json={"title": title, "content": content, "summary": summary}, timeout=12,
        )
        if response.status_code >= 400:
            raise requests.exceptions.RequestException(self._response_detail(response))
        return response.json()

    def _save_course_note(self):
        course = self._active_course()
        content = self._read_note_draft().text
        if not content.strip():
            messagebox.showinfo("课程笔记", "请先输入要保存的笔记内容。")
            return
        try:
            first_line = content.lstrip().splitlines()[0]
            title = first_line[2:].strip()[:256] if first_line.startswith("# ") else ""
            title = title or (f"{course['name']} · 课程笔记" if course else "文档笔记")
            self._save_note_payload(title, content)
            self.set_status("课程笔记已保存")
            messagebox.showinfo("保存成功", "课程笔记已保存到“笔记”。")
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc))

    def _generate_course_material(self, kind):
        course = self._active_course()
        document_ids = self._selected_course_document_ids()
        if not course or not document_ids:
            messagebox.showinfo("选择资料", "请先勾选参与生成的课程资料。")
            return
        prompts = {
            "quiz": "请基于所选资料生成 8 道由浅入深的自测题，题型包含选择、简答和应用题，最后统一给出答案与解析。",
            "mindmap": "请基于所选资料生成一份层级清晰的文本知识导图，使用缩进树形结构，标出核心概念、关系、公式和易错点。",
        }
        output = getattr(self, f"course_{kind}_output")
        provider_id = self._provider_id()

        def worker():
            response = requests.post(
                f"{self.api_base}/questions",
                json={
                    "question": prompts[kind], "knowledge_base_id": course["id"],
                    "document_ids": document_ids, "provider_id": provider_id,
                }, timeout=300,
            )
            if response.status_code >= 400:
                raise requests.exceptions.RequestException(self._response_detail(response))
            return response.json()

        def success(data):
            output.delete("1.0", tk.END)
            output.insert("1.0", data.get("answer", ""))
            self._select_course_tool(kind)
            self.set_status("学习内容已生成")

        self._start_background_task("Agent 正在整理课程资料…", worker, success)

    def _set_course_answer(self, text):
        self.course_answer.config(state=tk.NORMAL)
        self.course_answer.delete("1.0", tk.END)
        self.course_answer.insert("1.0", text)
        self.course_answer.config(state=tk.DISABLED)

    def _ask_course_agent(self):
        course = self._active_course()
        question = self.course_question.get().strip()
        document_ids = self._selected_course_document_ids()
        if not course or not question:
            return
        if course.get("documents") and not document_ids:
            messagebox.showinfo("选择资料", "至少勾选一份资料，或前往独立 AI 问答使用通用问答。")
            return
        provider_id = self._provider_id()
        conversation_id = self._course_conversation_id
        self.course_question.delete(0, tk.END)
        self.course_send.config(state=tk.DISABLED)

        def worker():
            response = requests.post(
                f"{self.api_base}/questions",
                json={
                    "question": question, "knowledge_base_id": course["id"],
                    "document_ids": document_ids, "provider_id": provider_id,
                    "conversation_id": conversation_id,
                }, timeout=300,
            )
            if response.status_code >= 400:
                raise requests.exceptions.RequestException(self._response_detail(response))
            return response.json()

        def success(data):
            self._course_conversation_id = data.get("conversation_id")
            self._course_citations = data.get("citations", [])
            self._set_course_answer(f"你\n{question}\n\nAgent\n{data.get('answer', '')}")
            self.course_sources_citations.delete(0, tk.END)
            for index, item in enumerate(self._course_citations, start=1):
                page = f"第 {item['page_number']} 页" if item.get("page_number") else "文本片段"
                self.course_sources_citations.insert(tk.END, f"[S{index}] {item['filename']} · {page}")
            self.course_send.config(state=tk.NORMAL)
            self.set_status("课程 Agent 已完成回答")

        def failure(error):
            self.course_send.config(state=tk.NORMAL)
            self._set_course_answer(f"回答失败：{error}")
            self.set_status("课程 Agent 回答失败")

        self._start_background_task("Agent 正在检索所选资料…", worker, success, failure)

    def _open_course_citation(self):
        selected = self.course_sources_citations.curselection()
        if selected and selected[0] < len(self._course_citations):
            item = self._course_citations[selected[0]]
            self._open_document(item["document_id"], item.get("page_number"))

    def _save_course_answer(self):
        course = self._active_course()
        content = self.course_answer.get("1.0", tk.END).strip()
        if not course or not content or content.startswith("围绕本课程"):
            return
        try:
            self._save_note_payload(f"{course['name']} · AI 回答", content)
            messagebox.showinfo("保存成功", "回答已保存到“笔记”。")
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc))

    def _study_plans(self):
        return self.preferences.setdefault("study_plans", [])

    def _refresh_study_plans(self):
        if not hasattr(self, "plan_list"):
            return
        self.plan_list.delete(*self.plan_list.get_children())
        courses = {str(item["id"]): item["name"] for item in self._knowledge_data}
        for index, item in enumerate(self._study_plans()):
            state = "已完成" if item.get("done") else "待完成"
            course = courses.get(str(item.get("course_id")), item.get("course") or "未分类")
            self.plan_list.insert("", tk.END, iid=str(index), values=(state, item.get("title", ""), course, item.get("due") or "—"))

    def _add_study_plan(self):
        title = simpledialog.askstring("添加学习计划", "学习任务：", parent=self.root)
        if not title or not title.strip():
            return
        due = simpledialog.askstring("截止日期", "截止日期（可留空，例如 2026-10-01）：", parent=self.root) or ""
        course = self._active_course()
        self._study_plans().append({
            "title": title.strip(), "due": due.strip(), "done": False,
            "course_id": course.get("id") if course else None,
            "course": course.get("name") if course else "未分类",
        })
        self._save_preferences()
        self._refresh_study_plans()

    def _toggle_study_plan(self):
        selected = self.plan_list.selection()
        if not selected:
            return
        index = int(selected[0])
        plans = self._study_plans()
        if index < len(plans):
            plans[index]["done"] = not plans[index].get("done", False)
            self._save_preferences()
            self._refresh_study_plans()

    def _delete_study_plan(self):
        selected = self.plan_list.selection()
        if not selected:
            return
        index = int(selected[0])
        plans = self._study_plans()
        if index < len(plans):
            plans.pop(index)
            self._save_preferences()
            self._refresh_study_plans()

    def _build_home_tab(self):
        head = self._section_title(self.home_tab, "今天想学什么？", "从最近课程继续，或使用 Ctrl+K 快速搜索全部学习资料。")
        ttk.Button(head, text="全局搜索", style="Accent.TButton", command=self._open_global_search).pack(side=tk.RIGHT)
        ttk.Button(head, text="刷新", style="Ghost.TButton", command=self._load_dashboard).pack(side=tk.RIGHT, padx=8)

        stats = tk.Frame(self.home_tab, bg="#ffffff")
        stats.pack(fill=tk.X, padx=20, pady=(4, 14))
        self.dashboard_values = {}
        for index, (key, title) in enumerate((
            ("knowledge_bases", "课程"), ("documents", "资料"),
            ("notes", "笔记"), ("review_due", "待复习"), ("storage", "知识库容量"),
        )):
            card = tk.Frame(stats, bg="#f8fafc", highlightthickness=1, highlightbackground="#e2e8f0")
            card.grid(row=0, column=index, sticky="nsew", padx=(0 if index == 0 else 6, 0))
            stats.grid_columnconfigure(index, weight=1)
            value = tk.Label(card, text="—", font=("Microsoft YaHei UI", 19, "bold"), bg="#f8fafc", fg="#4f46e5")
            value.pack(anchor="w", padx=14, pady=(12, 2))
            tk.Label(card, text=title, bg="#f8fafc", fg="#64748b").pack(anchor="w", padx=14, pady=(0, 12))
            self.dashboard_values[key] = value

        lower = tk.Frame(self.home_tab, bg="#ffffff")
        lower.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 20))
        courses = tk.Frame(lower, bg="#f8fafc", highlightthickness=1, highlightbackground="#e2e8f0")
        courses.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 7))
        tk.Label(courses, text="最近课程", font=("Microsoft YaHei UI", 11, "bold"), bg="#f8fafc", fg="#1e293b").pack(anchor="w", padx=14, pady=12)
        self.home_courses = ttk.Treeview(courses, columns=("课程", "资料", "更新时间"), show="headings", height=7)
        for column in ("课程", "资料", "更新时间"):
            self.home_courses.heading(column, text=column)
        self.home_courses.column("课程", width=180)
        self.home_courses.column("资料", width=70, anchor="center")
        self.home_courses.column("更新时间", width=120)
        self.home_courses.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.home_courses.bind("<Double-1>", lambda _e: self._open_home_course())

        chats = tk.Frame(lower, bg="#f8fafc", highlightthickness=1, highlightbackground="#e2e8f0")
        chats.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(7, 0))
        tk.Label(chats, text="最近提问", font=("Microsoft YaHei UI", 11, "bold"), bg="#f8fafc", fg="#1e293b").pack(anchor="w", padx=14, pady=12)
        self.home_conversations = tk.Listbox(chats, relief=tk.FLAT, bg="#f8fafc", fg="#475569", selectbackground="#c7d2fe", activestyle="none")
        self.home_conversations.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.home_conversations.bind("<Double-1>", lambda _e: self._open_home_conversation())
        self._dashboard_data = {"recent_courses": [], "recent_conversations": []}

    @staticmethod
    def _format_bytes(size):
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size / 1024 / 1024:.1f} MB"

    def _load_dashboard(self):
        try:
            resp = requests.get(f"{self.api_base}/dashboard", timeout=8)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            data = resp.json()
            self._dashboard_data = data
        except Exception as exc:
            self.set_status(f"首页数据加载失败：{exc}")
            return
        for key in ("knowledge_bases", "documents", "notes"):
            self.dashboard_values[key].config(text=str(data.get(key, 0)))
        self.dashboard_values["review_due"].config(text=str(data.get("review_due", 0)))
        self.dashboard_values["storage"].config(text=self._format_bytes(data.get("storage_bytes", 0)))
        self.home_courses.delete(*self.home_courses.get_children())
        for item in data.get("recent_courses", []):
            timestamp = str(item.get("updated_at") or "")[:10]
            self.home_courses.insert("", tk.END, iid=str(item["id"]), values=(item["name"], item["documents"], timestamp))
        self.home_conversations.delete(0, tk.END)
        for item in data.get("recent_conversations", []):
            self.home_conversations.insert(tk.END, item.get("title") or "新会话")
        if not data.get("recent_courses"):
            self.home_courses.insert("", tk.END, values=("还没有课程，去创建第一个课程吧", "—", "—"))
        if not data.get("recent_conversations"):
            self.home_conversations.insert(tk.END, "还没有提问，打开 AI 问答开始学习")

    def _open_home_course(self):
        selected = self.home_courses.selection()
        if not selected or not selected[0].isdigit():
            self._select_workspace(self.knowledge_tab)
            return
        self._load_knowledge_bases()
        self._open_course(int(selected[0]))

    def _open_home_conversation(self):
        selected = self.home_conversations.curselection()
        items = self._dashboard_data.get("recent_conversations", [])
        if not selected or selected[0] >= len(items):
            self._select_workspace(self.qa_tab)
            return
        item = items[selected[0]]
        self._select_workspace(self.qa_tab)
        self._load_knowledge_bases()
        base_id = item.get("knowledge_base_id")
        if base_id is None:
            self.qa_kb.current(0)
        else:
            index = next((i + 1 for i, base in enumerate(self._knowledge_data) if base["id"] == base_id), 0)
            self.qa_kb.current(index)
        self._conversation_id = item["id"]
        self._load_conversations(select_id=item["id"])
        self._load_selected_conversation()

    def _open_global_search(self):
        if hasattr(self, "_search_window") and self._search_window.winfo_exists():
            self._search_window.lift()
            self._search_entry.focus_set()
            return
        win = tk.Toplevel(self.root)
        self._search_window = win
        win.title("全局搜索")
        win.geometry("680x470")
        win.minsize(520, 380)
        win.transient(self.root)
        win.configure(bg=self.colors.get("surface", "#ffffff"))
        entry = tk.Entry(win, font=("Microsoft YaHei UI", 13), relief=tk.SOLID, borderwidth=1)
        self._search_entry = entry
        entry.pack(fill=tk.X, padx=22, pady=(22, 10), ipady=9)
        entry.insert(0, "")
        hint = tk.Label(
            win, text="搜索笔记、课程、文件和历史会话",
            bg=self.colors.get("surface", "#ffffff"), fg=self.colors.get("secondary", "#64748b")
        )
        hint.pack(anchor="w", padx=22, pady=(0, 8))
        results = tk.Listbox(
            win, relief=tk.FLAT, font=("Microsoft YaHei UI", 10), activestyle="none",
            bg=self.colors.get("muted", "#f8fafc"), fg=self.colors.get("text", "#1e293b"),
            selectbackground=self.colors.get("brand", "#4f46e5"), selectforeground="#ffffff"
        )
        results.pack(fill=tk.BOTH, expand=True, padx=22, pady=(0, 22))
        self._search_list = results
        timer = {"id": None}

        def search_now():
            query = entry.get().strip()
            results.delete(0, tk.END)
            self._search_results = []
            if not query:
                results.insert(tk.END, "输入关键词开始搜索 · Esc 关闭")
                return
            try:
                resp = requests.get(f"{self.api_base}/search", params={"q": query}, timeout=8)
                if resp.status_code >= 400:
                    raise requests.exceptions.RequestException(resp.text)
                self._search_results = resp.json()
                for item in self._search_results:
                    results.insert(tk.END, f"{item.get('title', '')}    ·    {item.get('subtitle', '')}")
                if not self._search_results:
                    results.insert(tk.END, "没有找到匹配内容，试试更短的关键词")
            except Exception as exc:
                results.insert(tk.END, f"搜索失败：{exc}")

        def schedule(_event=None):
            if timer["id"]:
                win.after_cancel(timer["id"])
            timer["id"] = win.after(250, search_now)

        def open_result(_event=None):
            selected = results.curselection()
            if not selected or selected[0] >= len(self._search_results):
                return
            item = self._search_results[selected[0]]
            win.destroy()
            self._open_search_result(item)

        entry.bind("<KeyRelease>", schedule)
        entry.bind("<Down>", lambda _e: (results.focus_set(), results.selection_set(0)))
        results.bind("<Double-1>", open_result)
        results.bind("<Return>", open_result)
        win.bind("<Escape>", lambda _e: win.destroy())
        entry.focus_set()
        search_now()

    def _open_search_result(self, item):
        kind = item.get("type")
        if kind == "note":
            self._select_workspace(self.notes_tab)
            self._load_notes()
            note_id = str(item["id"])
            if self.notes_tree.exists(note_id):
                self.notes_tree.selection_set(note_id)
                self.notes_tree.focus(note_id)
                self._view_note()
            return
        if kind in ("knowledge_base", "document"):
            self._load_knowledge_bases()
            if kind == "knowledge_base":
                base_id = str(item["id"])
                if self.kb_tree.exists(base_id):
                    self.kb_tree.selection_set(base_id)
                    self.kb_tree.focus(base_id)
                    self._show_knowledge_files()
                    self._open_course(item["id"])
            else:
                for base in self._knowledge_data:
                    index = next((i for i, doc in enumerate(base.get("documents", [])) if doc["id"] == item["id"]), None)
                    if index is not None:
                        base_id = str(base["id"])
                        self.kb_tree.selection_set(base_id)
                        self.kb_tree.focus(base_id)
                        self._show_knowledge_files()
                        self.kb_files.selection_set(index)
                        self.kb_files.activate(index)
                        self._open_course(base["id"])
                        self.course_sources.activate(index)
                        self._preview_course_source()
                        break
            return
        if kind == "conversation":
            self._select_workspace(self.qa_tab)
            self._load_knowledge_bases()
            base_id = item.get("knowledge_base_id")
            index = 0 if base_id is None else next(
                (i + 1 for i, base in enumerate(self._knowledge_data) if base["id"] == base_id), 0
            )
            self.qa_kb.current(index)
            self._conversation_id = item["id"]
            self._load_conversations(select_id=item["id"])
            self._load_selected_conversation()

    def _section_title(self, parent, title, subtitle):
        box = tk.Frame(parent, bg="#ffffff")
        box.pack(fill=tk.X, padx=20, pady=(18, 10))
        tk.Label(box, text=title, font=("Microsoft YaHei UI", 15, "bold"), bg="#ffffff", fg="#0f172a").pack(anchor="w")
        tk.Label(box, text=subtitle, font=("Microsoft YaHei UI", 9), bg="#ffffff", fg="#64748b").pack(anchor="w", pady=(4, 0))
        return box

    def _build_knowledge_tab(self):
        head = self._section_title(self.knowledge_tab, "我的课程", "每门课程集中管理资料、笔记、练习与 AI 对话。")
        ttk.Button(head, text="＋ 新建课程", style="Accent.TButton", command=self._create_knowledge_base).pack(side=tk.RIGHT)
        ttk.Button(head, text="进入课程", style="Ghost.TButton", command=self._open_selected_course).pack(side=tk.RIGHT, padx=8)
        ttk.Button(head, text="添加文件", style="Ghost.TButton", command=self._add_knowledge_file).pack(side=tk.RIGHT, padx=8)
        ttk.Button(head, text="删除", style="Danger.TButton", command=self._delete_knowledge_base).pack(side=tk.RIGHT)
        ttk.Button(head, text="导入备份", style="Ghost.TButton", command=self._restore_backup).pack(side=tk.RIGHT, padx=8)
        ttk.Button(head, text="导出备份", style="Ghost.TButton", command=self._export_backup).pack(side=tk.RIGHT)

        body = tk.Frame(self.knowledge_tab, bg="#ffffff")
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 18))
        self.kb_tree = ttk.Treeview(body, columns=("学科", "文件数", "说明"), show="headings")
        for col in ("学科", "文件数", "说明"):
            self.kb_tree.heading(col, text=col)
        self.kb_tree.column("学科", width=210)
        self.kb_tree.column("文件数", width=90, anchor="center")
        self.kb_tree.column("说明", width=360)
        self.kb_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.kb_empty = tk.Label(
            body, text="还没有课程\n\n点击“新建课程”建立第一个学习空间",
            font=("Microsoft YaHei UI", 11), bg="#ffffff", fg="#64748b", justify="center"
        )

        side = tk.Frame(body, bg="#f8fafc", width=310, highlightthickness=1, highlightbackground="#e2e8f0")
        side.pack(side=tk.RIGHT, fill=tk.Y, padx=(14, 0))
        side.pack_propagate(False)
        tk.Label(side, text="库内文件", font=("Microsoft YaHei UI", 11, "bold"), bg="#f8fafc", fg="#0f172a").pack(anchor="w", padx=14, pady=(14, 8))
        self.kb_files = tk.Listbox(side, bg="#f8fafc", fg="#475569", relief=tk.FLAT, selectbackground="#c7d2fe", activestyle="none")
        self.kb_files.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        ttk.Button(side, text="打开原文件", style="Ghost.TButton", command=self._open_selected_knowledge_file).pack(fill=tk.X, padx=10, pady=(0, 6))
        ttk.Button(side, text="重新索引", style="Ghost.TButton", command=self._retry_knowledge_file).pack(fill=tk.X, padx=10, pady=(0, 6))
        ttk.Button(side, text="移除选中文件", style="Ghost.TButton", command=self._delete_knowledge_file).pack(fill=tk.X, padx=10, pady=(0, 10))
        self.kb_tree.bind("<<TreeviewSelect>>", lambda _e: self._show_knowledge_files())
        self.kb_tree.bind("<Double-1>", lambda _e: self._open_selected_course())
        self.kb_files.bind("<<ListboxSelect>>", lambda _e: self._show_document_status())
        self.kb_files.bind("<Double-1>", lambda _e: self._open_selected_knowledge_file())

    def _build_qa_tab(self):
        self._section_title(self.qa_tab, "向 Agent 提问", "会话会自动保存；双击引用可打开原文件并定位到 PDF 页码。")
        toolbar = tk.Frame(self.qa_tab, bg="#ffffff")
        toolbar.pack(fill=tk.X, padx=20, pady=(0, 10))
        tk.Label(toolbar, text="课程", bg="#ffffff", fg="#64748b").pack(side=tk.LEFT, padx=(0, 8))
        self.qa_kb = ttk.Combobox(toolbar, state="readonly", width=25)
        self.qa_kb.pack(side=tk.LEFT)
        self.qa_kb.bind("<<ComboboxSelected>>", lambda _e: self._load_conversations())
        tk.Label(toolbar, text="AI 模型", bg="#ffffff", fg="#64748b").pack(side=tk.LEFT, padx=(16, 8))
        self.qa_provider = ttk.Combobox(toolbar, state="readonly", width=21)
        self.qa_provider.pack(side=tk.LEFT)
        ttk.Button(toolbar, text="新会话", style="Accent.TButton", command=self._new_conversation).pack(side=tk.RIGHT)
        ttk.Button(toolbar, text="删除会话", style="Danger.TButton", command=self._delete_conversation).pack(side=tk.RIGHT, padx=8)

        body = tk.Frame(self.qa_tab, bg="#ffffff")
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 12))
        history = tk.Frame(body, bg="#f8fafc", width=220, highlightthickness=1, highlightbackground="#e2e8f0")
        history.pack(side=tk.LEFT, fill=tk.Y)
        history.pack_propagate(False)
        tk.Label(history, text="历史会话", font=("Microsoft YaHei UI", 10, "bold"), bg="#f8fafc", fg="#334155").pack(anchor="w", padx=12, pady=12)
        self.qa_conversations = tk.Listbox(history, relief=tk.FLAT, bg="#f8fafc", fg="#475569", selectbackground="#c7d2fe", activestyle="none")
        self.qa_conversations.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.qa_conversations.bind("<<ListboxSelect>>", lambda _e: self._load_selected_conversation())

        chat = tk.Frame(body, bg="#f8fafc", highlightthickness=1, highlightbackground="#e2e8f0")
        chat.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 8))
        self.qa_answer = tk.Text(chat, wrap=tk.WORD, bg="#f8fafc", fg="#1e293b", relief=tk.FLAT, padx=22, pady=18, spacing1=3, spacing3=7)
        self.qa_answer.pack(fill=tk.BOTH, expand=True)
        self.qa_answer.insert("1.0", "你好！选择知识库后，可以问我概念解释、资料对比、复习提纲等问题。")
        self.qa_answer.config(state=tk.DISABLED)
        tk.Label(chat, text="引用来源（双击打开）", font=("Microsoft YaHei UI", 9, "bold"), bg="#eef2ff", fg="#4f46e5").pack(fill=tk.X, padx=10, pady=(5, 0))
        self.qa_sources = tk.Listbox(chat, height=3, relief=tk.FLAT, bg="#eef2ff", fg="#475569", selectbackground="#c7d2fe", activestyle="none")
        self.qa_sources.pack(fill=tk.X, padx=10, pady=(0, 10))
        self.qa_sources.bind("<<ListboxSelect>>", lambda _e: self._preview_selected_citation())
        self.qa_sources.bind("<Double-1>", lambda _e: self._open_selected_citation())

        preview = tk.Frame(body, bg="#f8fafc", width=340, highlightthickness=1, highlightbackground="#e2e8f0")
        preview.pack(side=tk.RIGHT, fill=tk.Y)
        preview.pack_propagate(False)
        preview_head = tk.Frame(preview, bg="#f8fafc")
        preview_head.pack(fill=tk.X, padx=10, pady=8)
        tk.Label(preview_head, text="PDF 引用预览", font=("Microsoft YaHei UI", 9, "bold"), bg="#f8fafc", fg="#334155").pack(side=tk.LEFT)
        self.pdf_page_label = tk.Label(preview_head, text="未选择引用", bg="#f8fafc", fg="#64748b")
        self.pdf_page_label.pack(side=tk.RIGHT)
        self.pdf_preview = tk.Canvas(preview, bg="#e2e8f0", highlightthickness=0)
        self.pdf_preview.pack(fill=tk.BOTH, expand=True, padx=10)
        self.pdf_preview.create_text(165, 180, text="单击带页码的引用\n在这里预览原文", fill="#64748b", justify="center", tags="placeholder")
        preview_actions = tk.Frame(preview, bg="#f8fafc")
        preview_actions.pack(fill=tk.X, padx=10, pady=8)
        ttk.Button(preview_actions, text="上一页", style="Ghost.TButton", command=lambda: self._change_preview_page(-1)).pack(side=tk.LEFT)
        ttk.Button(preview_actions, text="下一页", style="Ghost.TButton", command=lambda: self._change_preview_page(1)).pack(side=tk.LEFT, padx=6)
        ttk.Button(preview_actions, text="外部打开", style="Ghost.TButton", command=self._open_preview_external).pack(side=tk.RIGHT)

        askbar = tk.Frame(self.qa_tab, bg="#ffffff")
        askbar.pack(fill=tk.X, padx=20, pady=(0, 18))
        self.qa_question = tk.Entry(askbar, font=("Microsoft YaHei UI", 11), relief=tk.SOLID, borderwidth=1)
        self.qa_question.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=10)
        self.qa_question.bind("<Return>", lambda _e: self._ask_agent())
        self.qa_send = ttk.Button(askbar, text="发送问题  ➜", style="Accent.TButton", command=self._ask_agent)
        self.qa_send.pack(side=tk.RIGHT, padx=(10, 0))

    def set_status(self, text):
        self.status_var.set(text)

    def _start_background_task(self, label, worker, on_success=None, on_failure=None):
        if self._background_thread is not None or self._process_thread is not None:
            messagebox.showinfo("任务进行中", "请等待当前后台任务完成。")
            return
        self._background_result = None
        self._background_error = None
        self._background_success = on_success
        self._background_failure = on_failure
        self.set_status(label)
        self.progress.pack(fill=tk.X, side=tk.BOTTOM)
        self.progress.start(10)

        def run():
            try:
                self._background_result = worker()
            except Exception as exc:
                self._background_error = str(exc)

        self._background_thread = threading.Thread(target=run, daemon=True)
        self._background_thread.start()
        self.root.after(120, self._poll_background_task)

    def _poll_background_task(self):
        if self._background_thread and self._background_thread.is_alive():
            self.root.after(120, self._poll_background_task)
            return
        self.progress.stop()
        self.progress.pack_forget()
        self._background_thread = None
        callback = self._background_success if not self._background_error else self._background_failure
        if callback:
            callback(self._background_result if not self._background_error else self._background_error)
        elif self._background_error:
            messagebox.showerror("任务失败", self._background_error)
            self.set_status("任务失败")

    def _on_tab_changed(self, event):
        """工作区切换时刷新当前产品区域。"""
        current_tab = self.tab_control.tab(self.tab_control.select(), "text")
        selected = self.tab_control.select()
        nav_selected = str(self.knowledge_tab) if selected == str(self.course_detail_tab) else selected
        brand = getattr(self, "colors", {}).get("brand", "#4f46e5")
        for key, button in self._nav_buttons.items():
            button.config(bg=brand if key == nav_selected else "#172033", fg="#ffffff" if key == nav_selected else "#cbd5e1")
        if "首页" in current_tab:
            self._load_dashboard()
        elif "笔记" in current_tab:
            self._load_notes()
        elif "课程" in current_tab or "问答" in current_tab:
            self._load_knowledge_bases()
        elif "学习计划" in current_tab:
            self._refresh_study_plans()

    def select_file(self):
        filetypes = [
            ("所有文件", "*.*"),
            ("支持的文件", "*.pptx *.pdf *.doc *.docx *.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp *.txt"),
            ("PowerPoint files", "*.pptx"),
            ("PDF files", "*.pdf"),
            ("Word files", "*.doc *.docx"),
            ("Image files", "*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp"),
            ("Text files", "*.txt"),
        ]
        self.file_path = filedialog.askopenfilename(filetypes=filetypes)
        if self.file_path:
            self.selected_file_label.config(text=os.path.basename(self.file_path))
            self.set_status(f"已选择文件：{os.path.basename(self.file_path)}")

    def open_web_portal(self):
        try:
            webbrowser.open(self.web_portal_url, new=2)
            self.set_status(f"已打开网页端：{self.web_portal_url}")
        except Exception as exc:
            messagebox.showerror("错误", f"无法打开网页端: {exc}")

    def check_backend(self):
        try:
            response = requests.get(self.api_base.replace("/api", "") + "/docs", timeout=5)
            if response.status_code < 400:
                self.set_status("后端连接正常。")
                messagebox.showinfo("检查结果", "后端连接正常，可以继续使用。")
                return
            raise requests.exceptions.RequestException(f"状态码 {response.status_code}")
        except Exception as exc:
            messagebox.showerror("错误", f"后端连接失败: {exc}")
            self.set_status("后端连接失败，请确认服务是否已启动。")

    def upload_and_process(self):
        if not self.file_path:
            messagebox.showerror("错误", "请先选择文件")
            return

        if self._process_thread is not None or self._background_thread is not None:
            messagebox.showinfo("任务进行中", "请等待当前后台任务完成。")
            return

        self._process_course_id = self._active_course_id
        self._thread_error = None
        self._process_result = None
        self.set_status("正在上传并提取文本...")
        self.progress.pack(fill=tk.X, side=tk.BOTTOM)
        self.progress.start(10)

        # 在后台线程中执行
        self._process_thread = threading.Thread(
            target=self._process_in_thread, args=(self.file_path, self._provider_id()), daemon=True
        )
        self._process_thread.start()
        self.root.after(100, self._poll_thread)

    def _process_in_thread(self, file_path, provider_id):
        """后台线程：上传 → 提取 → 总结 → 自动保存"""
        api_base = self.api_base

        try:
            # 上传提取
            with open(file_path, "rb") as f:
                files = {"file": (os.path.basename(file_path), f)}
                response = requests.post(f"{api_base}/upload", files=files, timeout=300)
                if response.status_code >= 400:
                    try:
                        detail = response.json().get("detail", response.text)
                    except ValueError:
                        detail = response.text
                    raise requests.exceptions.RequestException(f"上传失败: {detail}")
                upload_data = response.json()

            text = upload_data.get("text", "")

            # AI 总结
            summary_response = requests.post(
                f"{api_base}/summarize-document",
                json={
                    "filename": upload_data["filename"], "sections": upload_data["sections"],
                    "tables": upload_data["tables"], "extraction_warnings": upload_data["extraction_warnings"],
                    "provider_id": provider_id,
                }, timeout=300,
            )
            if summary_response.status_code >= 400:
                try:
                    detail = summary_response.json().get("detail", summary_response.text)
                except ValueError:
                    detail = summary_response.text
                raise requests.exceptions.RequestException(f"总结失败: {detail}")
            summary_data = summary_response.json()

            # 自动保存笔记
            try:
                note_payload = {
                    "title": os.path.basename(file_path),
                    "content": text,
                    "summary": json.dumps(summary_data, ensure_ascii=False),
                }
                save_resp = requests.post(f"{api_base}/notes", json=note_payload, timeout=5)
                if save_resp.status_code >= 400:
                    self._thread_error = f"笔记保存失败: {save_resp.text}"
            except requests.exceptions.RequestException as exc:
                self._thread_error = f"笔记保存失败: {exc}"

            self._process_result = {
                "text": text,
                "summary_data": summary_data,
                "file_path": file_path,
            }
        except requests.exceptions.RequestException as exc:
            self._thread_error = str(exc)
        except Exception as exc:
            self._thread_error = f"未知错误: {exc}"

    def _poll_thread(self):
        """轮询后台线程完成状态"""
        if self._process_thread is None:
            return
        if self._process_thread.is_alive():
            self.root.after(100, self._poll_thread)
            return
        self._on_process_done()

    def _on_process_done(self):
        """线程完成后更新 UI"""
        self.progress.stop()
        self.progress.pack_forget()
        self._process_thread = None

        if self._thread_error:
            messagebox.showerror("错误", f"处理失败: {self._thread_error}")
            self.set_status("处理失败。请查看错误详情后重试。")
            return

        result = getattr(self, "_process_result", None)
        if not result:
            self.set_status("处理失败。")
            return

        self.set_status("处理完成，笔记已自动保存。")
        if self._process_course_id == self._active_course_id:
            self.text_preview.delete("1.0", tk.END)
            self.text_preview.insert(tk.END, result["text"])
        data = result["summary_data"]
        for source in data["citations"]:
            source["local_path"] = result["file_path"]
        self._show_generated_draft(self._process_course_id, data)

    # ── AI 提供商管理 ──────────────────────────────────

    def refresh_providers(self):
        """从后端加载提供商列表并更新下拉框"""
        try:
            resp = requests.get(f"{self.api_base}/providers", timeout=5)
            if resp.status_code >= 400:
                self._set_no_providers()
                return
            providers = resp.json()
            status_resp = requests.get(f"{self.api_base}/config/status", timeout=5)
            status = status_resp.json() if status_resp.status_code < 400 else {}
        except Exception:
            self._set_no_providers()
            return

        self._provider_ids = [p["id"] for p in providers]
        self._provider_labels = [
            f"{p['name']} ({p['model']})" for p in providers
        ]

        if not providers:
            self._set_no_providers()
            return

        selectors = [self.ai_selector]
        if hasattr(self, "qa_provider"):
            selectors.append(self.qa_provider)
        for selector in selectors:
            selector["values"] = self._provider_labels
            selector["state"] = "readonly"

        # 选中当前活跃的
        active_id = status.get("active_provider_id")
        if active_id and active_id in self._provider_ids:
            idx = self._provider_ids.index(active_id)
        else:
            idx = 0
        for selector in selectors:
            selector.current(idx)

    def _set_no_providers(self):
        """无提供商时的下拉框状态"""
        self._provider_ids = []
        self._provider_labels = []
        selectors = [self.ai_selector]
        if hasattr(self, "qa_provider"):
            selectors.append(self.qa_provider)
        for selector in selectors:
            selector["values"] = ["暂无 AI 提供商"]
            selector.current(0)
            selector["state"] = "disabled"

    def open_settings(self):
        """打开 AI 管理窗口"""
        SettingsWindow(self.root, refresh_callback=self.refresh_providers)

    # ── 原有方法 ────────────────────────────────────────

    @classmethod
    def _format_note_section(cls, value, indent=""):
        if isinstance(value, dict):
            title = value.get("section") or value.get("title") or value.get("章节")
            if title and "points" in value:
                return f"### {title}\n{cls._format_note_section(value['points'], indent)}"
            return "\n".join(
                f"{indent}- {key}\n{cls._format_note_section(item, indent + '  ')}"
                for key, item in value.items() if item
            )
        if isinstance(value, list):
            return "\n".join(
                f"{indent}- {item}" if isinstance(item, str) else cls._format_note_section(item, indent)
                for item in value if item
            )
        return f"{indent}{value}" if value else ""

    def format_summary(self, summary_data):
        """把结构化摘要转换成可编辑的笔记正文。"""
        if not isinstance(summary_data, dict):
            return str(summary_data)
        if summary_data.get("note_text"):
            return summary_data["note_text"]
        sections = (
            ("资料提取提醒", summary_data.get("extraction_warnings")),
            ("总结", summary_data.get("summary")),
            ("知识点提炼", summary_data.get("knowledge_points") or summary_data.get("outline")),
            ("重点", summary_data.get("highlights")),
            ("资料中的易错点", summary_data.get("pitfalls")),
            ("AI 补充建议", summary_data.get("model_supplements")),
            ("引用来源", [self._note_source_label(item) for item in summary_data.get("citations", [])]),
        )
        return "\n\n".join(f"## {title}\n{self._format_note_section(value)}" for title, value in sections if value)

    # ── 笔记管理 ────────────────────────────────────────

    def _load_notes(self):
        """从后端加载笔记列表"""
        try:
            resp = requests.get(f"{self.api_base}/notes", timeout=5)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._notes_data = resp.json()
        except Exception as e:
            self._notes_data = []
            messagebox.showerror("错误", f"加载笔记失败: {e}")
            return

        tree = self.notes_tree
        tree.delete(*tree.get_children())
        for note in self._notes_data:
            summary_preview = (note.get("content") or "")[:80].replace("\n", " ")
            if note.get("summary"):
                try:
                    s = json.loads(note["summary"])
                    summary_preview = s.get("summary", "")[:80]
                except (json.JSONDecodeError, TypeError):
                    summary_preview = note["summary"][:80]
            created = note.get("created_at", "")[:19].replace("T", " ")
            tree.insert("", tk.END, iid=str(note["id"]), values=(
                note.get("title", ""),
                created,
                summary_preview
            ))

        if self._notes_data:
            self.notes_empty.place_forget()
        else:
            self.notes_empty.place(relx=0.5, rely=0.55, anchor="center")
        self.set_status(f"已加载 {len(self._notes_data)} 条笔记")

    def _create_note(self):
        win = tk.Toplevel(self.root)
        win.title("新建笔记")
        win.geometry("680x520")
        win.minsize(520, 400)
        win.transient(self.root)
        win.grab_set()
        surface = self.colors.get("surface", "#ffffff")
        text_color = self.colors.get("text", "#1e293b")
        win.configure(bg=surface)
        tk.Label(
            win, text="新建笔记", font=("Microsoft YaHei UI", 16, "bold"),
            bg=surface, fg=text_color
        ).pack(anchor="w", padx=22, pady=(20, 10))
        title = tk.Entry(win, font=("Microsoft YaHei UI", 12), relief=tk.SOLID, borderwidth=1)
        title.pack(fill=tk.X, padx=22, ipady=7)
        title.insert(0, "无标题笔记")
        content = tk.Text(win, wrap=tk.WORD, relief=tk.SOLID, borderwidth=1, padx=10, pady=10)
        content.pack(fill=tk.BOTH, expand=True, padx=22, pady=12)

        def save():
            note_title = title.get().strip()
            if not note_title:
                messagebox.showwarning("提示", "标题不能为空", parent=win)
                return
            try:
                resp = requests.post(
                    f"{self.api_base}/notes",
                    json={"title": note_title, "content": content.get("1.0", tk.END).strip(), "summary": None},
                    timeout=8,
                )
                if resp.status_code >= 400:
                    raise requests.exceptions.RequestException(resp.text)
                win.destroy()
                self._select_workspace(self.notes_tab)
                self._load_notes()
            except Exception as exc:
                messagebox.showerror("保存失败", str(exc), parent=win)

        buttons = tk.Frame(win, bg=surface)
        buttons.pack(fill=tk.X, padx=22, pady=(0, 18))
        ttk.Button(buttons, text="保存", style="Accent.TButton", command=save).pack(side=tk.RIGHT)
        ttk.Button(buttons, text="取消", style="Ghost.TButton", command=win.destroy).pack(side=tk.RIGHT, padx=8)
        title.selection_range(0, tk.END)
        title.focus_set()
        win.bind("<Control-Return>", lambda _e: save())

    def _view_note(self):
        """查看选中的笔记详情"""
        sel = self.notes_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先在笔记管理标签页中选择一条笔记")
            return
        note_id = int(sel[0])
        note = None
        for n in self._notes_data:
            if n["id"] == note_id:
                note = n
                break
        if not note:
            return

        # 弹窗显示详情
        win = tk.Toplevel(self.root)
        win.title(f"笔记详情 - {note.get('title', '')}")
        win.geometry("700x520")
        win.configure(bg="#ffffff")
        win.transient(self.root)
        win.grab_set()

        # 标题
        header = tk.Frame(win, bg="#1f2a44", height=50)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(
            header, text=note.get("title", "无标题"),
            font=("Microsoft YaHei UI", 14, "bold"),
            bg="#1f2a44", fg="#ffffff"
        ).pack(side=tk.LEFT, padx=18, pady=12)

        # 内容
        text_widget = tk.Text(
            win, wrap=tk.WORD, bg="#fbfcfe", fg="#1d2433",
            relief=tk.FLAT, padx=14, pady=12, font=("Microsoft YaHei UI", 10)
        )
        text_widget.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        content = note.get("content", "") or ""
        summary_str = note.get("summary", "") or ""
        display = content
        if summary_str:
            try:
                formatted = self.format_summary(json.loads(summary_str))
            except (json.JSONDecodeError, TypeError):
                formatted = summary_str
            display = f"## 原文内容\n{content}\n\n{formatted}"

        text_widget.insert("1.0", display)
        text_widget.config(state=tk.DISABLED)

    def _delete_note(self):
        """删除选中的笔记"""
        sel = self.notes_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先在笔记管理标签页中选择一条笔记")
            return
        note_id = int(sel[0])
        title = self.notes_tree.item(sel[0], "values")[0]
        if not messagebox.askyesno("确认删除", f"确定要删除笔记「{title}」吗？"):
            return
        try:
            resp = requests.delete(f"{self.api_base}/notes/{note_id}", timeout=5)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._load_notes()
        except Exception as e:
            messagebox.showerror("错误", f"删除失败: {e}")

    # ── 知识库 ─────────────────────────────────────────

    def _load_knowledge_bases(self):
        try:
            resp = requests.get(f"{self.api_base}/knowledge-bases", timeout=8)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._knowledge_data = resp.json()
        except Exception as exc:
            self.set_status(f"知识库加载失败：{exc}")
            return

        selected = self.kb_tree.selection()
        selected_id = selected[0] if selected else None
        self.kb_tree.delete(*self.kb_tree.get_children())
        for base in self._knowledge_data:
            self.kb_tree.insert("", tk.END, iid=str(base["id"]), values=(
                base.get("name", ""), len(base.get("documents", [])), base.get("description") or "—"
            ))
        if self._knowledge_data:
            self.kb_empty.place_forget()
        else:
            self.kb_empty.place(relx=0.38, rely=0.55, anchor="center")
        preferred_id = selected_id or (str(self._active_course_id) if self._active_course_id else None)
        if preferred_id and self.kb_tree.exists(preferred_id):
            self.kb_tree.selection_set(preferred_id)
        self._show_knowledge_files()

        values = ["不使用课程资料（通用问答）"] + [b["name"] for b in self._knowledge_data]
        current = self.qa_kb.current()
        self.qa_kb["values"] = values
        self.qa_kb.current(current if 0 <= current < len(values) else 0)
        self._load_conversations()
        self._refresh_course_workspace()
        self._refresh_study_plans()
        self.set_status(f"已加载 {len(self._knowledge_data)} 门课程")

    def _selected_knowledge_base(self):
        selection = self.kb_tree.selection()
        if not selection:
            return None
        base_id = int(selection[0])
        return next((b for b in self._knowledge_data if b["id"] == base_id), None)

    def _show_knowledge_files(self):
        self.kb_files.delete(0, tk.END)
        base = self._selected_knowledge_base()
        if not base:
            self.kb_files.insert(tk.END, "选择左侧知识库查看文件")
            return
        documents = base.get("documents", [])
        if not documents:
            self.kb_files.insert(tk.END, "暂无文件")
        for document in documents:
            size = document.get("size", 0)
            status = document.get("status", "ready")
            marker = {"ready": "✓", "processing": "…", "failed": "!"}.get(status, "·")
            if document.get("extraction_warnings"):
                marker = "⚠"
            self.kb_files.insert(tk.END, f"{marker} {document['filename']}  ·  {size / 1024:.1f} KB")

    def _selected_knowledge_document(self):
        base = self._selected_knowledge_base()
        selected = self.kb_files.curselection()
        if not base or not selected or selected[0] >= len(base.get("documents", [])):
            return None
        return base["documents"][selected[0]]

    def _show_document_status(self):
        document = self._selected_knowledge_document()
        if not document:
            return
        status = document.get("status", "ready")
        if status == "failed":
            self.set_status(f"索引失败：{document.get('error') or '未知错误'}")
        elif status == "processing":
            self.set_status(f"正在处理：{document.get('filename', '')}")
        elif document.get("extraction_warnings"):
            self.set_status(document["extraction_warnings"][0])
        else:
            indexed = (document.get("indexed_at") or "")[:19].replace("T", " ")
            self.set_status(f"文件可用 · 最近索引：{indexed or '已完成'}")

    def _open_document(self, document_id, page_number=None):
        url = f"{self.api_base}/knowledge-documents/{document_id}/file"
        if page_number:
            url += f"#page={page_number}"
        webbrowser.open(url, new=2)

    def _open_selected_knowledge_file(self):
        document = self._selected_knowledge_document()
        if not document:
            messagebox.showwarning("提示", "请先选择一个知识文件")
            return
        self._open_document(document["id"])

    def _retry_knowledge_file(self):
        document = self._selected_knowledge_document()
        if not document:
            messagebox.showwarning("提示", "请先选择一个知识文件")
            return

        def worker():
            resp = requests.post(f"{self.api_base}/knowledge-documents/{document['id']}/retry", timeout=300)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.json().get("detail", resp.text))
            return resp.json()

        def success(result):
            self._load_knowledge_bases()
            warnings = result.get("extraction_warnings", [])
            if result.get("status") == "failed":
                messagebox.showerror("重新索引失败", result.get("error") or "无法提取正文")
            elif warnings:
                messagebox.showwarning("文件已索引，有提取提醒", "\n".join(warnings))
            else:
                messagebox.showinfo("完成", "文件已重新解析并建立索引")

        def failure(error):
            self._load_knowledge_bases()
            messagebox.showerror("重新索引失败", error)

        self._start_background_task(
            f"正在重新索引 {document.get('filename', '')}…", worker, success, failure
        )

    def _create_knowledge_base(self):
        name = simpledialog.askstring("新建课程", "课程名称（例如：高等数学）：", parent=self.root)
        if not name or not name.strip():
            return
        description = simpledialog.askstring("课程说明", "选填：简要说明学习目标或范围", parent=self.root)
        try:
            resp = requests.post(
                f"{self.api_base}/knowledge-bases",
                json={"name": name.strip(), "description": (description or "").strip() or None},
                timeout=8,
            )
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.json().get("detail", resp.text))
            self._load_knowledge_bases()
            created_id = str(resp.json()["id"])
            self.kb_tree.selection_set(created_id)
            self.kb_tree.focus(created_id)
            self._show_knowledge_files()
            self._open_course(resp.json()["id"])
        except Exception as exc:
            messagebox.showerror("创建失败", str(exc))

    def _delete_knowledge_base(self):
        base = self._selected_knowledge_base()
        if not base:
            messagebox.showwarning("提示", "请先选择一门课程")
            return
        if not messagebox.askyesno("删除课程", f"确定删除课程「{base['name']}」及其中所有资料吗？"):
            return
        try:
            resp = requests.delete(f"{self.api_base}/knowledge-bases/{base['id']}", timeout=8)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._note_drafts.pop(base["id"], None)
            if self._active_course_id == base["id"]:
                self._active_course_id = None
                self._render_note_draft()
                self._course_conversation_id = None
            self._load_knowledge_bases()
        except Exception as exc:
            messagebox.showerror("删除失败", str(exc))

    def _add_knowledge_file(self):
        base = self._selected_knowledge_base()
        if not base:
            messagebox.showwarning("提示", "请先选择要添加资料的课程")
            return
        path = filedialog.askopenfilename(filetypes=[
            ("支持的文件", "*.pptx *.pdf *.doc *.docx *.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp *.txt"),
            ("所有文件", "*.*"),
        ])
        if not path:
            return

        def worker():
            with open(path, "rb") as stream:
                resp = requests.post(
                    f"{self.api_base}/knowledge-bases/{base['id']}/documents",
                    files={"file": (os.path.basename(path), stream)}, timeout=300,
                )
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.json().get("detail", resp.text))
            return resp.json()

        def success(result):
            self._load_knowledge_bases()
            if self._active_course_id == base["id"]:
                self._refresh_course_workspace()
            warnings = result.get("extraction_warnings", [])
            if result.get("status") == "failed":
                messagebox.showerror("资料解析失败", result.get("error") or "无法提取正文")
            elif warnings:
                messagebox.showwarning("资料已入库，有提取提醒", "\n".join(warnings))
            else:
                messagebox.showinfo("入库完成", "文件与提取内容已持久保存，Agent 现在可以检索它。")

        def failure(error):
            self._load_knowledge_bases()
            messagebox.showerror("入库失败", error)

        self._start_background_task(
            f"正在解析并索引 {os.path.basename(path)}…", worker, success, failure
        )

    def _delete_knowledge_file(self):
        base = self._selected_knowledge_base()
        document = self._selected_knowledge_document()
        if not base or not document:
            messagebox.showwarning("提示", "请先选择一个知识文件")
            return
        self._remove_knowledge_document(base, document)

    def _remove_knowledge_document(self, course, document):
        filename = document["filename"]
        course_id = course["id"]
        document_id = document["id"]
        if not messagebox.askyesno(
            "删除课程资料",
            f"确定从「{course['name']}」删除「{filename}」？\n\n课程中的文件副本和索引会被移除。",
            parent=self.root, default=messagebox.NO,
        ):
            return

        def worker():
            response = requests.delete(f"{self.api_base}/knowledge-documents/{document_id}", timeout=8)
            if response.status_code >= 400 and response.status_code != 404:
                raise requests.exceptions.RequestException(self._response_detail(response))

        def success(_result):
            active_course = self._active_course_id == course_id
            selected_ids = set(self._selected_course_document_ids()) if active_course else set()
            current = next((item for item in self._knowledge_data if item["id"] == course_id), None)
            if current is not None:
                current["documents"] = [item for item in current["documents"] if item["id"] != document_id]
                course_key = str(course_id)
                if self.kb_tree.exists(course_key):
                    self.kb_tree.set(course_key, "文件数", len(current["documents"]))
            self._show_knowledge_files()
            if active_course:
                self._refresh_course_workspace(selected_ids=selected_ids)
            self.set_status(f"已删除资料「{filename}」")

        def failure(error):
            self.set_status(f"删除资料失败：{filename}")
            messagebox.showerror("删除失败", error, parent=self.root)

        self._start_background_task(f"正在删除资料「{filename}」…", worker, success, failure)

    def _export_backup(self):
        include_keys = messagebox.askyesnocancel(
            "备份模型配置",
            "是否将 API Key 一并写入备份？\n\n选择“是”可完整恢复模型配置，但备份文件将包含敏感信息，请妥善保管；选择“否”仅备份学习数据。",
        )
        if include_keys is None:
            return
        save_path = filedialog.asksaveasfilename(
            title="导出学习数据", defaultextension=".zip",
            filetypes=[("AI 学习空间备份", "*.zip")],
            initialfile="ai-learning-backup.zip",
        )
        if not save_path:
            return

        def worker():
            resp = requests.get(
                f"{self.api_base}/backup", params={"include_api_keys": str(include_keys).lower()}, timeout=300
            )
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            with open(save_path, "wb") as stream:
                stream.write(resp.content)
            return save_path

        def success(_result):
            key_note = "，包含模型 API Key" if include_keys else "，不包含 API Key"
            messagebox.showinfo("导出完成", f"笔记、知识库和原文件已备份{key_note}：\n{save_path}")
            self.set_status("备份导出完成")

        self._start_background_task("正在打包学习数据…", worker, success)

    def _restore_backup(self):
        path = filedialog.askopenfilename(
            title="导入学习数据", filetypes=[("AI 学习空间备份", "*.zip")]
        )
        if not path:
            return
        if not messagebox.askyesno("导入备份", "备份内容将作为新数据导入，不会覆盖当前资料。是否继续？"):
            return

        def worker():
            with open(path, "rb") as stream:
                resp = requests.post(
                    f"{self.api_base}/restore",
                    files={"file": (os.path.basename(path), stream, "application/zip")}, timeout=300,
                )
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.json().get("detail", resp.text))
            return resp.json()

        def success(result):
            self._load_knowledge_bases()
            messagebox.showinfo(
                "恢复完成",
                f"已恢复 {result.get('knowledge_bases', 0)} 个知识库、{result.get('notes', 0)} 条笔记、{result.get('providers', 0)} 个模型配置。",
            )
            self.refresh_providers()
            self._load_dashboard()

        self._start_background_task("正在恢复学习数据…", worker, success)

    # ── Agent 问答 ─────────────────────────────────────

    def _current_qa_knowledge_base_id(self):
        index = self.qa_kb.current()
        if index > 0 and index - 1 < len(self._knowledge_data):
            return self._knowledge_data[index - 1]["id"]
        return None

    def _load_conversations(self, select_id=None):
        if not hasattr(self, "qa_conversations"):
            return
        base_id = self._current_qa_knowledge_base_id()
        try:
            params = {"knowledge_base_id": base_id} if base_id is not None else {}
            resp = requests.get(f"{self.api_base}/conversations", params=params, timeout=8)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._conversation_data = resp.json()
        except Exception as exc:
            self.set_status(f"会话加载失败：{exc}")
            return
        self.qa_conversations.delete(0, tk.END)
        for item in self._conversation_data:
            self.qa_conversations.insert(tk.END, item.get("title") or "新会话")
        target_id = select_id or self._conversation_id
        index = next((i for i, item in enumerate(self._conversation_data) if item["id"] == target_id), None)
        if index is not None:
            self.qa_conversations.selection_set(index)
            self.qa_conversations.activate(index)
        elif self._conversation_data:
            self.qa_conversations.selection_set(0)
            self.qa_conversations.activate(0)
            self._load_selected_conversation()
        else:
            self._conversation_id = None
            self._qa_citations = []
            self._set_qa_text("开始一个新问题，首条消息会自动创建并保存会话。")
            self._render_citations([])

    def _new_conversation(self):
        base_id = self._current_qa_knowledge_base_id()
        try:
            resp = requests.post(
                f"{self.api_base}/conversations",
                json={"knowledge_base_id": base_id, "title": "新会话"}, timeout=8,
            )
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._conversation_id = resp.json()["id"]
            self._load_conversations(select_id=self._conversation_id)
            self._set_qa_text("新会话已创建，可以开始提问。")
            self._render_citations([])
        except Exception as exc:
            messagebox.showerror("创建会话失败", str(exc))

    def _delete_conversation(self):
        if self._conversation_id is None:
            messagebox.showwarning("提示", "请先选择一个历史会话")
            return
        if not messagebox.askyesno("删除会话", "确定删除当前会话及全部消息吗？"):
            return
        try:
            resp = requests.delete(f"{self.api_base}/conversations/{self._conversation_id}", timeout=8)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._conversation_id = None
            self._load_conversations()
        except Exception as exc:
            messagebox.showerror("删除失败", str(exc))

    def _load_selected_conversation(self):
        selected = self.qa_conversations.curselection()
        if not selected or selected[0] >= len(self._conversation_data):
            return
        conversation_id = self._conversation_data[selected[0]]["id"]
        try:
            resp = requests.get(f"{self.api_base}/conversations/{conversation_id}", timeout=8)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            data = resp.json()
            self._conversation_id = conversation_id
            self._render_conversation(data.get("messages", []))
        except Exception as exc:
            self.set_status(f"会话读取失败：{exc}")

    def _render_conversation(self, messages):
        blocks = []
        citations = []
        for item in messages:
            name = "你" if item.get("role") == "user" else "Agent"
            blocks.append(f"{name}\n{item.get('content', '')}")
            if item.get("role") == "assistant":
                citations = item.get("citations", [])
        self._set_qa_text("\n\n────────────────────\n\n".join(blocks) or "该会话还没有消息。")
        self._render_citations(citations)

    def _render_citations(self, citations):
        self._qa_citations = citations or []
        self.qa_sources.delete(0, tk.END)
        if not self._qa_citations:
            self.qa_sources.insert(tk.END, "本次回答未使用知识库来源")
            return
        for index, item in enumerate(self._qa_citations, start=1):
            location = f"第 {item['page_number']} 页" if item.get("page_number") else f"片段 {item.get('chunk_index', 0) + 1}"
            self.qa_sources.insert(tk.END, f"[S{index}] {item.get('filename', '')} · {location} · {item.get('excerpt', '')[:80]}")

    def _open_selected_citation(self):
        selected = self.qa_sources.curselection()
        if not selected or selected[0] >= len(self._qa_citations):
            return
        item = self._qa_citations[selected[0]]
        self._open_document(item["document_id"], item.get("page_number"))

    def _preview_selected_citation(self):
        selected = self.qa_sources.curselection()
        if not selected or selected[0] >= len(self._qa_citations):
            return
        item = self._qa_citations[selected[0]]
        if not item.get("page_number"):
            self.pdf_page_label.config(text="该文件无页码")
            return
        self._show_pdf_page(item["document_id"], item["page_number"])

    def _show_pdf_page(self, document_id, page_number):
        def worker():
            resp = requests.get(
                f"{self.api_base}/knowledge-documents/{document_id}/pages/{page_number}/preview",
                timeout=20,
            )
            if resp.status_code >= 400:
                try:
                    detail = resp.json().get("detail", resp.text)
                except ValueError:
                    detail = resp.text
                raise requests.exceptions.RequestException(detail)
            return resp.content

        def success(image_bytes):
            photo = tk.PhotoImage(data=base64.b64encode(image_bytes).decode("ascii"))
            factor = max(1, (photo.width() + 319) // 320)
            if factor > 1:
                photo = photo.subsample(factor, factor)
            self._preview_photo = photo
            self._pdf_document_id = document_id
            self._pdf_page = page_number
            self.pdf_preview.delete("all")
            self.pdf_preview.update_idletasks()
            x = max(self.pdf_preview.winfo_width() // 2, 165)
            self.pdf_preview.create_image(x, 8, image=photo, anchor="n")
            self.pdf_page_label.config(text=f"第 {page_number} 页")

        def failure(error):
            self.set_status(f"PDF 预览失败：{error}")

        self._start_background_task(f"正在打开 PDF 第 {page_number} 页…", worker, success, failure)

    def _change_preview_page(self, delta):
        if self._pdf_document_id is None:
            return
        target = self._pdf_page + delta
        if target < 1:
            return
        self._show_pdf_page(self._pdf_document_id, target)

    def _open_preview_external(self):
        if self._pdf_document_id is not None:
            self._open_document(self._pdf_document_id, self._pdf_page)

    def _ask_agent(self):
        question = self.qa_question.get().strip()
        if not question or (self._qa_thread and self._qa_thread.is_alive()):
            return
        knowledge_base_id = self._current_qa_knowledge_base_id()
        provider_id = self._provider_id(self.qa_provider)

        self.qa_question.delete(0, tk.END)
        self.qa_send.config(state=tk.DISABLED)
        current = self.qa_answer.get("1.0", tk.END).strip()
        pending = f"你\n{question}\n\nAgent\n正在查找资料并思考…"
        self._set_qa_text((current + "\n\n────────────────────\n\n" + pending) if current else pending)
        self._qa_result = None
        self._qa_error = None
        self._qa_thread = threading.Thread(
            target=self._ask_agent_thread,
            args=(question, knowledge_base_id, provider_id, self._conversation_id), daemon=True,
        )
        self._qa_thread.start()
        self.root.after(120, self._poll_qa)

    def _ask_agent_thread(self, question, knowledge_base_id, provider_id, conversation_id):
        try:
            resp = requests.post(
                f"{self.api_base}/questions",
                json={
                    "question": question,
                    "knowledge_base_id": knowledge_base_id,
                    "provider_id": provider_id,
                    "conversation_id": conversation_id,
                },
                timeout=300,
            )
            if resp.status_code >= 400:
                try:
                    detail = resp.json().get("detail", resp.text)
                except ValueError:
                    detail = resp.text
                raise requests.exceptions.RequestException(detail)
            self._qa_result = resp.json()
        except Exception as exc:
            self._qa_error = str(exc)

    def _poll_qa(self):
        if self._qa_thread and self._qa_thread.is_alive():
            self.root.after(120, self._poll_qa)
            return
        self.qa_send.config(state=tk.NORMAL)
        if self._qa_error:
            self._set_qa_text(f"回答失败：{self._qa_error}")
            self.set_status("Agent 回答失败")
            return
        result = self._qa_result or {}
        self._conversation_id = result.get("conversation_id")
        self._render_citations(result.get("citations", []))
        self._load_conversations(select_id=self._conversation_id)
        self._load_selected_conversation()
        self.set_status("Agent 已完成回答")

    def _set_qa_text(self, text):
        self.qa_answer.config(state=tk.NORMAL)
        self.qa_answer.delete("1.0", tk.END)
        self.qa_answer.insert("1.0", text)
        self.qa_answer.config(state=tk.DISABLED)

    def preview_results(self):
        has_text = self.text_preview.get("1.0", tk.END).strip()
        has_summary = self._read_note_draft().text.strip()
        if not has_text and not has_summary:
            messagebox.showinfo("提示", "当前没有可预览的内容，请先上传并处理文件。")
            return
        self._select_workspace(self.course_detail_tab, self.knowledge_tab)
        self._select_course_tool("source")
        self.set_status("正在预览处理结果。")
        messagebox.showinfo("预览", '请在课程工作区切换「资料预览」和「摘要与笔记」查看内容。')

    def save_docx_file(self):
        content = self._read_note_draft().text
        if not content.strip():
            messagebox.showerror("错误", "当前没有可保存的文档内容。请先上传并处理文件。")
            return

        save_path = filedialog.asksaveasfilename(
            defaultextension=".docx",
            filetypes=[("Word 文档", "*.docx")],
            initialfile="笔记.docx"
        )
        if not save_path:
            return

        filename = os.path.basename(save_path)
        self.set_status("正在生成并保存 Word 文档...")

        try:
            response = requests.post(
                f"{self.api_base}/generate-docx",
                json={"note_text": content, "filename": filename}, timeout=60,
            )
            if response.status_code >= 400:
                try:
                    detail = response.json().get("detail", response.text)
                except ValueError:
                    detail = response.text
                raise requests.exceptions.RequestException(f"下载失败: {detail}")

            with open(save_path, "wb") as f:
                f.write(response.content)

            self.generated_file_path = save_path
            self.set_status(f"文档已保存：{save_path}")
            messagebox.showinfo("成功", f"文档已保存到：{save_path}")
        except requests.exceptions.RequestException as exc:
            messagebox.showerror("错误", f"下载失败: {exc}")
            self.set_status("文档保存失败。")
        except Exception as exc:
            messagebox.showerror("错误", f"未知错误: {exc}")
            self.set_status("文档保存失败。")



# ═══════════════════════════════════════════════════════════
# SettingsWindow —— AI 配置管理窗口
# ═══════════════════════════════════════════════════════════

class SettingsWindow:
    """AI 提供商管理窗口"""

    def __init__(self, parent, refresh_callback=None):
        self._parent = parent
        self._refresh_callback = refresh_callback
        self._api_base = os.getenv("AI_NOTE_API_BASE", "http://localhost:8000/api")
        self._build()
        self._load()

    def _build(self):
        self._win = tk.Toplevel(self._parent)
        self._win.title("AI 提供商设置")
        self._win.geometry("680x460")
        self._win.minsize(560, 360)
        self._win.configure(bg="#f4f6fb")
        self._win.transient(self._parent)
        self._win.grab_set()

        # 标题栏
        header = tk.Frame(self._win, bg="#1f2a44", height=60)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(
            header, text="AI 提供商设置",
            font=("Microsoft YaHei UI", 16, "bold"),
            bg="#1f2a44", fg="#ffffff"
        ).pack(side=tk.LEFT, padx=20, pady=16)

        # 列表卡片
        card = tk.Frame(self._win, bg="#ffffff", highlightthickness=1, highlightbackground="#d9e2f0")
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)

        # Treeview
        columns = ("名称", "模型", "状态")
        self._tree = ttk.Treeview(card, columns=columns, show="headings", height=8)
        for col in columns:
            self._tree.heading(col, text=col)
        self._tree.column("名称", width=140)
        self._tree.column("模型", width=180)
        self._tree.column("状态", width=100)
        self._tree.pack(fill=tk.BOTH, expand=True, padx=12, pady=(12, 6))

        # 样式
        style = ttk.Style()
        style.configure("Treeview", background="#ffffff", fieldbackground="#ffffff", rowheight=30)
        style.configure("Treeview.Heading", background="#eaf0fb", font=("Microsoft YaHei UI", 10, "bold"))

        # 按钮区
        btn_frame = tk.Frame(card, bg="#ffffff")
        btn_frame.pack(fill=tk.X, padx=12, pady=(6, 14))

        ttk.Button(btn_frame, text="设为活跃", style="Ghost.TButton", command=self._activate).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="编辑", style="Ghost.TButton", command=self._edit).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="删除", style="Ghost.TButton", command=self._delete).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="添加", style="Accent.TButton", command=self._add).pack(side=tk.RIGHT, padx=4)

    # ── 数据 ────────────────────────────────────────────

    def _load(self):
        try:
            resp = requests.get(f"{self._api_base}/providers", timeout=5)
            if resp.status_code < 400:
                providers = resp.json()
                status_resp = requests.get(f"{self._api_base}/config/status", timeout=5)
                active_id = status_resp.json().get("active_provider_id") if status_resp.status_code < 400 else None
            else:
                providers, active_id = [], None
        except Exception:
            providers, active_id = [], None

        self._providers = providers

        self._tree.delete(*self._tree.get_children())
        for p in providers:
            status = "当前使用" if p["id"] == active_id else ""
            self._tree.insert("", tk.END, iid=p["id"], values=(p["name"], p["model"], status))

    def _selected_id(self):
        sel = self._tree.selection()
        return sel[0] if sel else None

    # ── 动作 ────────────────────────────────────────────

    def _add(self):
        ProviderDialog(self._win, mode="add", on_save=lambda: self._load())

    def _edit(self):
        pid = self._selected_id()
        if not pid:
            messagebox.showwarning("提示", "请先选择一个提供商")
            return
        provider = next((item for item in getattr(self, "_providers", []) if item["id"] == pid), None)
        if provider is None:
            messagebox.showerror("错误", "无法读取该模型配置")
            return
        ProviderDialog(
            self._win, mode="edit", provider_id=pid,
            initial={
                "name": provider["name"],
                "base_url": provider["base_url"],
                "model": provider["model"],
            },
            on_save=lambda: self._load()
        )

    def _delete(self):
        pid = self._selected_id()
        if not pid:
            messagebox.showwarning("提示", "请先选择一个提供商")
            return
        name = self._tree.item(pid, "values")[0]
        if not messagebox.askyesno("确认删除", f"确定要删除 AI 提供商「{name}」吗？"):
            return
        try:
            resp = requests.delete(f"{self._api_base}/providers/{pid}", timeout=5)
            if resp.status_code >= 400:
                detail = resp.json().get("detail", resp.text)
                raise requests.exceptions.RequestException(detail)
            self._load()
            if self._refresh_callback:
                self._refresh_callback()
        except Exception as e:
            messagebox.showerror("错误", f"删除失败: {e}")

    def _activate(self):
        pid = self._selected_id()
        if not pid:
            messagebox.showwarning("提示", "请先选择一个提供商")
            return
        try:
            resp = requests.put(f"{self._api_base}/providers/{pid}/activate", timeout=5)
            if resp.status_code >= 400:
                detail = resp.json().get("detail", resp.text)
                raise requests.exceptions.RequestException(detail)
            self._load()
            if self._refresh_callback:
                self._refresh_callback()
        except Exception as e:
            messagebox.showerror("错误", f"设置失败: {e}")


# ═══════════════════════════════════════════════════════════
# ProviderDialog —— 添加/编辑 AI 提供商弹窗
# ═══════════════════════════════════════════════════════════

class ProviderDialog:
    """添加或编辑 AI 提供商的弹窗"""

    def __init__(self, parent, mode="add", provider_id=None, initial=None, on_save=None):
        self._parent = parent
        self._mode = mode
        self._provider_id = provider_id
        self._initial = initial or {}
        self._on_save = on_save
        self._api_base = os.getenv("AI_NOTE_API_BASE", "http://localhost:8000/api")
        self._test_thread = None
        self._test_result = None
        self._test_error = None
        self._build()

    def _build(self):
        self._win = tk.Toplevel(self._parent)
        title = "添加 AI 提供商" if self._mode == "add" else "编辑 AI 提供商"
        self._win.title(title)
        self._win.geometry("480x500")
        self._win.minsize(460, 480)
        self._win.resizable(False, False)
        self._win.configure(bg="#f4f6fb")
        self._win.transient(self._parent)
        self._win.grab_set()
        self._win.bind("<Return>", lambda _event: self._save())
        self._win.bind("<Escape>", lambda _event: self._win.destroy())

        # 标题
        header = tk.Frame(self._win, bg="#1f2a44", height=50)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(
            header, text=title,
            font=("Microsoft YaHei UI", 13, "bold"),
            bg="#1f2a44", fg="#ffffff"
        ).pack(side=tk.LEFT, padx=18, pady=12)

        # 固定在窗口底部，避免表单内容较高时操作按钮被遮挡
        actions = tk.Frame(self._win, bg="#ffffff", height=68)
        actions.pack(side=tk.BOTTOM, fill=tk.X)
        actions.pack_propagate(False)
        ttk.Button(
            actions, text="确定", style="Accent.TButton", command=self._save
        ).pack(side=tk.RIGHT, padx=(8, 18), pady=14)
        ttk.Button(
            actions, text="取消", style="Ghost.TButton", command=self._win.destroy
        ).pack(side=tk.RIGHT, pady=14)
        self._test_button = ttk.Button(
            actions, text="测试连接", style="Ghost.TButton", command=self._test_connection
        )
        self._test_button.pack(side=tk.LEFT, padx=18, pady=14)

        # 表单
        card = tk.Frame(self._win, bg="#ffffff", highlightthickness=1, highlightbackground="#d9e2f0")
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)

        preset_row = tk.Frame(card, bg="#ffffff")
        preset_row.pack(fill=tk.X, padx=16, pady=(12, 2))
        tk.Label(
            preset_row, text="常用预设", font=("Microsoft YaHei UI", 10, "bold"),
            bg="#ffffff", fg="#1f2a44"
        ).pack(side=tk.LEFT)
        self._preset = ttk.Combobox(
            preset_row, state="readonly", width=24,
            values=("DeepSeek", "通义千问（阿里云百炼·北京）", "自定义")
        )
        self._preset.pack(side=tk.RIGHT)
        self._preset.current(0 if self._mode == "add" else 2)
        self._preset.bind("<<ComboboxSelected>>", self._apply_preset)

        fields = [
            ("名称", "name", ""),
            ("API Key", "api_key", "*"),
            ("Base URL", "base_url", ""),
            ("模型", "model", ""),
        ]
        self._entries = {}

        for idx, (label, key, show) in enumerate(fields):
            tk.Label(
                card, text=label,
                font=("Microsoft YaHei UI", 10, "bold"),
                bg="#ffffff", fg="#1f2a44"
            ).pack(anchor="w", padx=16, pady=(8, 2))

            show_char = show if show else ""
            entry = tk.Entry(
                card, font=("Microsoft YaHei UI", 10),
                show=show_char if show_char else "",
                relief=tk.SOLID, borderwidth=1
            )
            entry.pack(fill=tk.X, padx=16, ipady=4)

            # 预填（编辑模式）
            if self._mode == "edit" and key in self._initial and key != "api_key":
                entry.insert(0, self._initial[key])
            # 编辑模式下 API Key 留空，显示提示
            if self._mode == "edit" and key == "api_key":
                entry.insert(0, "留空则保持不变")
                entry.config(fg="#999999")
                entry.bind("<FocusIn>", lambda e, ent=entry: self._clear_placeholder(ent))

            if key == "base_url" and not entry.get():
                entry.insert(0, "https://api.deepseek.com")
            if key == "model" and not entry.get():
                entry.insert(0, "deepseek-chat")

            self._entries[key] = entry

        self._entries["name"].focus_set()

    def _apply_preset(self, _event=None):
        preset = self._preset.get()
        values = {
            "DeepSeek": ("DeepSeek", "https://api.deepseek.com", "deepseek-chat"),
            "通义千问（阿里云百炼·北京）": (
                "Qwen", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen3.8-max"
            ),
        }.get(preset)
        if not values:
            return
        for key, value in zip(("name", "base_url", "model"), values):
            entry = self._entries[key]
            entry.delete(0, tk.END)
            entry.insert(0, value)

    def _form_values(self):
        api_key = self._entries["api_key"].get().strip()
        if self._mode == "edit" and api_key == "留空则保持不变":
            api_key = ""
        return {
            "provider_id": self._provider_id,
            "api_key": api_key or None,
            "base_url": self._entries["base_url"].get().strip(),
            "model": self._entries["model"].get().strip(),
        }

    def _test_connection(self):
        values = self._form_values()
        if not values["base_url"] or not values["model"]:
            messagebox.showwarning("验证", "Base URL 和模型名称不能为空", parent=self._win)
            return
        self._test_button.config(state=tk.DISABLED, text="测试中…")
        self._test_result = None
        self._test_error = None
        self._test_thread = threading.Thread(
            target=self._test_connection_thread, args=(values,), daemon=True
        )
        self._test_thread.start()
        self._win.after(120, self._poll_connection_test)

    def _test_connection_thread(self, values):
        try:
            resp = requests.post(f"{self._api_base}/providers/test", json=values, timeout=35)
            if resp.status_code >= 400:
                try:
                    detail = resp.json().get("detail", resp.text)
                except ValueError:
                    detail = resp.text
                raise requests.exceptions.RequestException(detail)
            self._test_result = resp.json().get("message", "连接成功")
        except Exception as exc:
            self._test_error = str(exc)

    def _poll_connection_test(self):
        if self._test_thread and self._test_thread.is_alive():
            self._win.after(120, self._poll_connection_test)
            return
        self._test_button.config(state=tk.NORMAL, text="测试连接")
        if self._test_error:
            messagebox.showerror("连接测试失败", self._test_error, parent=self._win)
        else:
            messagebox.showinfo("连接测试", self._test_result or "连接成功", parent=self._win)

    def _clear_placeholder(self, entry):
        if entry.get() == "留空则保持不变":
            entry.delete(0, tk.END)
            entry.config(fg="#1d2433", show="*")

    def _save(self):
        name = self._entries["name"].get().strip()
        api_key = self._entries["api_key"].get().strip()
        base_url = self._entries["base_url"].get().strip()
        model = self._entries["model"].get().strip()

        if not name:
            messagebox.showwarning("验证", "名称不能为空")
            return
        if self._mode == "add" and not api_key:
            messagebox.showwarning("验证", "API Key 不能为空")
            return

        # 编辑模式下，如果 key 是占位符则不传
        if self._mode == "edit" and api_key in ("", "留空则保持不变"):
            api_key = None

        try:
            if self._mode == "add":
                resp = requests.post(
                    f"{self._api_base}/providers",
                    json={"name": name, "api_key": api_key, "base_url": base_url, "model": model},
                    timeout=5
                )
            else:
                body = {"name": name, "base_url": base_url, "model": model}
                if api_key is not None:
                    body["api_key"] = api_key
                resp = requests.put(
                    f"{self._api_base}/providers/{self._provider_id}",
                    json=body, timeout=5
                )

            if resp.status_code >= 400:
                detail = resp.json().get("detail", resp.text)
                raise requests.exceptions.RequestException(detail)

            self._win.destroy()
            if self._on_save:
                self._on_save()
        except Exception as e:
            messagebox.showerror("错误", f"保存失败: {e}")


# ═══════════════════════════════════════════════════════════

if __name__ == "__main__":
    root = tk.Tk()
    app = AINoteAssistant(root)
    root.mainloop()
