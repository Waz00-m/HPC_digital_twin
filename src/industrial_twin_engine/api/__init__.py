"""FastAPI subpackage for ontology discovery, ingestion, reasoning, validation, and twin sync."""

from industrial_twin_engine.api.app import app, create_app

__all__ = ["app", "create_app"]
