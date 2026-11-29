# AI 笔记助手

AI 笔记助手提供后端 API、Web 前端和桌面客户端。上传学习资料后，可生成带来源的笔记，也可将资料加入课程知识库。文档提取支持可选的 SoMark OXR 接入。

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
│           ├── document_parser.py # 路由到 OXR 或本地提取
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
  - 导出彩色 Word 文档，下载带来源的 Markdown 笔记
- 上传文件（PPTX / PDF / DOCX / DOC / TXT / 图片）
- 自动文本提取（PDF、PNG、JPG、JPEG 可接入 OXR，也支持本地提取与 OCR）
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

首次配置可在 `backend/` 目录创建 `.env` 文件。已有提供商配置时，通过界面的「管理 AI 配置」调整模型。

```
DEEPSEEK_API_KEY=你的密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

### 3. 安装后端依赖

在项目根目录执行以下 PowerShell 命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

### 4. 启动后端

```powershell
Set-Location backend
..\.venv\Scripts\python.exe run.py
```

服务启动在 `http://localhost:8000`：

- **Web 端**：直接访问 [http://localhost:8000](http://localhost:8000)
- API 文档：`http://localhost:8000/docs`

### 5. 启动桌面客户端

在另一个 PowerShell 窗口，从项目根目录执行。

```powershell
Set-Location desktop
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\.venv\Scripts\python.exe main.py
```

## 可选配置

### 接入 SoMark OXR

使用已运行的本机或组内 OXR 解析 API。地址填到 `/v1`，后端会追加 `/parse/sync`。下例假定笔记助手继续使用 `8000`，OXR 解析 API 使用 `8001`。如果 OXR 解析 API 已使用 `8000`，可把笔记助手改为 `8002`，并让桌面端连接相应地址。

将长期配置写入 `backend/oxr.env`。该文件由 Git 忽略。

```dotenv
AI_NOTE_OXR_BASE_URL=http://127.0.0.1:8001/v1
```

如果组内网关需要 HTTP Basic 认证，同时设置 `AI_NOTE_OXR_BASIC_USERNAME` 和 `AI_NOTE_OXR_BASIC_PASSWORD`。解析 API 需要表单密钥时设置 `AI_NOTE_OXR_API_KEY`，省略时使用 `dummy`。配置后重启后端。

启动终端中一旦设置 `AI_NOTE_OXR_BASE_URL`，本次进程的 OXR 地址和认证均取自环境变量。在同一终端补充该地址对应的凭据。运行 `Remove-Item Env:AI_NOTE_OXR_BASE_URL -ErrorAction SilentlyContinue` 并重启后端可恢复配置文件。要改用本地提取，将配置文件中的地址留空。

如果需要把笔记助手改到 `8002`，从项目根目录执行以下命令，保持后端工作目录与快速开始一致。

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8002
```

桌面端也连接 `8002` 时，在启动 `desktop/main.py` 的终端设置以下变量。

```powershell
$env:AI_NOTE_API_BASE = 'http://127.0.0.1:8002/api'
$env:AI_NOTE_WEB_URL = 'http://127.0.0.1:8002'
```

在 Web 端上传小型 PDF，提取预览显示 **SoMark OXR** 即表示本次上传走了 OXR。核对正文和原页内容后，点击总结并保存。已保存笔记的「AI 总结」页支持下载 Markdown。

- 配置 OXR 后，PDF、PNG、JPG、JPEG 的普通上传、课程入库和重新索引都使用 OXR。PPTX、Word、TXT 及其他支持的图片格式使用本地提取器。未配置 OXR 地址时，所有格式均使用本地提取。
- OXR 同时返回 Markdown 和逐页 JSON。后端使用逐页结果生成来源引用，并将页码转换为从 1 开始。分页数据缺失时，界面会提示引用改用全文片段。切换解析器后，可在课程资料列表中对已有文件执行「重新索引」。
- 普通上传遇到 OXR 服务错误时返回 HTTP 502。根据提示核对 API 地址、网关凭据或超时。提取成功后若笔记生成失败，请检查 AI 提供商配置。

### 其他配置

| 功能 | 说明 |
|------|------|
| 图片 OCR | 支持本机 Tesseract 或 Windows 内置 OCR。中文识别需要对应语言包 |
| 旧版 .doc | 本机需安装 Microsoft Word（客户端通过 COM 调用） |
| 自定义模型 | 在「管理 AI 配置」中编辑模型。首次配置也可通过 `backend/.env` 设置 |

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/` | Web 前端页面 |
| `GET` | `/api/health` | 健康检查 |
| `POST` | `/api/upload` | 上传文件，返回正文、分页、表格、提取提示与 `parser`（`local` 或 `oxr`） |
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

课程摘要首次使用旧版 PDF 或 PPTX 索引时，会尝试从原文件重新提取。PPTX 会提取原生表格。使用本地提取时，截图和 PDF 扫描页会尝试执行 OCR。Windows 上没有可用的 Tesseract 时，会尝试使用系统内置 OCR。识别失败时，界面会显示提取提醒。设置好解析器后，可在「我的课程 → 库内文件」对资料执行「重新索引」。

在课程工作区点击资料可预览正文，勾选项用于指定摘要或问答的范围。使用「删除当前资料」会在确认后移除正在查看的课程文件副本及其索引。

课程工作区还支持测验、导图和 AI 对话。AI 回答中的来源会显示文件名、PDF 页码与原文片段，单击来源可在右侧 PDF 阅读器跳转到对应页，双击可打开原文件。支持 `Ctrl+K` 全局搜索、`Ctrl+N` 新建笔记、`Ctrl+Enter` 发送问题和 `F5` 刷新。备份默认不包含 API Key，导出时可显式选择包含。含密钥的备份必须妥善保管。
