"""Phase 1 unit tests for TTLStore cache service."""

from app.services.cache_service import TTLStore


def test_ttl_store_set_get_and_clear() -> None:
    """Verify TTLStore stores, retrieves, and clears values cleanly."""
    store: TTLStore[dict] = TTLStore(maxsize=8, ttl_seconds=60)
    assert store.get("missing") is None

    store.set("delhi:28.61:77.21", {"aqi": 180})
    assert store.get("delhi:28.61:77.21") == {"aqi": 180}

    store.clear()
    assert store.get("delhi:28.61:77.21") is None
