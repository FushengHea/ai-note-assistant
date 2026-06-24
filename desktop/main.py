import os
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import requests


class AINoteAssistant:
    def __init__(self, root):
        self.root = root
        self.root.title("AI 笔记助手")
        self.root.geometry("980x720")
        self.root.minsize(900, 640)

        self.api_base = os.getenv("AI_NOTE_API_BASE", "http://localhost:8000/api")
        self.web_portal_url = os.getenv("AI_NOTE_WEB_URL", "http://localhost:8000/docs")

        self.file_path = None
        self.generated_file_path = None
        self.summary_data = None

        self._configure_window()
        self.create_widgets()

    def _configure_window(self):
        self.root.configure(bg="#f4f6fb")
        self.root.option_add("*Font", ("Microsoft YaHei UI", 10))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#f4f6fb")
        style.configure("Header.TFrame", background="#1f2a44")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("TLabel", background="#f4f6fb", foreground="#24324a")
        style.configure("Header.TLabel", background="#1f2a44", foreground="#ffffff")
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 20, "bold"), background="#1f2a44", foreground="#ffffff")
        style.configure("Subtitle.TLabel", font=("Microsoft YaHei UI", 10), background="#1f2a44", foreground="#d7e1f2")
        style.configure("Accent.TButton", font=("Microsoft YaHei UI", 10, "bold"), padding=(14, 10))
        style.map("Accent.TButton", background=[("active", "#375a9e"), ("!disabled", "#2f5bea")], foreground=[("!disabled", "#ffffff")])
        style.configure("Ghost.TButton", font=("Microsoft YaHei UI", 10), padding=(12, 10))
        style.map("Ghost.TButton", background=[("active", "#e8eef9"), ("!disabled", "#eef3fb")], foreground=[("!disabled", "#24324a")])
        style.configure("TNotebook", background="#f4f6fb", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 8), font=("Microsoft YaHei UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", "#ffffff"), ("!selected", "#dfe7f5")])
        style.configure("Status.TLabel", background="#eaf0fb", foreground="#41506b", padding=(10, 6))

    def create_widgets(self):
        header = tk.Frame(self.root, bg="#1f2a44", height=110)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        header_left = tk.Frame(header, bg="#1f2a44")
        header_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=24, pady=18)

        tk.Label(
            header_left,
            text="AI 笔记助手",
            font=("Microsoft YaHei UI", 22, "bold"),
            bg="#1f2a44",
            fg="#ffffff"
        ).pack(anchor="w")
        tk.Label(
            header_left,
            text="上传文件，提取文本，总结内容，生成文档，也可以直接跳转到网页端。",
            font=("Microsoft YaHei UI", 10),
            bg="#1f2a44",
            fg="#d7e1f2"
        ).pack(anchor="w", pady=(8, 0))

        header_right = tk.Frame(header, bg="#1f2a44")
        header_right.pack(side=tk.RIGHT, padx=20, pady=26)
        ttk.Button(header_right, text="打开网页端", style="Ghost.TButton", command=self.open_web_portal).pack(side=tk.RIGHT, padx=6)
        ttk.Button(header_right, text="检查后端连接", style="Ghost.TButton", command=self.check_backend).pack(side=tk.RIGHT, padx=6)

        main = tk.Frame(self.root, bg="#f4f6fb")
        main.pack(fill=tk.BOTH, expand=True, padx=18, pady=16)

        control_card = self._create_card(main)
        control_card.pack(fill=tk.X, pady=(0, 14))

        self._build_control_section(control_card)

        content_card = self._create_card(main)
        content_card.pack(fill=tk.BOTH, expand=True)

        self._build_content_section(content_card)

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

    def _build_content_section(self, parent):
        self.tab_control = ttk.Notebook(parent)
        self.tab_control.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        self.text_tab = tk.Frame(self.tab_control, bg="#ffffff")
        self.summary_tab = tk.Frame(self.tab_control, bg="#ffffff")

        self.tab_control.add(self.text_tab, text="提取文本")
        self.tab_control.add(self.summary_tab, text="AI 总结")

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

    def set_status(self, text):
        self.status_var.set(text)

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

        self.set_status("正在上传并提取文本...")
        self.save_file_button.config(state=tk.DISABLED)
        self.summary_data = None

        try:
            with open(self.file_path, "rb") as f:
                files = {"file": (os.path.basename(self.file_path), f)}
                response = requests.post(f"{self.api_base}/upload", files=files)
                if response.status_code >= 400:
                    try:
                        detail = response.json().get("detail", response.text)
                    except ValueError:
                        detail = response.text
                    raise requests.exceptions.RequestException(f"上传失败: {detail}")
                upload_data = response.json()

            text = upload_data.get("text", "")
            self.text_preview.delete("1.0", tk.END)
            self.text_preview.insert(tk.END, text or "未提取到文本内容。")
            self.tab_control.select(self.text_tab)

            self.set_status("正在生成 AI 总结...")
            summary_response = requests.post(f"{self.api_base}/summarize", json={"text": text})
            if summary_response.status_code >= 400:
                try:
                    detail = summary_response.json().get("detail", summary_response.text)
                except ValueError:
                    detail = summary_response.text
                raise requests.exceptions.RequestException(f"总结失败: {detail}")
            self.summary_data = summary_response.json()

            summary_text = self.format_summary(self.summary_data)
            self.summary_preview.delete("1.0", tk.END)
            self.summary_preview.insert(tk.END, summary_text)
            self.tab_control.select(self.summary_tab)

            self.save_file_button.config(state=tk.NORMAL)
            self.set_status("处理完成，可以预览内容或保存文档。")
            messagebox.showinfo("成功", "AI 总结完成，请点击“保存生成文档”以下载 Word 文件。")

        except requests.exceptions.RequestException as exc:
            messagebox.showerror("错误", f"处理失败: {exc}")
            self.set_status("处理失败。请查看错误详情后重试。")
        except Exception as exc:
            messagebox.showerror("错误", f"未知错误: {exc}")
            self.set_status("处理失败。")

    def format_summary(self, summary_data):
        if isinstance(summary_data, dict):
            lines = []
            for key, value in summary_data.items():
                lines.append(f"{key}: {value}")
            return "\n".join(lines)
        return str(summary_data)

    def preview_results(self):
        has_text = self.text_preview.get("1.0", tk.END).strip()
        has_summary = self.summary_preview.get("1.0", tk.END).strip()
        if not has_text and not has_summary:
            messagebox.showinfo("提示", "当前没有可预览的内容，请先上传并处理文件。")
            return
        self.tab_control.select(self.text_tab)
        self.set_status("正在预览处理结果。")
        messagebox.showinfo("预览", "请查看“提取文本”和“AI 总结”标签页中的内容。")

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


if __name__ == "__main__":
    root = tk.Tk()
    app = AINoteAssistant(root)
    root.mainloop()
