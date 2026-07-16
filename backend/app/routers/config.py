"""AI 提供商配置 REST API"""

from fastapi import APIRouter, HTTPException

from app.schemas import (
    ProviderCreate,
    ProviderUpdate,
    ProviderResponse,
    ConfigStatus,
)
from app.utils.config_manager import get_config_manager

router = APIRouter()


def _require_provider(provider_id: str):
    """获取提供商，不存在则抛 404"""
    mgr = get_config_manager()
    provider = mgr.get_provider(provider_id, mask=True)
    if provider is None:
        raise HTTPException(status_code=404, detail=f"AI 提供商 '{provider_id}' 未找到")
    return provider


@router.get("/providers", response_model=list[ProviderResponse], tags=["AI 配置"])
def list_providers():
    """列出所有 AI 提供商（API Key 脱敏）"""
    return get_config_manager().list_providers(mask=True)


@router.get("/providers/{provider_id}", response_model=ProviderResponse, tags=["AI 配置"])
def get_provider(provider_id: str):
    """获取单个 AI 提供商"""
    return _require_provider(provider_id)


@router.post("/providers", response_model=ProviderResponse, status_code=201, tags=["AI 配置"])
def create_provider(body: ProviderCreate):
    """添加 AI 提供商"""
    return get_config_manager().add_provider(
        name=body.name,
        api_key=body.api_key,
        base_url=body.base_url,
        model=body.model,
    )


@router.put("/providers/{provider_id}", response_model=ProviderResponse, tags=["AI 配置"])
def update_provider(provider_id: str, body: ProviderUpdate):
    """更新 AI 提供商（字段可选，api_key 留空则保留原值）"""
    _require_provider(provider_id)
    result = get_config_manager().update_provider(
        provider_id=provider_id,
        name=body.name,
        api_key=body.api_key,
        base_url=body.base_url,
        model=body.model,
    )
    if result is None:
        raise HTTPException(status_code=404, detail=f"AI 提供商 '{provider_id}' 未找到")
    return result


@router.delete("/providers/{provider_id}", tags=["AI 配置"])
def delete_provider(provider_id: str):
    """删除 AI 提供商"""
    _require_provider(provider_id)
    ok = get_config_manager().delete_provider(provider_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"AI 提供商 '{provider_id}' 未找到")
    return {"message": "AI 提供商已删除"}


@router.put("/providers/{provider_id}/activate", tags=["AI 配置"])
def activate_provider(provider_id: str):
    """设为当前使用的 AI 提供商"""
    _require_provider(provider_id)
    ok = get_config_manager().set_active_provider(provider_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"AI 提供商 '{provider_id}' 未找到")
    return {"active_provider_id": provider_id}


@router.get("/config/status", response_model=ConfigStatus, tags=["AI 配置"])
def config_status():
    """获取 AI 配置概览"""
    return get_config_manager().status()
