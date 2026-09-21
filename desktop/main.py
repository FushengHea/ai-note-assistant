import json
import os
import threading
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import requests


class AINoteAssistant:
    def __init__(self, root):
        self.root = root
        self.root.title("AI 笔记助手")
        self.root.geometry("1180x780")
        self.root.minsize(1020, 680)

        self.api_base = os.getenv("AI_NOTE_API_BASE", "http://localhost:8000/api")
        self.web_portal_url = os.getenv("AI_NOTE_WEB_URL", "http://localhost:8000")

        self.file_path = None
        self.generated_file_path = None
        self.summary_data = None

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

        self._configure_window()
        self.create_widgets()
        self.refresh_providers()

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
        style.configure("TNotebook", background="#f4f6fb", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(19, 10), font=("Microsoft YaHei UI", 10, "bold"), borderwidth=0)
        style.map("TNotebook.Tab", background=[("selected", "#ffffff"), ("!selected", "#eef2ff")], foreground=[("selected", "#4f46e5"), ("!selected", "#64748b")])
        style.configure("Status.TLabel", background="#eef2ff", foreground="#475569", padding=(14, 8))
        style.configure("Treeview", background="#ffffff", fieldbackground="#ffffff", foreground="#334155", rowheight=34, borderwidth=0)
        style.configure("Treeview.Heading", background="#f1f5f9", foreground="#334155", font=("Microsoft YaHei UI", 10, "bold"), padding=8)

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
            text="笔记整理 · 学科知识库 · 智能问答",
            font=("Microsoft YaHei UI", 10),
            bg="#111827",
            fg="#a5b4fc"
        ).pack(anchor="w", pady=(8, 0))

        header_right = tk.Frame(header, bg="#111827")
        header_right.pack(side=tk.RIGHT, padx=20, pady=26)
        ttk.Button(header_right, text="打开网页端", style="Ghost.TButton", command=self.open_web_portal).pack(side=tk.RIGHT, padx=6)
        ttk.Button(header_right, text="检查后端连接", style="Ghost.TButton", command=self.check_backend).pack(side=tk.RIGHT, padx=6)

        main = tk.Frame(self.root, bg="#f5f7fb")
        main.pack(fill=tk.BOTH, expand=True, padx=18, pady=16)

        control_card = self._create_card(main)
        control_card.pack(fill=tk.X, pady=(0, 14))

        self._build_control_section(control_card)

        content_card = self._create_card(main)
        content_card.pack(fill=tk.BOTH, expand=True)

        self._build_content_section(content_card)

        # 进度条（处理中显示）
        self.progress = ttk.Progressbar(
            self.root, mode="indeterminate", length=200
        )

        self.status_var = tk.StringVar(value="就绪。请选择文件并开始处理。")
        status = ttk.Label(self.root, textvariable=self.status_var, style="Status.TLabel", anchor="w")
        status.pack(fill=tk.X, side=tk.BOTTOM)

    def _create_card(self, parent):
        card = tk.Frame(parent, bg="#ffffff", highlightthickness=1, highlightbackground="#d9e2f0")
        return card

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
        self.tab_control = ttk.Notebook(parent)
        self.tab_control.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        self.text_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.summary_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.notes_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.knowledge_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.qa_tab = tk.Frame(self.tab_control, bg="#ffffff")

        self.tab_control.add(self.text_tab, text="  文本提取  ")
        self.tab_control.add(self.summary_tab, text="  AI 总结  ")
        self.tab_control.add(self.notes_tab, text="  我的笔记  ")
        self.tab_control.add(self.knowledge_tab, text="  学科知识库  ")
        self.tab_control.add(self.qa_tab, text="  向 Agent 提问  ")
        self.tab_control.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self.text_preview = tk.Text(
            self.text_tab,
            wrap=tk.WORD,
            bg="#fbfcfe",
            fg="#1d2433",
            relief=tk.FLAT,
            padx=14,
            pady=12,
            insertbackground="#1d2433"
        )
        self.text_preview.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        self.summary_preview = tk.Text(
            self.summary_tab,
            wrap=tk.WORD,
            bg="#fbfcfe",
            fg="#1d2433",
            relief=tk.FLAT,
            padx=14,
            pady=12,
            insertbackground="#1d2433"
        )
        self.summary_preview.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        # ── 笔记管理标签页 ──
        notes_toolbar = tk.Frame(self.notes_tab, bg="#ffffff")
        notes_toolbar.pack(fill=tk.X, padx=12, pady=(12, 6))

        tk.Label(
            notes_toolbar, text="历史笔记",
            font=("Microsoft YaHei UI", 12, "bold"),
            bg="#ffffff", fg="#1f2a44"
        ).pack(side=tk.LEFT)

        ttk.Button(
            notes_toolbar, text="删除选中", style="Ghost.TButton",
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

        # 双击查看笔记详情
        self.notes_tree.bind("<Double-1>", lambda e: self._view_note())

        self._build_knowledge_tab()
        self._build_qa_tab()

    def _section_title(self, parent, title, subtitle):
        box = tk.Frame(parent, bg="#ffffff")
        box.pack(fill=tk.X, padx=20, pady=(18, 10))
        tk.Label(box, text=title, font=("Microsoft YaHei UI", 15, "bold"), bg="#ffffff", fg="#0f172a").pack(anchor="w")
        tk.Label(box, text=subtitle, font=("Microsoft YaHei UI", 9), bg="#ffffff", fg="#64748b").pack(anchor="w", pady=(4, 0))
        return box

    def _build_knowledge_tab(self):
        head = self._section_title(self.knowledge_tab, "学科知识库", "文件原文与提取内容会持久保存，供 Agent 后续问答检索。")
        ttk.Button(head, text="＋ 新建知识库", style="Accent.TButton", command=self._create_knowledge_base).pack(side=tk.RIGHT)
        ttk.Button(head, text="添加文件", style="Ghost.TButton", command=self._add_knowledge_file).pack(side=tk.RIGHT, padx=8)
        ttk.Button(head, text="删除", style="Ghost.TButton", command=self._delete_knowledge_base).pack(side=tk.RIGHT)

        body = tk.Frame(self.knowledge_tab, bg="#ffffff")
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 18))
        self.kb_tree = ttk.Treeview(body, columns=("学科", "文件数", "说明"), show="headings")
        for col in ("学科", "文件数", "说明"):
            self.kb_tree.heading(col, text=col)
        self.kb_tree.column("学科", width=210)
        self.kb_tree.column("文件数", width=90, anchor="center")
        self.kb_tree.column("说明", width=360)
        self.kb_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        side = tk.Frame(body, bg="#f8fafc", width=310, highlightthickness=1, highlightbackground="#e2e8f0")
        side.pack(side=tk.RIGHT, fill=tk.Y, padx=(14, 0))
        side.pack_propagate(False)
        tk.Label(side, text="库内文件", font=("Microsoft YaHei UI", 11, "bold"), bg="#f8fafc", fg="#0f172a").pack(anchor="w", padx=14, pady=(14, 8))
        self.kb_files = tk.Listbox(side, bg="#f8fafc", fg="#475569", relief=tk.FLAT, selectbackground="#c7d2fe", activestyle="none")
        self.kb_files.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        ttk.Button(side, text="移除选中文件", style="Ghost.TButton", command=self._delete_knowledge_file).pack(fill=tk.X, padx=10, pady=(0, 10))
        self.kb_tree.bind("<<TreeviewSelect>>", lambda _e: self._show_knowledge_files())

    def _build_qa_tab(self):
        head = self._section_title(self.qa_tab, "向 Agent 提问", "可选择一个学科知识库，让回答优先依据你长期保存的资料。")
        selector = tk.Frame(head, bg="#ffffff")
        selector.pack(side=tk.RIGHT)
        tk.Label(selector, text="知识库", bg="#ffffff", fg="#64748b").pack(side=tk.LEFT, padx=(0, 8))
        self.qa_kb = ttk.Combobox(selector, state="readonly", width=24)
        self.qa_kb.pack(side=tk.LEFT)

        chat = tk.Frame(self.qa_tab, bg="#f8fafc", highlightthickness=1, highlightbackground="#e2e8f0")
        chat.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 12))
        self.qa_answer = tk.Text(chat, wrap=tk.WORD, bg="#f8fafc", fg="#1e293b", relief=tk.FLAT, padx=22, pady=18, spacing1=3, spacing3=7)
        self.qa_answer.pack(fill=tk.BOTH, expand=True)
        self.qa_answer.insert("1.0", "你好！选择知识库后，可以问我概念解释、资料对比、复习提纲等问题。")
        self.qa_answer.config(state=tk.DISABLED)

        askbar = tk.Frame(self.qa_tab, bg="#ffffff")
        askbar.pack(fill=tk.X, padx=20, pady=(0, 18))
        self.qa_question = tk.Entry(askbar, font=("Microsoft YaHei UI", 11), relief=tk.SOLID, borderwidth=1)
        self.qa_question.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=10)
        self.qa_question.bind("<Return>", lambda _e: self._ask_agent())
        self.qa_send = ttk.Button(askbar, text="发送问题  ➜", style="Accent.TButton", command=self._ask_agent)
        self.qa_send.pack(side=tk.RIGHT, padx=(10, 0))

    def set_status(self, text):
        self.status_var.set(text)

    def _on_tab_changed(self, event):
        """标签页切换时自动刷新笔记列表"""
        current_tab = self.tab_control.tab(self.tab_control.select(), "text")
        if "我的笔记" in current_tab:
            self._load_notes()
        elif "学科知识库" in current_tab or "Agent" in current_tab:
            self._load_knowledge_bases()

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

        # 禁用按钮，显示进度条
        self.save_file_button.config(state=tk.DISABLED)
        self.summary_data = None
        self._thread_error = None
        self.set_status("正在上传并提取文本...")
        self.progress.pack(fill=tk.X, side=tk.BOTTOM)
        self.progress.start(10)

        # 在后台线程中执行
        self._process_thread = threading.Thread(
            target=self._process_in_thread, daemon=True
        )
        self._process_thread.start()
        self.root.after(100, self._poll_thread)

    def _process_in_thread(self):
        """后台线程：上传 → 提取 → 总结 → 自动保存"""
        file_path = self.file_path
        api_base = self.api_base
        provider_ids = self._provider_ids[:]
        ai_selector_current = self.ai_selector.current() if self._provider_ids else -1

        try:
            # 上传提取
            with open(file_path, "rb") as f:
                files = {"file": (os.path.basename(file_path), f)}
                response = requests.post(f"{api_base}/upload", files=files)
                if response.status_code >= 400:
                    try:
                        detail = response.json().get("detail", response.text)
                    except ValueError:
                        detail = response.text
                    raise requests.exceptions.RequestException(f"上传失败: {detail}")
                upload_data = response.json()

            text = upload_data.get("text", "")

            # AI 总结
            provider_id = None
            if provider_ids:
                if 0 <= ai_selector_current < len(provider_ids):
                    provider_id = provider_ids[ai_selector_current]
            summary_response = requests.post(
                f"{api_base}/summarize",
                json={"text": text, "provider_id": provider_id}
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
            except Exception:
                pass  # 保存失败不影响主流程

            self._process_result = {
                "text": text,
                "summary_data": summary_data,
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
            self.save_file_button.config(state=tk.DISABLED)
            return

        result = getattr(self, "_process_result", None)
        if not result:
            self.set_status("处理失败。")
            return

        text = result["text"]
        self.summary_data = result["summary_data"]

        # 更新文本预览
        self.text_preview.delete("1.0", tk.END)
        self.text_preview.insert(tk.END, text or "未提取到文本内容。")

        # 更新总结预览
        summary_text = self.format_summary(self.summary_data)
        self.summary_preview.delete("1.0", tk.END)
        self.summary_preview.insert(tk.END, summary_text)
        self.tab_control.select(self.summary_tab)

        self.save_file_button.config(state=tk.NORMAL)
        self.set_status("处理完成，可以预览内容或保存文档。笔记已自动保存。")

        if self._thread_error:
            self.set_status(f"处理完成，但{self._thread_error}")

        messagebox.showinfo("成功", 'AI 总结完成！请点击「保存生成文档」以下载 Word 文件。\n笔记已自动保存到「笔记管理」标签页。')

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

        self.ai_selector["values"] = self._provider_labels
        self.ai_selector["state"] = "readonly"

        # 选中当前活跃的
        active_id = status.get("active_provider_id")
        if active_id and active_id in self._provider_ids:
            idx = self._provider_ids.index(active_id)
            self.ai_selector.current(idx)
        else:
            self.ai_selector.current(0)

    def _set_no_providers(self):
        """无提供商时的下拉框状态"""
        self._provider_ids = []
        self._provider_labels = []
        self.ai_selector["values"] = ["暂无 AI 提供商"]
        self.ai_selector.current(0)
        self.ai_selector["state"] = "disabled"

    def open_settings(self):
        """打开 AI 管理窗口"""
        SettingsWindow(self.root, refresh_callback=self.refresh_providers)

    # ── 原有方法 ────────────────────────────────────────

    def format_summary(self, summary_data):
        """结构化展示 AI 总结预览"""
        if not isinstance(summary_data, dict):
            return str(summary_data)

        lines = []

        # ── 总结 ──
        summary = summary_data.get("summary", "")
        if summary:
            lines.append("━" * 52)
            lines.append("  📝  总  结")
            lines.append("━" * 52)
            lines.append(summary)
            lines.append("")

        # ── 知识点提炼 ──
        kp = summary_data.get("knowledge_points", "")
        if kp:
            lines.append("─" * 52)
            lines.append("  📚  知识点提炼")
            lines.append("─" * 52)
            lines.append(kp)
            lines.append("")

        # ── 重点 ──
        highlights = summary_data.get("highlights", [])
        if highlights:
            lines.append("─" * 52)
            lines.append("  ⭐  重  点")
            lines.append("─" * 52)
            for h in highlights:
                if isinstance(h, str):
                    lines.append(f"  •  {h}")
            lines.append("")

        # ── 易错点 ──
        pitfalls = summary_data.get("pitfalls", [])
        if pitfalls:
            lines.append("─" * 52)
            lines.append("  ⚠️   易 错 点")
            lines.append("─" * 52)
            for p in pitfalls:
                if isinstance(p, str):
                    lines.append(f"  •  {p}")

        return "\n".join(lines)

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
            summary_preview = ""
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

        self.set_status(f"已加载 {len(self._notes_data)} 条笔记")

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
        display = f"{'━' * 52}\n  📄 原文内容\n{'━' * 52}\n{content}\n\n"
        display += f"{'━' * 52}\n  🤖 AI 总结\n{'━' * 52}\n"
        try:
            summary_data = json.loads(summary_str)
            display += self.format_summary(summary_data)
        except (json.JSONDecodeError, TypeError):
            display += summary_str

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
        if selected_id and self.kb_tree.exists(selected_id):
            self.kb_tree.selection_set(selected_id)
        self._show_knowledge_files()

        values = ["不使用知识库（通用问答）"] + [b["name"] for b in self._knowledge_data]
        current = self.qa_kb.current()
        self.qa_kb["values"] = values
        self.qa_kb.current(current if 0 <= current < len(values) else 0)
        self.set_status(f"已加载 {len(self._knowledge_data)} 个知识库")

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
            self.kb_files.insert(tk.END, f"{document['filename']}  ·  {size / 1024:.1f} KB")

    def _create_knowledge_base(self):
        name = simpledialog.askstring("新建知识库", "学科名称（例如：高等数学）：", parent=self.root)
        if not name or not name.strip():
            return
        description = simpledialog.askstring("知识库说明", "选填：简要说明学习范围", parent=self.root)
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
        except Exception as exc:
            messagebox.showerror("创建失败", str(exc))

    def _delete_knowledge_base(self):
        base = self._selected_knowledge_base()
        if not base:
            messagebox.showwarning("提示", "请先选择一个知识库")
            return
        if not messagebox.askyesno("删除知识库", f"确定删除「{base['name']}」及其中所有文件吗？"):
            return
        try:
            resp = requests.delete(f"{self.api_base}/knowledge-bases/{base['id']}", timeout=8)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._load_knowledge_bases()
        except Exception as exc:
            messagebox.showerror("删除失败", str(exc))

    def _add_knowledge_file(self):
        base = self._selected_knowledge_base()
        if not base:
            messagebox.showwarning("提示", "请先选择要添加文件的知识库")
            return
        path = filedialog.askopenfilename(filetypes=[
            ("支持的文件", "*.pptx *.pdf *.doc *.docx *.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp *.txt"),
            ("所有文件", "*.*"),
        ])
        if not path:
            return
        self.set_status(f"正在将 {os.path.basename(path)} 加入知识库…")
        try:
            with open(path, "rb") as stream:
                resp = requests.post(
                    f"{self.api_base}/knowledge-bases/{base['id']}/documents",
                    files={"file": (os.path.basename(path), stream)}, timeout=300,
                )
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.json().get("detail", resp.text))
            self._load_knowledge_bases()
            self.kb_tree.selection_set(str(base["id"]))
            self._show_knowledge_files()
            messagebox.showinfo("入库完成", "文件与提取内容已持久保存，Agent 现在可以检索它。")
        except Exception as exc:
            messagebox.showerror("入库失败", str(exc))

    def _delete_knowledge_file(self):
        base = self._selected_knowledge_base()
        selected = self.kb_files.curselection()
        if not base or not selected or not base.get("documents"):
            messagebox.showwarning("提示", "请先选择一个知识文件")
            return
        document = base["documents"][selected[0]]
        if not messagebox.askyesno("移除文件", f"确定移除「{document['filename']}」吗？"):
            return
        try:
            resp = requests.delete(f"{self.api_base}/knowledge-documents/{document['id']}", timeout=8)
            if resp.status_code >= 400:
                raise requests.exceptions.RequestException(resp.text)
            self._load_knowledge_bases()
            self.kb_tree.selection_set(str(base["id"]))
            self._show_knowledge_files()
        except Exception as exc:
            messagebox.showerror("移除失败", str(exc))

    # ── Agent 问答 ─────────────────────────────────────

    def _ask_agent(self):
        question = self.qa_question.get().strip()
        if not question or (self._qa_thread and self._qa_thread.is_alive()):
            return
        knowledge_base_id = None
        if self.qa_kb.current() > 0 and self.qa_kb.current() - 1 < len(self._knowledge_data):
            knowledge_base_id = self._knowledge_data[self.qa_kb.current() - 1]["id"]
        provider_id = None
        if self._provider_ids and 0 <= self.ai_selector.current() < len(self._provider_ids):
            provider_id = self._provider_ids[self.ai_selector.current()]

        self.qa_question.delete(0, tk.END)
        self.qa_send.config(state=tk.DISABLED)
        self._set_qa_text(f"你：{question}\n\nAgent 正在查找资料并思考…")
        self._qa_result = None
        self._qa_error = None
        self._qa_thread = threading.Thread(
            target=self._ask_agent_thread,
            args=(question, knowledge_base_id, provider_id), daemon=True,
        )
        self._qa_thread.start()
        self.root.after(120, self._poll_qa)

    def _ask_agent_thread(self, question, knowledge_base_id, provider_id):
        try:
            resp = requests.post(
                f"{self.api_base}/questions",
                json={"question": question, "knowledge_base_id": knowledge_base_id, "provider_id": provider_id},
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
        sources = result.get("sources", [])
        source_text = "、".join(sources) if sources else "通用知识"
        self._set_qa_text(f"Agent\n\n{result.get('answer', '')}\n\n──────────\n参考：{source_text}")
        self.set_status("Agent 已完成回答")

    def _set_qa_text(self, text):
        self.qa_answer.config(state=tk.NORMAL)
        self.qa_answer.delete("1.0", tk.END)
        self.qa_answer.insert("1.0", text)
        self.qa_answer.config(state=tk.DISABLED)

    def preview_results(self):
        has_text = self.text_preview.get("1.0", tk.END).strip()
        has_summary = self.summary_preview.get("1.0", tk.END).strip()
        if not has_text and not has_summary:
            messagebox.showinfo("提示", "当前没有可预览的内容，请先上传并处理文件。")
            return
        self.tab_control.select(self.text_tab)
        self.set_status("正在预览处理结果。")
        messagebox.showinfo("预览", '请查看「提取文本」和「AI 总结」标签页中的内容。')

    def save_docx_file(self):
        if not self.summary_data:
            messagebox.showerror("错误", "当前没有可保存的文档内容。请先上传并处理文件。")
            return

        save_path = filedialog.asksaveasfilename(
            defaultextension=".docx",
            filetypes=[("Word 文档", "*.docx")],
            initialfile="summary.docx"
        )
        if not save_path:
            return

        filename = os.path.basename(save_path)
        self.set_status("正在生成并保存 Word 文档...")

        try:
            response = requests.post(
                f"{self.api_base}/generate-docx",
                json={"summary_data": self.summary_data, "filename": filename}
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
        values = self._tree.item(pid, "values")
        ProviderDialog(
            self._win, mode="edit", provider_id=pid,
            initial={"name": values[0], "model": values[1]},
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
