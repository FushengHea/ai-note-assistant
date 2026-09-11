import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import engine, Base
from app.routers import upload, notes, config

# ── 日志配置 ────────────────────────────────────────────

LOG_LEVEL = logging.DEBUG if os.getenv("AI_NOTE_DEBUG") else logging.INFO
log_path = Path(__file__).parent / "app.log"

logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(log_path, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)
logger.info("AI 笔记助手启动 — 日志级别: %s", "DEBUG" if LOG_LEVEL == logging.DEBUG else "INFO")

# ── 应用初始化 ──────────────────────────────────────────

# 启动时自动建表
Base.metadata.create_all(bind=engine)

app = FastAPI(title="AI 笔记助手", description="AI 笔记助手后端 API", version="1.0.0")

# CORS 中间件，允许前端访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 在生产环境中应该指定具体的域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(upload.router, prefix="/api", tags=["文件上传"])
app.include_router(notes.router, prefix="/api", tags=["笔记管理"])
app.include_router(config.router, prefix="/api", tags=["AI 配置"])

@app.get("/")
async def root():
    return {"message": "AI 笔记助手后端 API"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)