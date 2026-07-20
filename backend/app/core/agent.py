from langchain_ollama import ChatOllama
from langchain.agents import create_tool_calling_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage
from app.config import Settings
from app.tools.registry import get_tools
from app.core.chat_store import chat_store


def _build_agent(settings: Settings) -> AgentExecutor:
    """Build the tool-calling agent with document search, web search, and calculator."""

    llm = ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.llm_model,
        temperature=settings.temperature,
        num_predict=settings.max_tokens,
    )

    tools = get_tools(settings)

    prompt = ChatPromptTemplate.from_messages([
        ("system", """你是一个有帮助的本地文档助手，可以访问用户的本地文档和工具。

回答问题时的步骤：
1. 首先使用 document_search 工具在已上传的文档中查找相关信息
2. 如果 document_search 没有返回结果，可以回退使用 web_search 搜索互联网
3. 数学计算使用 calculator 工具
4. 如果以上都没有找到答案，如实告知用户

请始终注明你找到的信息来自哪个文档的哪个部分。回答要简洁有用。"""),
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
    The agent autonomously decides when to call tools (document_search, web_search, calculator).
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
    chat_history = []
    for r in history_rows[-7:-1]:  # exclude the just-saved user message
        if r["role"] == "user":
            chat_history.append(HumanMessage(content=r["content"]))
        else:
            chat_history.append(AIMessage(content=r["content"]))

    collected_sources = []
    tool_calls_made = []
    full_response = ""

    # Use astream_events to get fine-grained streaming
    async for event in agent_executor.astream_events(
        {"input": query, "chat_history": chat_history},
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
