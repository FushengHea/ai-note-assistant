# AI 笔记助手后端

基于 FastAPI 的 AI 笔记助手后端项目，支持文件上传、文本提取、AI 总结和 Word 文档生成。

## 功能特性

- 文件上传：支持 PPTX、PDF、DOCX、TXT 文件
- 文本提取：自动解析文件内容
- AI 总结：使用 OpenAI 生成知识点总结
- Word 生成：生成带颜色的 Word 文档
- 笔记管理：CRUD 操作

## 安装依赖

```bash
pip install -r requirements.txt
```

## 设置环境变量

创建 `.env` 文件并设置 OpenAI API 密钥：

```
OPENAI_API_KEY=your_api_key_here
```

## 运行应用

```bash
python -m app.main
```

或

```bash
uvicorn app.main:app --reload
```

## API 文档

启动后访问 `http://localhost:8000/docs` 查看 Swagger UI。

## 项目结构

```
backend/
├── app/
│   ├── main.py          # 应用入口
│   ├── models.py        # 数据库模型
│   ├── schemas.py       # Pydantic 模型
│   ├── crud.py          # CRUD 操作
│   ├── database.py      # 数据库配置
│   ├── routers/
│   │   ├── upload.py    # 上传和处理路由
│   │   └── notes.py     # 笔记管理路由
│   └── utils/
│       ├── file_extractor.py  # 文件文本提取
│       ├── ai_summarizer.py   # AI 总结
│       └── word_generator.py  # Word 文档生成
├── requirements.txt
└── README.md
```