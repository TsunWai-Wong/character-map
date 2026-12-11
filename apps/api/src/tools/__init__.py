"""The movie and series tools the agent sees. Each returns ToolResult JSON."""

from agent.tool_registry import ToolRegistry
from src.services import Services
from src.tools.characters import build_character_tools
from src.tools.plots import build_plot_tools


def register_all(registry: ToolRegistry, services: Services) -> None:
    """Add every movie and series tool to a registry.

    Args:
        registry: The registry the agent reads.
        services: The services behind the tools.
    """
    tools = [
        *build_plot_tools(services.plots),
        *build_character_tools(services.characters),
    ]
    for tool in tools:
        # Read-only. The HTTP client and cache are safe across threads.
        registry.register_tool(tool.__name__, tool, parallel_safe=True)
