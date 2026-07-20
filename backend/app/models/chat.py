from pydantic import BaseModel
from typing import Optional, Any
from datetime import datetime


class ChatMessage(BaseModel):
    id: str
    role: str  # "user" | "assistant" | "tool"
    content: str
    tool_calls: Optional[list[dict[str, Any]]] = None
    sources: Optional[list[dict[str, Any]]] = None
    timestamp: datetime


class ChatSendRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = "default"


class ChatSendResponse(BaseModel):
    conversation_id: str
    message: ChatMessage


class ChatHistoryResponse(BaseModel):
    conversation_id: str
    messages: list[ChatMessage]
