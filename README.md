# AI 笔记助手

完整的 AI 笔记助手项目，包括后端 API 和桌面客户端。

## 项目结构

```
AI笔记助手/
├── backend/          # FastAPI 后端
│   ├── app/
│   │   ├── main.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── crud.py
│   │   ├── database.py
│   │   ├── routers/
│   │   │   ├── upload.py
│   │   │   └── notes.py
│   │   └── utils/
│   │       ├── file_extractor.py
│   │       ├── ai_summarizer.py
│   │       └── word_generator.py
│   ├── requirements.txt
│   └── README.md
├── desktop/          # Tkinter 桌面客户端
│   ├── main.py
│   └── requirements.txt
└── README.md
```

## 运行步骤

1. 安装后端依赖：
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. 设置 OpenAI API 密钥（在 backend/.env 中）

3. 启动后端：
   ```bash
   python -m app.main
   ```

4. 安装桌面客户端依赖：
   ```bash
   cd ../desktop
   pip install -r requirements.txt
   ```

5. 运行桌面客户端：
   ```bash
   python main.py
   ```

## 功能

- 上传文件（PPTX/PDF/DOCX/TXT）
- 自动文本提取
- AI 总结（使用 千问）
- 生成带颜色 Word 文档
- 笔记 CRUD 管理