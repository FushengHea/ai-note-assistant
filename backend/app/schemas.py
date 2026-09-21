from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


# ── 笔记模型 ────────────────────────────────────────────

class NoteBase(BaseModel):
    title: str
    content: Optional[str] = None
    summary: Optional[str] = None


class NoteCreate(NoteBase):
    pass


class NoteUpdate(BaseModel):
    """部分更新：只传需要修改的字段（与 crud.update_note 的 exclude_unset 配合）"""
    title: Optional[str] = Field(default=None, min_length=1)
    content: Optional[str] = None
    summary: Optional[str] = None


class Note(NoteBase):
    id: int
    file_path: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ── AI 提供商模型 ───────────────────────────────────────

class ProviderCreate(BaseModel):
    name: str = Field(..., min_length=1, description="提供商名称")
    api_key: str = Field(..., min_length=1, description="API 密钥")
    base_url: str = Field(
        default="https://api.deepseek.com", description="API 基础地址"
    )
    model: str = Field(default="deepseek-chat", description="模型名称")


class ProviderUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1)
    api_key: Optional[str] = Field(default=None, description="留空则保留原密钥")
    base_url: Optional[str] = None
    model: Optional[str] = None


class ProviderTestRequest(BaseModel):
    provider_id: Optional[str] = None
    api_key: Optional[str] = None
    base_url: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)


class ProviderTestResponse(BaseModel):
    ok: bool
    message: str


class ProviderResponse(BaseModel):
    id: str
    name: str
    api_key: str  # 脱敏后的 Key
    base_url: str
    model: str
    created_at: str
    updated_at: str


class ConfigStatus(BaseModel):
    providers_count: int
    active_provider_id: Optional[str] = None
    active_provider_name: Optional[str] = None


# ── 知识库 / 问答模型 ──────────────────────────────────

class KnowledgeBaseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = Field(default=None, max_length=1000)


class KnowledgeDocument(BaseModel):
    id: int
    knowledge_base_id: int
    filename: str
    size: int
    created_at: datetime

    class Config:
        from_attributes = True


class KnowledgeBase(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    documents: list[KnowledgeDocument] = Field(default_factory=list)

    class Config:
        from_attributes = True


class QuestionRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    knowledge_base_id: Optional[int] = None
    provider_id: Optional[str] = None


class QuestionResponse(BaseModel):
    answer: str
    sources: list[str]
