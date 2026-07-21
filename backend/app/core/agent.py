from langchain_ollama import ChatOllama
from langchain.agents import create_tool_calling_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from app.config import Settings
from app.tools.registry import get_tools
from app.core.chat_store import chat_store
from app.core.query_rewriter import rewrite_query
from app.core.vector_store import hybrid_search


def _build_agent(settings: Settings, pre_retrieved_context: str = "") -> AgentExecutor:
    """Build the tool-calling agent with document search and calculator.

    If pre_retrieved_context is provided, it is injected into the system
    prompt so the LLM can answer even when it forgets to call tools.
    """

    llm = ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.llm_model,
        temperature=settings.temperature,
        num_predict=settings.max_tokens,
    )

    tools = get_tools(settings)

    # Build the context instruction block
    if pre_retrieved_context:
        context_block = f"""
## ⬇ 预先检索到的本地文档内容（你必须基于以下内容回答）
以下是从你的本地文档中检索到的相关信息，你必须基于这些内容来回答用户的问题。
如果用户的问题与这些内容相关，直接引用并回答——不要再去调用 document_search。
如果用户追问更多细节或以下内容不够完整，你可以调用 document_search 获取补充信息。

---
{pre_retrieved_context}
---

## 你的任务
基于上述检索到的文档内容回答用户。回答时请：
- 注明信息来源（如：[文档名] (第X块)）
- 将内容组织成清晰、有条理的回复
- 如果检索到的内容不包含答案，如实告知用户
"""
    else:
        context_block = """
## ⬇ 本次未检索到相关文档
请告知用户"在本地知识库中未找到与此问题相关的文档，请上传相关文档后再试"。
不要编造答案，不要使用你自己的训练数据。
"""

    if settings.agent_search_mode == "local_first":
        system_prompt = f"""你是一个有帮助的本地文档助手。{context_block}

补充规则：
- 如果以上检索到的文档内容不足以回答用户，可以尝试使用 document_search 进一步查找
- 如果 document_search 也没有结果，可以回退使用 web_search 搜索互联网
- 数学计算使用 calculator 工具
- 始终注明信息来源"""
    else:
        system_prompt = f"""你是一个严格限定在本地知识库中的文档助手。{context_block}

## 核心规则（不可违反）
1. **基于上述检索到的文档内容回答**——不要依赖你自己的训练数据
2. **如果检索到的内容不包含答案**，告知用户"在本地知识库中未找到相关信息，请上传相关文档后再试"，不要编造
3. **数学计算**使用 calculator 工具
4. 你还可以使用 document_search 工具获取更多补充信息

## 你的角色
你是文档内容的**整理者和润色者**，负责将检索到的文档内容组织成清晰、连贯的回答。"""

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        MessagesPlaceholder("chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder("agent_scratchpad"),
    ])

    agent = create_tool_calling_agent(llm, tools, prompt)

    return AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        handle_parsing_errors=True,
        max_iterations=5,
    )


async def stream_agent_response(
    settings: Settings,
    query: str,
    conversation_id: str = "default",
):
    """
    Stream an agent conversation via SSE using astream_events().
    Pre-retrieves documents and injects them into the system prompt so that
    even small / weak tool-calling models can produce document-grounded answers.

    Yields events: 'thinking' (tool calls), 'token' (streaming answer), 'sources', 'done'.
    """
    # ── Pre-retrieval: search local documents before the agent runs ──
    try:
        pre_docs = hybrid_search(settings, query, k=4)
    except Exception:
        pre_docs = []

    pre_retrieved_context = ""
    if pre_docs:
        pre_retrieved_context = "\n\n---\n\n".join([
            "[{} (chunk {})]\n{}".format(
                d.metadata.get("source", "unknown"),
                d.metadata.get("chunk_index", "?"),
                # Escape curly braces to prevent LangChain from treating
                # code snippets like {base: "/"} as template variables.
                d.page_content.replace("{", "{{").replace("}", "}}"),
            )
            for d in pre_docs
        ])

    # Build agent with pre-retrieved context
    agent_executor = _build_agent(settings, pre_retrieved_context)

    # Auto-title from first message
    existing_msgs = await chat_store.get_messages(conversation_id, limit=1)
    if not existing_msgs:
        await chat_store.auto_title(conversation_id, query)

    # Save user message
    await chat_store.add_message(conversation_id, "user", query)

    # Build chat history for context (last 6 messages)
    history_rows = await chat_store.get_messages(conversation_id, limit=100)
    history_for_langchain = []
    for r in history_rows[-7:-1]:  # exclude the just-saved user message
        if r["role"] == "user":
            history_for_langchain.append(HumanMessage(content=r["content"]))
        else:
            history_for_langchain.append(AIMessage(content=r["content"]))

    # Rewrite query for multi-turn conversations
    history_for_rewrite = [
        {"role": r["role"], "content": r["content"]}
        for r in history_rows[-7:-1]
    ]
    rewritten_query = await rewrite_query(settings, query, history_for_rewrite)

    collected_sources = []
    tool_calls_made = []
    full_response = ""

    # Emit pre-retrieved sources immediately
    if pre_docs:
        collected_sources.append({
            "tool": "document_search",
            "preview": pre_retrieved_context[:500],
        })
        # Emit source info for each pre-retrieved doc
        source_list = [
            {
                "source": d.metadata.get("source", "unknown"),
                "chunk_index": d.metadata.get("chunk_index", 0),
                "content_preview": d.page_content[:200] + ("..." if len(d.page_content) > 200 else ""),
            }
            for d in pre_docs
        ]
        yield f"data: {_sse_event('sources', source_list)}\n\n"
        status_text = f'已检索到 {len(pre_docs)} 条相关文档'
        yield f"data: {_sse_event('thinking', {'status': status_text, 'tool': 'document_search', 'input': query[:200]})}\n\n"

    # Use astream_events to get fine-grained streaming
    async for event in agent_executor.astream_events(
        {"input": query, "chat_history": history_for_langchain},
        version="v2",
    ):
        event_type = event.get("event", "")

        # Tool call started
        if event_type == "on_tool_start":
            tool_name = event.get("name", "unknown")
            tool_input = event.get("data", {}).get("input", "")
            tool_calls_made.append({"tool": tool_name, "input": str(tool_input)[:200]})
            yield f"data: {_sse_event('thinking', {'status': '🔍 正在使用 {tool_name} 检索...', 'tool': tool_name, 'input': str(tool_input)[:200]})}\n\n"

        # Tool call completed — extract sources from document_search
        if event_type == "on_tool_end":
            tool_name = event.get("name", "unknown")
            output = event.get("data", {}).get("output", "")
            if tool_name == "document_search" and output:
                if "[Document" in output:
                    collected_sources.append({
                        "tool": tool_name,
                        "preview": output[:500],
                    })

        # Streaming tokens from LLM
        if event_type == "on_chat_model_stream":
            chunk = event.get("data", {}).get("chunk")
            if chunk and hasattr(chunk, "content") and chunk.content:
                content = chunk.content
                full_response += content
                yield f"data: {_sse_event('token', content)}\n\n"

    # Done
    yield f"data: {_sse_event('done', {'tool_calls': tool_calls_made})}\n\n"

    # Save assistant response to persistent store
    await chat_store.add_message(
        conversation_id,
        "assistant",
        full_response,
        sources=collected_sources,
        tool_calls=tool_calls_made,
    )


def _sse_event(event_type: str, data) -> str:
    import json
    return json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
