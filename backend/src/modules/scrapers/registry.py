"""
Plugin registry — auto-discovers all BaseScraper subclasses.
To add a new portal: create a new file in this directory, subclass BaseScraper,
and import it here. No other changes needed.
"""
from __future__ import annotations

from .base import BaseScraper
from .cppp import CpppScraper
from .gem import GemScraper
from .puducherry import PuducherryScraper
from .tamilnadu import TamilNaduScraper

_REGISTRY: dict[str, BaseScraper] = {}


def _build_registry() -> dict[str, BaseScraper]:
    registry: dict[str, BaseScraper] = {}
    for cls in BaseScraper.__subclasses__():
        if cls.portal_key and cls.portal_key != "base":
            registry[cls.portal_key] = cls()
    return registry


def get_registry() -> dict[str, BaseScraper]:
    """Return mapping of portal_key -> scraper instance."""
    global _REGISTRY
    if not _REGISTRY:
        _REGISTRY = _build_registry()
    return _REGISTRY


def get_scraper(portal_key: str) -> BaseScraper | None:
    return get_registry().get(portal_key)


def list_portals() -> list[dict[str, str]]:
    return [
        {"key": key, "name": scraper.portal_name, "url": scraper.portal_url}
        for key, scraper in get_registry().items()
    ]
