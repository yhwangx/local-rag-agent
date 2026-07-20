from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse, PlainTextResponse
from app.config import get_settings, Settings
from app.models.chat import ChatSendRequest
from app.core.agent import stream_agent_response
from app.core.rag_chain import (
    stream_rag_response,
    get_chat_history,
    clear_chat_history,
    get_conversations,
    create_conversation,
    delete_conversation,
)

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/send")
async def send_message(
    req: ChatSendRequest,
    settings: Settings = Depends(get_settings),
    mode: str = Query(default="agent", description="agent | rag"),
):
    """
    Send a chat message and get a streaming response via SSE.

    - **agent** mode (default): The LLM autonomously decides when to search
      documents, use the calculator, or search the web via tool calling.
    - **rag** mode: Simple retrieve-then-answer pipeline.
    """
    conversation_id = req.conversation_id or "default"

    if mode == "rag":
        stream_fn = stream_rag_response
    else:
        stream_fn = stream_agent_response

    async def event_generator():
        async for sse in stream_fn(settings, req.message, conversation_id):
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


# ── Conversation management ──────────────────────────────────────


@router.get("/conversations")
async def list_conversations():
    """List all saved conversations."""
    conversations = await get_conversations()
    return {"conversations": conversations}


@router.post("/conversations")
async def new_conversation(title: str = "New Chat"):
    """Create a new conversation."""
    conv_id = await create_conversation(title)
    return {"conversation_id": conv_id, "title": title}


@router.delete("/conversations/{conversation_id}")
async def remove_conversation(conversation_id: str):
    """Delete a conversation and its messages."""
    ok = await delete_conversation(conversation_id)
    return {"success": ok, "conversation_id": conversation_id}


@router.get("/history")
async def get_history(conversation_id: str = "default"):
    """Get chat message history for a conversation."""
    history = await get_chat_history(conversation_id)
    return {
        "conversation_id": conversation_id,
        "messages": history,
    }


@router.delete("/history")
async def delete_history(conversation_id: str = "default"):
    """Clear chat message history for a conversation."""
    await clear_chat_history(conversation_id)
    return {"success": True, "message": f"Cleared history for conversation: {conversation_id}"}


# ── Conversation export ───────────────────────────────────────────


@router.get("/export")
async def export_conversation(conversation_id: str = "default", format: str = "markdown"):
    """
    Export a conversation as Markdown or plain text.
    """
    history = await get_chat_history(conversation_id)
    conv_info = await get_conversations()
    title = conversation_id
    for c in conv_info:
        if c["id"] == conversation_id:
            title = c.get("title", conversation_id)
            break

    if format == "markdown":
        lines = [f"# {title}", "", f"*Exported from Local RAG Agent*", "", "---", ""]
        for msg in history:
            role_emoji = "🧑" if msg["role"] == "user" else "🤖"
            lines.append(f"### {role_emoji} {msg['role'].title()}")
            lines.append("")
            lines.append(msg["content"])
            lines.append("")
            if msg.get("sources"):
                lines.append("*Sources:*")
                for s in msg["sources"]:
                    lines.append(f"- {s.get('tool', 'document')}: {s.get('preview', '')[:200]}")
                lines.append("")
            lines.append("---")
            lines.append("")

        md_content = "\n".join(lines)
        return PlainTextResponse(
            md_content,
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="{title}.md"'},
        )
    else:
        # Plain text export
        lines = [f"=== {title} ===", ""]
        for msg in history:
            lines.append(f"[{msg['role'].upper()}]")
            lines.append(msg["content"])
            lines.append("")
        return PlainTextResponse(
            "\n".join(lines),
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{title}.txt"'},
        )
