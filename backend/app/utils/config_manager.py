"""AI 提供商配置管理器 —— 持久化到 configs.json，支持多模型切换"""

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# configs.json 位于 backend/ 目录下
_CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs.json"


def _mask_key(key: str) -> str:
    """脱敏 API Key：仅显示前 3 位和后 4 位"""
    if len(key) <= 7:
        return "*" * len(key)
    return key[:3] + "*" * (len(key) - 7) + key[-4:]


class ConfigManager:
    """AI 提供商配置的单例管理器"""

    def __init__(self, config_path: Optional[Path] = None):
        self._config_path = config_path or _CONFIG_PATH
        self._lock = threading.Lock()
        self._ensure_config()

    # ── 公有读接口 ──────────────────────────────────────

    def list_providers(self, mask: bool = True) -> list[dict]:
        """列出所有提供商，可选择脱敏"""
        data = self._load()
        providers = data.get("providers", [])
        if mask:
            return [
                {**p, "api_key": _mask_key(p.get("api_key", ""))}
                for p in providers
            ]
        return providers

    def get_provider(self, provider_id: str, mask: bool = False) -> Optional[dict]:
        """获取单个提供商"""
        for p in self._load().get("providers", []):
            if p["id"] == provider_id:
                if mask:
                    return {**p, "api_key": _mask_key(p.get("api_key", ""))}
                return p
        return None

    def get_active_provider_id(self) -> Optional[str]:
        return self._load().get("active_provider_id")

    def get_active_provider(self, mask: bool = False) -> Optional[dict]:
        """获取当前活跃的提供商（若活跃 ID 不存在则自动回退）"""
        data = self._load()
        active_id = data.get("active_provider_id")
        providers = data.get("providers", [])

        # 如果活跃 ID 存在且有效
        for p in providers:
            if p["id"] == active_id:
                if mask:
                    return {**p, "api_key": _mask_key(p.get("api_key", ""))}
                return p

        # 自动回退到第一个
        if providers:
            p = providers[0]
            self.set_active_provider(p["id"])
            if mask:
                return {**p, "api_key": _mask_key(p.get("api_key", ""))}
            return p

        return None

    def status(self) -> dict:
        """返回配置统计信息"""
        data = self._load()
        providers = data.get("providers", [])
        active = self.get_active_provider()
        return {
            "providers_count": len(providers),
            "active_provider_id": data.get("active_provider_id"),
            "active_provider_name": active["name"] if active else None,
        }

    # ── 写接口 ──────────────────────────────────────────

    def add_provider(self, name: str, api_key: str, base_url: str, model: str) -> dict:
        """添加新提供商，返回不含脱敏的完整记录"""
        now = datetime.now(timezone.utc).isoformat()
        provider = {
            "id": uuid.uuid4().hex[:8],
            "name": name.strip(),
            "api_key": api_key.strip(),
            "base_url": base_url.strip(),
            "model": model.strip(),
            "created_at": now,
            "updated_at": now,
        }
        data = self._load()
        data["providers"].append(provider)

        # 如果是第一个提供商，自动设为活跃
        if len(data["providers"]) == 1:
            data["active_provider_id"] = provider["id"]

        self._save(data)
        return {**provider, "api_key": _mask_key(provider["api_key"])}

    def update_provider(
        self,
        provider_id: str,
        name: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Optional[dict]:
        """更新提供商，返回更新后的记录（脱敏）"""
        data = self._load()
        for p in data["providers"]:
            if p["id"] == provider_id:
                if name is not None:
                    p["name"] = name.strip()
                if api_key is not None and api_key.strip():
                    p["api_key"] = api_key.strip()
                if base_url is not None:
                    p["base_url"] = base_url.strip()
                if model is not None:
                    p["model"] = model.strip()
                p["updated_at"] = datetime.now(timezone.utc).isoformat()
                self._save(data)
                return {**p, "api_key": _mask_key(p["api_key"])}
        return None

    def delete_provider(self, provider_id: str) -> bool:
        """删除提供商。返回是否成功。"""
        data = self._load()
        before = len(data["providers"])
        data["providers"] = [p for p in data["providers"] if p["id"] != provider_id]

        if len(data["providers"]) == before:
            return False  # 未找到

        # 如果删除的是活跃提供商，回退到第一个
        if data.get("active_provider_id") == provider_id:
            data["active_provider_id"] = (
                data["providers"][0]["id"] if data["providers"] else None
            )

        self._save(data)
        return True

    def set_active_provider(self, provider_id: str) -> bool:
        """设置活跃提供商"""
        if self.get_provider(provider_id, mask=False) is None:
            return False
        data = self._load()
        data["active_provider_id"] = provider_id
        self._save(data)
        return True

    def invalidate_client_cache(self, provider_id: str) -> None:
        """钩子：当提供商被修改/删除时，由外部调用以清理缓存。
        具体实现由 AISummarizer 处理，这里仅提供接口一致性。"""
        pass

    # ── 内部 ────────────────────────────────────────────

    def _ensure_config(self):
        """确保 configs.json 存在。首次运行时从 .env 自动迁移。"""
        if self._config_path.exists():
            return

        # 尝试从 .env 迁移
        env_path = self._config_path.parent / ".env"
        if env_path.exists():
            load_dotenv(env_path)
            api_key = os.getenv("DEEPSEEK_API_KEY")
            if api_key:
                logger.info("首次启动：从 .env 自动迁移 AI 配置")
                now = datetime.now(timezone.utc).isoformat()
                default = {
                    "providers": [
                        {
                            "id": "default",
                            "name": "DeepSeek",
                            "api_key": api_key,
                            "base_url": os.getenv(
                                "DEEPSEEK_BASE_URL", "https://api.deepseek.com"
                            ),
                            "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
                            "created_at": now,
                            "updated_at": now,
                        }
                    ],
                    "active_provider_id": "default",
                }
                self._save(default)
                return

        # 全新启动：空配置
        logger.info("全新启动：生成空 AI 配置")
        self._save({"providers": [], "active_provider_id": None})

    def _load(self) -> dict[str, Any]:
        with self._lock:
            try:
                with open(self._config_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                return {"providers": [], "active_provider_id": None}

    def _save(self, data: dict) -> None:
        with self._lock:
            with open(self._config_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)


# ── 模块级单例 ──────────────────────────────────────────

_config_manager: Optional[ConfigManager] = None


def get_config_manager() -> ConfigManager:
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager
