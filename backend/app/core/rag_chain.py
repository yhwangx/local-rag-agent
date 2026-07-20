from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_community.chat_message_histories import ChatMessageHistory
from app.config import Settings
from app.core.vector_store import get_vector_store


# In-memory chat history store
_store: dict[str, ChatMessageHistory] = {}


def _get_chat_history(conversation_id: str) -> ChatMessageHistory:
    if conversation_id not in _store:
        _store[conversation_id] = ChatMessageHistory()
    return _store[conversation_id]


def get_chat_history(conversation_id: str) -> list:
    """Get chat message history for a conversation."""
    history = _get_chat_history(conversation_id)
    return [
        {"role": msg.type, "content": msg.content}
        for msg in history.messages
    ]


def clear_chat_history(conversation_id: str):
    """Clear chat message history for a conversation."""
    if conversation_id in _store:
        del _store[conversation_id]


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

    chat_history = _get_chat_history(conversation_id)

    # 1. Retrieve relevant document chunks
    vector_store = get_vector_store(settings)
    retriever = vector_store.as_retriever(
        search_type="mmr",
        search_kwargs={"k": 4, "fetch_k": 20},
    )
    docs = retriever.invoke(query)

    # 2. Send sources to frontend
    sources = [
        {
            "source": doc.metadata.get("source", "unknown"),
            "chunk_index": doc.metadata.get("chunk_index", 0),
            "content_preview": doc.page_content[:200] + ("..." if len(doc.page_content) > 200 else ""),
        }
        for doc in docs
    ]
    yield f"data: {_sse_event('sources', sources)}\n\n"

    # 3. Build context
    if docs:
        context = "\n\n---\n\n".join([
            f"[Source: {d.metadata.get('source', 'unknown')}]\n{d.page_content}"
            for d in docs
        ])
    else:
        context = "在知识库中未找到相关文档。"

    # 4. Build messages using LangChain message objects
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

    # Chat history (last 3 exchanges)
    for msg in chat_history.messages[-6:]:
        messages.append(msg)

    # Current query
    messages.append(HumanMessage(content=query))

    # 5. Stream the LLM response
    full_response = ""
    async for chunk in llm.astream(messages):
        content = chunk.content if hasattr(chunk, 'content') else str(chunk)
        if content:
            full_response += content
            yield f"data: {_sse_event('token', content)}\n\n"

    yield f"data: {_sse_event('done', {})}\n\n"

    # 6. Save to chat history
    chat_history.add_user_message(query)
    chat_history.add_ai_message(full_response)


def _sse_event(event_type: str, data) -> str:
    import json
    return json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
