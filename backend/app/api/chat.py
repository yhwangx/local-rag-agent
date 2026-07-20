from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from app.config import get_settings, Settings
from app.models.chat import ChatSendRequest
from app.core.rag_chain import (
    stream_rag_response,
    get_chat_history,
    clear_chat_history,
)

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/send")
async def send_message(
    req: ChatSendRequest,
    settings: Settings = Depends(get_settings),
):
    """
    Send a chat message and get a streaming RAG response via SSE.
    Documents are retrieved from the knowledge base and used as context.
    """
    conversation_id = req.conversation_id or "default"

    async def event_generator():
        async for sse in stream_rag_response(settings, req.message, conversation_id):
            yield sse

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/history")
async def get_history(conversation_id: str = "default"):
    """Get chat message history."""
    history = get_chat_history(conversation_id)
    return {
        "conversation_id": conversation_id,
        "messages": [
            {"role": msg["role"], "content": msg["content"]}
            for msg in history
        ],
    }


@router.delete("/history")
async def delete_history(conversation_id: str = "default"):
    """Clear chat message history."""
    clear_chat_history(conversation_id)
    return {"success": True, "message": f"Cleared history for conversation: {conversation_id}"}
