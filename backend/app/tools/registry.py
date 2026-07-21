from langchain_core.tools import BaseTool
from app.config import Settings
from app.tools.builtin import calculator
from app.core.vector_store import hybrid_search, get_vector_store


def _create_document_search_tool(settings: Settings) -> BaseTool:
    """Create a document search tool using hybrid search (vector + BM25)."""
    from langchain_core.tools import tool

    @tool
    def document_search(query: str, source: str = "") -> str:
        """
        Search through uploaded local documents for relevant information.
        Uses hybrid search combining semantic (vector) and keyword (BM25) matching.
        Use this tool to find answers from the user's documents.

        Args:
            query: The search query to find relevant document content
            source: Optional filename to restrict search to a specific document.
                    Leave empty to search all documents.

        Returns:
            Relevant document excerpts with source information.
        """
        filter_sources = [source] if source else None
        docs = hybrid_search(settings, query, k=4, filter_sources=filter_sources)

        if not docs:
            return "No relevant documents found."

        results = []
        for i, doc in enumerate(docs, 1):
            src = doc.metadata.get("source", "unknown")
            chunk_idx = doc.metadata.get("chunk_index", "?")
            # Include section metadata in output for better context
            section_parts = []
            for key in ("h1", "h2", "h3", "heading_1", "heading_2", "heading_3"):
                val = doc.metadata.get(key)
                if val:
                    section_parts.append(val)
            section_str = " > ".join(section_parts) if section_parts else ""
            header = f"[Document {i}: {src} (chunk {chunk_idx})"
            if section_str:
                header += f" | {section_str}"
            header += "]"
            results.append(f"{header}\n{doc.page_content}\n")

        return "\n---\n".join(results)

    return document_search


def _create_web_search_tool() -> BaseTool:
    """Create an optional web search tool."""
    from langchain_core.tools import tool

    @tool
    def web_search(query: str) -> str:
        """
        Search the web for information not available in local documents.
        Use this for current events or when document search returns no results.

        Args:
            query: The search query

        Returns:
            Web search results summary.
        """
        try:
            from duckduckgo_search import DDGS
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=3))
                if not results:
                    return "No web results found."
                return "\n\n".join([
                    f"[{r.get('title', '')}]\n{r.get('body', '')}\nURL: {r.get('href', '')}"
                    for r in results
                ])
        except ImportError:
            return "Web search is not available (duckduckgo-search not installed)."
        except Exception as e:
            return f"Web search error: {str(e)}"

    return web_search


def get_tools(settings: Settings) -> list[BaseTool]:
    """
    Get all available tools based on agent_search_mode config.

    - "local_only": Only document_search + calculator (no web_search).
      The LLM is strictly confined to the local knowledge base.
    - "local_first": document_search + calculator + web_search as fallback.
    """
    tools = [
        _create_document_search_tool(settings),
        calculator,
    ]

    if settings.agent_search_mode == "local_first":
        tools.append(_create_web_search_tool())

    return tools


def list_tool_names(settings: Settings | None = None) -> list[dict]:
    """
    List all tool names and descriptions, filtered by agent_search_mode.
    """
    tools = [
        {
            "name": "document_search",
            "description": "Hybrid search through local documents (semantic + keyword matching)",
        },
        {
            "name": "calculator",
            "description": "Evaluate mathematical expressions (supports +, -, *, /, sqrt, sin, cos, etc.)",
        },
    ]

    if settings and settings.agent_search_mode == "local_first":
        tools.append({
            "name": "web_search",
            "description": "Search the web for information not in local documents",
        })

    return tools
