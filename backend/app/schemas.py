import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


# Auth 
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshIn(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    display_name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ProfileUpdateIn(BaseModel):
    display_name: str = Field(max_length=120)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class AccountDeleteIn(BaseModel):
    password: str


# Workspaces / documents
class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class WorkspaceOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class FolderCreateIn(BaseModel):
    workspace_id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    parent_id: uuid.UUID | None = None


class FolderUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    parent_id: uuid.UUID | None = None
    move_to_root: bool = False


class FolderOut(BaseModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    workspace_id: uuid.UUID
    path: str
    created_at: datetime


class DocumentCreateIn(BaseModel):
    workspace_id: uuid.UUID
    title: str = Field(default="Untitled", max_length=300)
    folder_id: uuid.UUID | None = None


class DocumentUpdateIn(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    content: Any | None = None  
    folder_id: uuid.UUID | None = None
    move_to_root: bool = False


class DocumentOut(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    folder_id: uuid.UUID | None
    title: str
    type: str
    index_status: str
    index_error: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentDetailOut(DocumentOut):
    content: Any | None


class SearchResultOut(BaseModel):
    id: uuid.UUID
    title: str
    type: str
    folder_id: uuid.UUID | None
    folder_path: str
    snippet: str | None


# --- Files ---
class FileOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    original_name: str
    mime: str
    size_bytes: int
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Chat ---
class ChatSessionOut(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatMessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    citations: list | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatAskIn(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


# --- Settings ---
class SettingsOut(BaseModel):
    llm_provider: str
    ollama_model: str
    gemini_model: str
    has_gemini_key: bool


class SettingsUpdateIn(BaseModel):
    llm_provider: str | None = Field(default=None, pattern="^(ollama|gemini)$")
    gemini_key: str | None = Field(default=None, max_length=200)
    gemini_model: str | None = Field(default=None, max_length=80)
    ollama_model: str | None = Field(default=None, max_length=80)


# --- Graph ---
class GraphNode(BaseModel):
    id: str
    title: str
    type: str
    cluster: int = 0
    degree: int = 0


class GraphEdgeOut(BaseModel):
    source: str
    target: str
    weight: float


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdgeOut]
