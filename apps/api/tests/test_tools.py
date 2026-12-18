"""Tests that the tools load from real settings and register cleanly."""

from agent.tool_registry import ToolRegistry
from src.services import build_services
from src.tools import register_all
from tests.fakes import make_settings


def test_register_all_builds_valid_schemas() -> None:
    """The tools register, with their kinds and required args."""
    registry = ToolRegistry()
    settings = make_settings()
    register_all(registry, build_services(settings), settings)
    assert set(registry.tools) == {"find_plot", "read_document", "search_document"}

    plot = registry.tools["find_plot"].tool_schema.parameters
    assert plot.required == ["title", "kind", "fandom_wiki"]
    assert plot.properties["kind"].enum == ["movie", "series"]
    assert plot.properties["season_start"].type == "integer"
    assert "Defaults to season_start" in plot.properties["season_end"].description

    # The model never sees the run's state.
    search = registry.tools["search_document"].tool_schema.parameters
    assert search.required == ["document", "pattern"]
    assert search.properties["start_line"].type == "integer"
    read = registry.tools["read_document"].tool_schema.parameters
    assert read.required == ["document", "start_line", "end_line"]

    assert all(registry.is_parallel_safe(name) for name in registry.tools)
