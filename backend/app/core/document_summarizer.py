"""Document summarizer — auto-generate summaries and keywords using LLM."""

from typing import Optional
from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage
from app.config import Settings


_SUMMARY_PROMPT = """你是一个文档分析助手。请根据以下文档片段，生成以下内容：
1. 一个简洁的中文摘要（50字以内）
2. 3-5个中文关键词（用逗号分隔）

请严格按照以下JSON格式输出，不要加任何其他内容：
{"summary": "...", "keywords": "..."}

文档内容（前1000字）：
---
{content}
---"""


async def generate_document_summary(
    settings: Settings,
    content: str,
) -> Optional[dict[str, str]]:
    """
    Generate a summary and keywords for a document using LLM.

    Args:
        settings: Application settings
        content: First chunk(s) of the document content

    Returns:
        Dict with 'summary' and 'keywords' keys, or None on failure
    """
    import json

    # Truncate to first 1500 chars to avoid wasting tokens
    content = content[:1500]

    try:
        llm = ChatOllama(
            base_url=settings.ollama_base_url,
            model=settings.llm_model,
            temperature=0.3,
            num_predict=300,
        )

        prompt = _SUMMARY_PROMPT.format(content=content)
        response = await llm.ainvoke([HumanMessage(content=prompt)])

        # Try to parse JSON from the response
        text = response.content.strip()

        # Handle cases where LLM wraps output in ```json blocks
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()

        result = json.loads(text)
        return {
            "summary": result.get("summary", "")[:100],
            "keywords": result.get("keywords", "")[:200],
        }

    except Exception:
        return None


async def batch_summarize_documents(
    settings: Settings,
    chunks: list,
    max_docs: int = 5,
) -> dict[str, dict[str, str]]:
    """
    Generate summaries for multiple documents (one per unique source in chunks).

    Args:
        settings: Application settings
        chunks: List of LangChain Document chunks
        max_docs: Maximum number of documents to summarize

    Returns:
        Dict mapping source filename -> {"summary": "...", "keywords": "..."}
    """
    from collections import OrderedDict

    # Group chunks by source, take first chunk from each
    sources = OrderedDict()
    for chunk in chunks:
        source = chunk.metadata.get("source", "unknown")
        if source not in sources:
            sources[source] = chunk.page_content

    # Limit
    results = {}
    for source, content in list(sources.items())[:max_docs]:
        summary = await generate_document_summary(settings, content)
        if summary:
            results[source] = summary

    return results
