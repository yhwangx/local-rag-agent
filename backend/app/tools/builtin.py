from langchain_core.tools import tool
import numexpr


@tool
def calculator(expression: str) -> str:
    """
    Evaluate a mathematical expression.
    Supports: +, -, *, /, **, sqrt, sin, cos, tan, log, etc.

    Args:
        expression: A mathematical expression to evaluate (e.g., "2 + 2 * 3")

    Returns:
        The calculated result as a string.
    """
    try:
        result = numexpr.evaluate(expression)
        return f"Result: {result}"
    except Exception as e:
        return f"Error calculating expression: {str(e)}"
