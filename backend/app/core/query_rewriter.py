from typing import Optional
from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage
from app.config import Settings


_QUERY_REWRITE_PROMPT = """你是一个查询改写助手。你的任务是把用户的对话式问题改写成一个独立的、完整的搜索查询语句。

规则：
1. 如果用户的问题已经完整独立（如"什么是WSL"），直接返回原句
2. 如果用户的问题依赖于之前的对话（如"怎么安装它"、"除了这些还有什么"），结合对话历史改写成一个完整的独立查询
3. 改写时保留关键词和专业术语
4. 只返回改写后的查询语句，不要加任何解释、引号或前缀

## 对话历史
{history}

## 用户当前问题
{query}

## 改写后的查询"""


async def rewrite_query(
    settings: Settings,
    query: str,
    history_messages: Optional[list[dict]] = None,
) -> str:
    """
    Rewrite a conversational query into a standalone search query using a lightweight LLM call.

    Args:
        settings: Application settings
        query: The user's current question
        history_messages: Previous messages in the conversation as [{"role": "user"|"assistant", "content": "..."}]

    Returns:
        Rewritten standalone query string
    """
    # No history — no rewrite needed
    if not history_messages:
        return query

    # Only use the last 4 exchanges (8 messages) for context
    recent = history_messages[-8:]
    history_text = "\n".join([
        f"[{m['role']}]: {m['content']}"
        for m in recent
    ])

    # For very short queries, always rewrite
    # For longer queries, use a simple heuristic check first
    if len(query) > 20 and ("它" not in query) and ("这" not in query) and ("?" not in query or "什么" in query or "怎么" in query):
        pass  # Likely standalone, but still use LLM for quality

    try:
        llm = ChatOllama(
            base_url=settings.ollama_base_url,
            model=settings.llm_model,
            temperature=0.0,  # Zero temperature for deterministic output
            num_predict=200,   # Short output
        )

        prompt = _QUERY_REWRITE_PROMPT.format(
            history=history_text,
            query=query,
        )

        response = await llm.ainvoke([HumanMessage(content=prompt)])
        rewritten = response.content.strip()

        # Safety: if the LLM returned something weird, fall back to original
        if not rewritten or len(rewritten) > len(query) * 5:
            return query

        return rewritten

    except Exception:
        # Fallback: if LLM call fails, use original query
        return query
