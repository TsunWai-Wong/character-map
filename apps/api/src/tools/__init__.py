"""The tools the agent sees: movie and series tools, which return ToolResult
JSON, and the tools that read the documents the user attached."""

from agent.tool_registry import ToolRegistry
from src.config import Settings
from src.services import Services
from src.tools.documents import build_document_tools
from src.tools.plots import build_plot_tools


def register_all(
    registry: ToolRegistry, services: Services, settings: Settings
) -> None:
    """Add every tool to a registry.

    Args:
        registry: The registry the agent reads.
        services: The services behind the tools.
        settings: Application settings.
    """
    for tool in build_plot_tools(services.plots):
        # Read-only. The HTTP client and cache are safe across threads.
        registry.register_tool(tool.__name__, tool, parallel_safe=True)
    for tool in build_document_tools(services.documents, settings):
        # They only read files. The state says which documents the chat has.
        registry.register_tool(
            tool.__name__, tool, wants_state=True, parallel_safe=True
        )
