# AI 笔记助手

完整的 AI 笔记助手项目，包括后端 API、Web 前端和桌面客户端。

## 项目结构

```
AI笔记助手/
├── backend/          # FastAPI 后端（同时托管 Web 前端）
│   ├── run.py        # 启动入口（自动切换 venv）
│   ├── .env          # API 密钥配置（需自行创建）
│   ├── requirements.txt
│   ├── tests/        # 集成测试
│   └── app/
│       ├── main.py
│       ├── models.py
│       ├── schemas.py
│       ├── crud.py
│       ├── database.py
│       ├── routers/
│       │   ├── upload.py
│       │   ├── notes.py
│       │   └── config.py
│       └── utils/
│           ├── file_extractor.py   # 多格式文本提取
│           ├── ai_summarizer.py    # AI 总结（多提供商可切换）
│           ├── config_manager.py   # AI 提供商配置管理
│           └── word_generator.py   # 彩色 Word 文档生成
├── web/              # Web 前端（原生 HTML/CSS/JS，无构建依赖）
│   ├── index.html
│   ├── css/
│   └── js/
├── desktop/          # Tkinter 桌面客户端
│   ├── main.py
│   └── requirements.txt
└── README.md
```

## 功能

- **Web 端**：启动后端后访问 `http://localhost:8000` 即可使用
  - 笔记列表（搜索、按更新时间倒序）、笔记编辑（自动保存）
  - 上传文档（支持拖拽）→ 提取文本 → AI 总结 → 保存为笔记
  - AI 重新总结（可取消）、总结 Markdown 渲染（含公式与代码高亮）
  - AI 提供商管理（添加 / 编辑 / 删除 / 切换）
  - 导出彩色 Word 文档
- 上传文件（PPTX / PDF / DOCX / DOC / TXT / 图片）
- 自动文本提取（含 PDF 图片 OCR）
- AI 总结（多提供商动态切换，长文本自动分块）
- 学科知识库（原文件与提取文本持久保存，可持续补充资料）
- 基于知识库检索的 Agent 问答（回答标注参考文件）
- 页码级来源引用（可从桌面端打开 PDF 对应页面）
- 持久化多轮会话与历史记录
- 文件解析/索引状态、失败提示与重新索引
- ZIP 数据备份与恢复（可选是否包含模型 API Key）
- 生成彩色 Word 文档（含公式渲染）
- 笔记 CRUD 管理
- 桌面学习首页（最近课程、最近提问、资料/笔记/容量统计）
- 桌面全局搜索、亮色/深色/跟随系统主题与耗时任务进度提示
- 问答与 PDF 阅读器并排显示，点击引用可直接预览对应页
- 以课程为中心的桌面结构：首页、我的课程、AI 问答、笔记、学习计划、设置
- 课程三栏工作区：资料来源、学习工具（预览/摘要/笔记/测验/导图）、课程 AI 助手
- 可勾选本次问答使用的课程资料，Agent 仅检索所选文件

## 环境要求

- Python 3.10+
- [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki)（可选，用于图片文字识别）
- Microsoft Word（可选，用于旧版 `.doc` 文件）

## 快速开始

### 1. 获取 DeepSeek API Key

