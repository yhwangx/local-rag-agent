from langchain_ollama import ChatOllama
from langchain.agents import create_tool_calling_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from app.config import Settings
from app.tools.registry import get_tools


def create_agent(settings: Settings):
    """
    Create a LangChain tool-calling agent with RAG and built-in tools.
    """
    llm = ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.llm_model,
        temperature=settings.temperature,
        num_predict=settings.max_tokens,
    )

    tools = get_tools(settings)

    prompt = ChatPromptTemplate.from_messages([
        ("system", """你是一个有帮助的 AI 助手，可以访问本地文档和工具。

回答问题时的步骤：
1. 首先使用 document_search 工具在已上传的文档中查找相关信息
2. 如果 document_search 没有返回结果，可以回退使用 web_search
3. 数学计算使用 calculator 工具

请始终注明你找到的信息来自哪个文档的哪个部分。回答要简洁有用。"""),
        ("human", "{input}"),
        MessagesPlaceholder("agent_scratchpad"),
    ])

    agent = create_tool_calling_agent(llm, tools, prompt)

    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        handle_parsing_errors=True,
        max_iterations=5,
    )

    return agent_executor
