"""Tests that the tools load from real settings and register cleanly."""

from agent.tool_registry import ToolRegistry
from src.services import build_services
from src.tools import register_all
from tests.fakes import make_settings


def test_register_all_builds_valid_schemas() -> None:
    """The tool registers, with its kinds and required args."""
    registry = ToolRegistry()
    register_all(registry, build_services(make_settings()))
    assert set(registry.tools) == {"find_plot"}

    plot = registry.tools["find_plot"].tool_schema.parameters
    assert plot.required == ["title", "kind", "fandom_wiki"]
    assert plot.properties["kind"].enum == ["movie", "series"]
    assert plot.properties["season_start"].type == "integer"
    assert "Defaults to season_start" in plot.properties["season_end"].description

    assert all(registry.is_parallel_safe(name) for name in registry.tools)
