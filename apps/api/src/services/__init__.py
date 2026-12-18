"""The logic between tools and adapters: pick, parse and merge."""

from dataclasses import dataclass

from src.adapters import build_adapters
from src.config import Settings
from src.services.characters import CharacterService
from src.services.document_store import DocumentStore
from src.services.plots import PlotService


@dataclass(frozen=True)
class Services:
    """Every service the tools can call."""

    plots: PlotService
    characters: CharacterService
    documents: DocumentStore


def build_services(settings: Settings) -> Services:
    """Build every service and the adapters behind them.

    Args:
        settings: The application settings.

    Returns:
        All the services.
    """
    adapters = build_adapters(settings)
    return Services(
        plots=PlotService(adapters.wikipedia, adapters.fandom, settings),
        characters=CharacterService(
            adapters.wikipedia,
            adapters.fandom,
            adapters.tvmaze,
            adapters.tmdb,
            settings,
        ),
        documents=DocumentStore(settings.documents_dir),
    )