前往 [platform.deepseek.com](https://platform.deepseek.com) 注册并获取 API Key。

### 2. 配置环境变量

在 `backend/` 目录下创建 `.env` 文件：

```
DEEPSEEK_API_KEY=你的密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

### 3. 安装后端依赖

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate    # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
```

### 4. 启动后端

```bash
python run.py
```

服务启动在 `http://localhost:8000`：

- **Web 端**：直接访问 [http://localhost:8000](http://localhost:8000)
- API 文档：`http://localhost:8000/docs`

### 5. 启动桌面客户端

```bash
cd desktop
pip install -r requirements.txt
python main.py
```

## 可选配置

| 功能 | 说明 |
|------|------|
| 图片 OCR | 支持本机 Tesseract 或 Windows 内置 OCR。中文识别需要对应语言包 |
| 旧版 .doc | 本机需安装 Microsoft Word（客户端通过 COM 调用） |
| 自定义模型 | 修改 `.env` 中的 `DEEPSEEK_MODEL` 可切换模型 |

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/` | Web 前端页面 |
| `GET` | `/api/health` | 健康检查 |
| `POST` | `/api/upload` | 上传文件，返回提取的文本 |
| `POST` | `/api/summarize` | AI 总结文本 |
| `POST` | `/api/summarize-document` | 使用上传文件的分页结果生成带来源的笔记 |
| `POST` | `/api/generate-docx` | 生成 Word 文档并下载 |
| `GET/POST/PUT/DELETE` | `/api/notes` | 笔记 CRUD |
| `GET/POST/PUT/DELETE` | `/api/providers` | AI 提供商管理 |
| `GET/POST/DELETE` | `/api/knowledge-bases` | 学科知识库管理 |
| `POST` | `/api/knowledge-bases/{id}/documents` | 向知识库添加并持久化文件 |
| `POST` | `/api/knowledge-bases/{id}/summarize` | 根据所选课程资料生成带来源的笔记摘要 |
| `DELETE` | `/api/knowledge-documents/{id}` | 移除知识文件 |
| `POST` | `/api/questions` | 向 Agent 提问，可指定知识库 |
| `GET/POST/DELETE` | `/api/conversations` | 多轮问答会话管理 |
| `POST` | `/api/knowledge-documents/{id}/retry` | 重新解析并索引知识文件 |
| `GET` | `/api/knowledge-documents/{id}/file` | 打开引用原文件 |
| `GET` | `/api/knowledge-documents/{id}/content` | 获取课程资料的已提取正文 |
| `GET` | `/api/knowledge-documents/{id}/pages/{page}/preview` | 预览 PDF 指定页面 |
| `GET` | `/api/dashboard` | 获取桌面首页概览数据 |
| `GET` | `/api/search?q=关键词` | 搜索笔记、课程、资料与问答 |
| `GET/POST` | `/api/backup`、`/api/restore` | 导出或恢复学习数据 |

知识库原文件保存在 `uploads/knowledge/`，提取文本和文件信息保存在 SQLite 中。删除知识库时会同步删除其文件。桌面端的“学科知识库”和“向 Agent 提问”标签页可直接使用这些功能。

桌面端进入「我的课程」中的一门课程后，勾选资料，在「摘要与笔记」生成并编辑草稿。切换课程时，当前会话会保留各课程的草稿。「保存到笔记」和「导出 Word」都使用编辑器中的正文。笔记里的 `[S1]` 等编号可对照「引用来源」查看文件名、PDF 页码或 PPTX 幻灯片编号，双击来源可查看原文片段。AI 补充建议有独立小节。

桌面端「选择 → 处理」本地文件和网页端「上传文档总结」也会保存来源。Word 导出按 A4 排版，支持标题、多级列表、可编辑表格和常见 LaTeX 公式。正文的来源编号可跳转到文末来源清单。已有笔记如需补回原文表格和来源，请从原课件重新生成。

课程摘要首次使用旧版 PDF 或 PPTX 索引时，会尝试从原文件重新提取。PPTX 会提取原生表格，截图和 PDF 扫描页会在本机执行 OCR。Windows 上没有可用的 Tesseract 时，会尝试使用系统内置 OCR。识别失败时，界面会显示提取提醒。配置好 OCR 后，可在「我的课程 → 库内文件」选中文件并点击「重新索引」。

课程工作区还支持测验、导图和 AI 对话。AI 回答中的来源会显示文件名、PDF 页码与原文片段，单击来源可在右侧 PDF 阅读器跳转到对应页，双击可打开原文件。支持 `Ctrl+K` 全局搜索、`Ctrl+N` 新建笔记、`Ctrl+Enter` 发送问题和 `F5` 刷新。备份默认不包含 API Key，导出时可显式选择包含。含密钥的备份必须妥善保管。
