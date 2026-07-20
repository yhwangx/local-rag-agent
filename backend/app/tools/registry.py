from langchain_core.tools import BaseTool
from app.config import Settings
from app.tools.builtin import calculator
from app.core.vector_store import get_vector_store


def _create_document_search_tool(settings: Settings) -> BaseTool:
    """Create a document search tool bound to the current vector store."""
    from langchain_core.tools import tool

    @tool
    def document_search(query: str) -> str:
        """
        Search through uploaded local documents for relevant information.
        Use this tool to find answers from the user's documents.

        Args:
            query: The search query to find relevant document content

        Returns:
            Relevant document excerpts with source information.
        """
        vector_store = get_vector_store(settings)
        docs = vector_store.similarity_search(query, k=4)

        if not docs:
            return "No relevant documents found."

        results = []
        for i, doc in enumerate(docs, 1):
            source = doc.metadata.get("source", "unknown")
            results.append(f"[Document {i}: {source}]\n{doc.page_content}\n")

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
    Get all available tools.
    """
    return [
        _create_document_search_tool(settings),
        calculator,
        _create_web_search_tool(),
    ]


def list_tool_names() -> list[dict]:
    """
    List all tool names and descriptions.
    """
    return [
        {
            "name": "document_search",
            "description": "Search through uploaded local documents for relevant information",
        },
        {
            "name": "calculator",
            "description": "Evaluate mathematical expressions (supports +, -, *, /, sqrt, sin, cos, etc.)",
        },
        {
            "name": "web_search",
            "description": "Search the web for information not in local documents",
        },
    ]
