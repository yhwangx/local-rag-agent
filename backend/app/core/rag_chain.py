from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage
from app.config import Settings
from app.core.vector_store import get_vector_store
from app.core.chat_store import chat_store


async def _get_chat_messages(conversation_id: str) -> list:
    """Get the last N messages as LangChain message objects from persistent store."""
    rows = await chat_store.get_messages(conversation_id, limit=100)
    messages = []
    for r in rows:
        if r["role"] == "user":
            messages.append(HumanMessage(content=r["content"]))
        else:
            messages.append(SystemMessage(content=r["content"]))
            # Actually for AI messages: we only need user and human for context;
            # the history is stored as [user, assistant, user, assistant, ...]
    return messages


async def get_chat_history(conversation_id: str) -> list:
    """Get chat message history for a conversation."""
    rows = await chat_store.get_messages(conversation_id, limit=100)
    return [
        {
            "role": msg["role"],
            "content": msg["content"],
            "sources": msg["sources"],
            "tool_calls": msg.get("tool_calls"),
            "created_at": msg["created_at"],
        }
        for msg in rows
    ]


async def clear_chat_history(conversation_id: str):
    """Clear chat message history for a conversation."""
    await chat_store.clear_messages(conversation_id)


async def get_conversations() -> list[dict]:
    """List all conversations."""
    return await chat_store.get_conversations()


async def create_conversation(title: str = "New Chat") -> str:
    """Create a new conversation."""
    return await chat_store.create_conversation(title)


async def delete_conversation(conversation_id: str) -> bool:
    """Delete a conversation."""
    return await chat_store.delete_conversation(conversation_id)


async def stream_rag_response(
    settings: Settings,
    query: str,
    conversation_id: str = "default",
):
    """
    RAG streaming: retrieve context then stream LLM response via SSE.
    """
    llm = ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.llm_model,
        temperature=settings.temperature,
        num_predict=settings.max_tokens,
    )

    # 1. Auto-title conversation from first message
    existing_msgs = await chat_store.get_messages(conversation_id, limit=1)
    if not existing_msgs:
        await chat_store.auto_title(conversation_id, query)

    # 2. Save user message
    await chat_store.add_message(conversation_id, "user", query)

    # 3. Retrieve relevant document chunks
    vector_store = get_vector_store(settings)
    retriever = vector_store.as_retriever(
        search_type="mmr",
        search_kwargs={"k": 4, "fetch_k": 20},
    )
    docs = retriever.invoke(query)

    # 4. Send sources to frontend
    sources = [
        {
            "source": doc.metadata.get("source", "unknown"),
            "chunk_index": doc.metadata.get("chunk_index", 0),
            "content_preview": doc.page_content[:200] + ("..." if len(doc.page_content) > 200 else ""),
        }
        for doc in docs
    ]
    yield f"data: {_sse_event('sources', sources)}\n\n"

    # 5. Build context
    if docs:
        context = "\n\n---\n\n".join([
            f"[Source: {d.metadata.get('source', 'unknown')}]\n{d.page_content}"
            for d in docs
        ])
    else:
        context = "在知识库中未找到相关文档。"

    # 6. Build messages using persistent chat history
    messages = [
        SystemMessage(content=f"""你是一个有帮助的 AI 助手，可以访问本地文档。
请使用以下检索到的上下文来回答用户的问题。
如果答案不在上下文中，请如实告知——不要编造。
使用上下文中的信息时，请始终注明文档来源。

检索到的上下文：
---
{context}
---"""),
    ]

    # Chat history (last 3 exchanges, i.e., last 6 messages)
    history_rows = await chat_store.get_messages(conversation_id, limit=100)
    recent_history = history_rows[-6:-1]  # exclude the just-saved user message
    for r in recent_history:
        role_class = HumanMessage if r["role"] == "user" else SystemMessage
        messages.append(role_class(content=r["content"]))

    # Current query
    messages.append(HumanMessage(content=query))

    # 7. Stream the LLM response
    full_response = ""
    async for chunk in llm.astream(messages):
        content = chunk.content if hasattr(chunk, 'content') else str(chunk)
        if content:
            full_response += content
            yield f"data: {_sse_event('token', content)}\n\n"

    yield f"data: {_sse_event('done', {})}\n\n"

    # 8. Save assistant response to persistent store
    await chat_store.add_message(
        conversation_id,
        "assistant",
        full_response,
        sources=sources,
    )


def _sse_event(event_type: str, data) -> str:
    import json
    return json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
