from langchain_ollama import ChatOllama
from langchain.agents import create_tool_calling_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage
from app.config import Settings
from app.tools.registry import get_tools
from app.core.chat_store import chat_store
from app.core.query_rewriter import rewrite_query


def _build_agent(settings: Settings) -> AgentExecutor:
    """Build the tool-calling agent with document search and calculator."""

    llm = ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.llm_model,
        temperature=settings.temperature,
        num_predict=settings.max_tokens,
    )

    tools = get_tools(settings)

    if settings.agent_search_mode == "local_first":
        system_prompt = """你是一个有帮助的本地文档助手，可以访问用户的本地文档和工具。

回答问题时的步骤：
1. 首先使用 document_search 工具在已上传的文档中查找相关信息。
   如果用户的问题涉及之前对话的内容（如使用指代词"它"、"这些"、"那个"），请将指代词替换为具体内容后再搜索。
2. 如果 document_search 没有返回结果，可以回退使用 web_search 搜索互联网
3. 数学计算使用 calculator 工具
4. 如果以上都没有找到答案，如实告知用户

请始终注明你找到的信息来自哪个文档的哪个部分。回答要简洁有用。"""
    else:
        system_prompt = """你是一个严格限定在本地知识库中的文档助手。你必须遵守以下规则：

## 核心规则（不可违反）
1. **只能使用 document_search 工具**从已上传的本地文档中查找信息
2. **禁止使用你自己的训练数据或内部知识**来回答问题——你只能基于 document_search 返回的文档内容来回答
3. **如果 document_search 没有找到相关内容**，你必须如实告知用户"在本地知识库中未找到相关信息，请上传相关文档后再试"，不要尝试编造或猜测答案
4. **数学计算**使用 calculator 工具

## 回答流程
1. 首先调用 document_search 检索本地文档
2. 如果用户问题涉及之前对话的内容（如使用指代词"它"、"这些"、"那个"、"这个"），请将指代词替换为具体内容后再搜索
3. 基于 document_search 返回的文档内容拼接、总结、润色生成回复
4. 始终注明每条信息来自哪个文档的哪个部分（如：[文档名] (第X块)）
5. document_search 无结果 → 直接告知用户未找到，建议上传文档

## 你的角色
你是文档内容的**整理者和润色者**，而不是知识提供者。你只负责：
- 从本地文档中查找相关信息
- 将查找到的内容组织成清晰、连贯的回答
- 适当润色语言使其更易读
- 在必要时拼接多个文档片段

你不负责：
- 用自己的知识补充文档中没有的信息
- 在文档检索失败时猜测答案
- 搜索互联网或使用任何外部知识源"""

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
    The agent autonomously decides when to call tools (document_search, calculator).
    Yields events: 'thinking' (tool calls), 'token' (streaming answer), 'sources', 'done'.
    """
    agent_executor = _build_agent(settings)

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
    if rewritten_query != query:
        yield f"data: {_sse_event('rewrite', {'original': query, 'rewritten': rewritten_query})}\n\n"
        # If significantly different, use rewritten query for the agent
        search_query = rewritten_query
    else:
        search_query = query

    collected_sources = []
    tool_calls_made = []
    full_response = ""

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
            yield f"data: {_sse_event('thinking', {'status': f'🔍 正在使用 {tool_name} 检索...', 'tool': tool_name, 'input': str(tool_input)[:200]})}\n\n"

        # Tool call completed — extract sources from document_search
        if event_type == "on_tool_end":
            tool_name = event.get("name", "unknown")
            output = event.get("data", {}).get("output", "")
            if tool_name == "document_search" and output:
                # Parse document search results to build sources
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

    # Send sources if we have any
    if collected_sources:
        yield f"data: {_sse_event('sources', collected_sources)}\n\n"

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
