"""AI 提供商配置 REST API"""

import asyncio

from fastapi import APIRouter, HTTPException
from openai import OpenAI

from app.schemas import (
    ProviderCreate,
    ProviderUpdate,
    ProviderResponse,
    ProviderTestRequest,
    ProviderTestResponse,
    ConfigStatus,
)
from app.utils.config_manager import get_config_manager

router = APIRouter()


def _test_provider_connection(api_key: str, base_url: str, model: str) -> None:
    client = OpenAI(api_key=api_key, base_url=base_url.rstrip("/"), timeout=25)
    client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "只回复 OK"}],
        max_tokens=8,
        temperature=0,
    )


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


@router.post(
    "/providers/test",
    response_model=ProviderTestResponse,
    tags=["AI 配置"],
)
async def test_provider(body: ProviderTestRequest):
    """使用表单内容测试连接，不保存 API Key。"""
    api_key = (body.api_key or "").strip()
    if not api_key and body.provider_id:
        provider = get_config_manager().get_provider(body.provider_id, mask=False)
        if provider:
            api_key = provider.get("api_key", "")
    if not api_key:
        raise HTTPException(status_code=400, detail="请输入 API Key 后再测试")
    try:
        await asyncio.to_thread(
            _test_provider_connection, api_key, body.base_url.strip(), body.model.strip()
        )
    except Exception as exc:
        message = str(exc)
        if "401" in message or "api key" in message.lower() or "authentication" in message.lower():
            detail = "鉴权失败：API Key 无效，或 Key 与服务地域/Base URL 不匹配"
        elif "model" in message.lower() and ("not" in message.lower() or "invalid" in message.lower()):
            detail = f"模型不可用：请检查模型名称“{body.model}”"
        else:
            detail = f"连接失败：{message[:500]}"
        raise HTTPException(status_code=400, detail=detail) from exc
    return {"ok": True, "message": "连接成功，API Key、Base URL 和模型均可用"}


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
