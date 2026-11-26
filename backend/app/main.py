import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.database import engine, Base, migrate_schema
from app.routers import upload, notes, config, knowledge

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
migrate_schema()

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
app.include_router(knowledge.router, prefix="/api", tags=["知识库与问答"])


@app.get("/api/health", tags=["系统"])
async def health():
    """健康检查（供客户端探测后端是否在线）"""
    return {"status": "ok"}


# ── Web 前端 ────────────────────────────────────────────
# 项目根目录下的 web/ 由 FastAPI 直接托管，访问 http://localhost:8000 即可使用
WEB_DIR = Path(__file__).resolve().parents[2] / "web"
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
else:
    logger.warning("Web 前端目录不存在，仅提供 API 服务: %s", WEB_DIR)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
