# AI 笔记助手后端

基于 FastAPI 的后端服务，支持文件上传、文本提取、AI 总结和 Word 文档生成。

## 功能特性

- 文件上传：支持 PPTX、PDF、DOCX、DOC、TXT 及图片文件
- 文本提取：自动解析文件内容（PDF 支持 OCR）
- AI 总结：使用 DeepSeek 生成结构化知识点总结
- Word 生成：生成带颜色标记和公式渲染的 Word 文档
- 笔记管理：CRUD 操作

## 安装依赖

```bash
pip install -r requirements.txt
```

## 配置环境变量

在 `backend/` 目录下创建 `.env` 文件：

```
DEEPSEEK_API_KEY=你的密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

> 密钥获取：前往 [platform.deepseek.com](https://platform.deepseek.com) 注册。

## 启动服务

```bash
# 方式一：使用启动脚本（自动切换 venv）
python run.py

# 方式二：直接启动
python -m app.main

# 方式三：开发模式（热重载）
uvicorn app.main:app --reload
```

启动后访问 `http://localhost:8000` 使用 Web 前端（由本服务直接托管，源码位于项目根目录 `web/`）。

## API 文档

启动后访问 `http://localhost:8000/docs` 查看 Swagger UI。

## 集成测试

```bash
python -m pytest tests -v
```

## 项目结构

```
backend/
├── run.py                  # 启动入口
├── .env                    # API 配置（不纳入版本控制）
├── requirements.txt
└── app/
    ├── main.py             # FastAPI 应用入口
    ├── models.py           # 数据库模型
    ├── schemas.py          # Pydantic 模型
    ├── crud.py             # CRUD 操作
    ├── database.py         # 数据库配置
    ├── routers/
    │   ├── upload.py       # 上传 / 总结 / 生成文档
    │   └── notes.py        # 笔记管理
    └── utils/
        ├── file_extractor.py   # 多格式文本提取
        ├── ai_summarizer.py    # AI 总结（DeepSeek API）
        └── word_generator.py   # 彩色 Word 文档生成
```
