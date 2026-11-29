"""pytest fixtures —— 启动/关闭测试服务器"""

import os
import sys
import threading
import time
import pytest
import requests

# 确保 backend 包可导入
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(autouse=True)
def isolated_oxr(monkeypatch):
    """普通测试使用本地提取器，避免向开发者配置的真实服务发送测试文件。"""
    monkeypatch.setenv("AI_NOTE_OXR_BASE_URL", "")
    for field in ("AI_NOTE_OXR_API_KEY", "AI_NOTE_OXR_BASIC_USERNAME", "AI_NOTE_OXR_BASIC_PASSWORD"):
        monkeypatch.delenv(field, raising=False)


def _start_server():
    import uvicorn
    from app.main import app as fastapi_app
    uvicorn.run(fastapi_app, host="127.0.0.1", port=8765, log_level="error")


@pytest.fixture(scope="session")
def server():
    """启动测试服务器（session 级别，整个测试会话共享）"""
    thread = threading.Thread(target=_start_server, daemon=True)
    thread.start()
    # 等待服务器就绪
    base = "http://127.0.0.1:8765"
    for _ in range(30):
        try:
            requests.get(base, timeout=1)
            break
        except Exception:
            time.sleep(0.3)
    else:
        raise RuntimeError("测试服务器启动超时")

    yield base


@pytest.fixture
def api(server):
    """返回 API 前缀"""
    return f"{server}/api"


@pytest.fixture
def sample_txt(tmp_path):
    """创建示例文本文件"""
    path = tmp_path / "test_sample.txt"
    path.write_text(
        "这是一段测试文本。" * 100,
        encoding="utf-8",
    )
    return str(path)
