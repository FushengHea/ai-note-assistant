# AI 笔记助手

完整的 AI 笔记助手项目，包括后端 API 和桌面客户端。

## 项目结构

```
AI笔记助手/
├── backend/          # FastAPI 后端
│   ├── run.py        # 启动入口（自动切换 venv）
│   ├── .env          # API 密钥配置（需自行创建）
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── models.py
│       ├── schemas.py
│       ├── crud.py
│       ├── database.py
│       ├── routers/
│       │   ├── upload.py
│       │   └── notes.py
│       └── utils/
│           ├── file_extractor.py   # 多格式文本提取
│           ├── ai_summarizer.py    # AI 总结（DeepSeek）
│           └── word_generator.py   # 彩色 Word 文档生成
├── desktop/          # Tkinter 桌面客户端
│   ├── main.py
│   └── requirements.txt
└── README.md
```

## 功能

- 上传文件（PPTX / PDF / DOCX / DOC / TXT / 图片）
- 自动文本提取（含 PDF 图片 OCR）
- AI 总结（DeepSeek，生成摘要、知识点、重点、易错点）
- 生成彩色 Word 文档（含公式渲染）
- 笔记 CRUD 管理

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

服务启动在 `http://localhost:8000`，API 文档在 `http://localhost:8000/docs`。

### 5. 启动桌面客户端

```bash
cd desktop
pip install -r requirements.txt
python main.py
```

## 可选配置

| 功能 | 说明 |
|------|------|
| 图片 OCR | 安装 [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki)，并下载中文语言包 |
| 旧版 .doc | 本机需安装 Microsoft Word（客户端通过 COM 调用） |
| 自定义模型 | 修改 `.env` 中的 `DEEPSEEK_MODEL` 可切换模型 |

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/upload` | 上传文件，返回提取的文本 |
| `POST` | `/api/summarize` | AI 总结文本 |
| `POST` | `/api/generate-docx` | 生成 Word 文档并下载 |
| `GET/POST/PUT/DELETE` | `/api/notes` | 笔记 CRUD |
