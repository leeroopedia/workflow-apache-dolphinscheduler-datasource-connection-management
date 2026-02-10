"""
Central provider for datasource clients with automatic caching.

Manages the lifecycle of pooled and ad-hoc datasource clients. Pooled clients
are cached using a TTL cache (analogous to DolphinScheduler's Guava Cache)
to enable connection reuse across requests.

Mirrors: DataSourceClientProvider.java
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from src.cache.ttl_cache import TTLCache
from src.datasource.clients.adhoc import AdHocDataSourceClient
from src.datasource.clients.pooled import PooledDataSourceClient
from src.datasource.params.base import BaseConnectionParam, DbType
from src.datasource.processors.registry import get_default_manager

logger = logging.getLogger(__name__)

# Cache configuration matching DolphinScheduler defaults
_DEFAULT_CACHE_MAX_SIZE = 100
_DEFAULT_CACHE_TTL_SECONDS = 86400  # 24 hours


class DataSourceClientProvider:
    """Central provider for obtaining datasource client instances.

    Manages a cache of PooledDataSourceClient instances keyed by a unique
    datasource identifier (DbType@user@password@jdbcUrl). The cache uses
    TTL-based expiration, and expired entries are closed gracefully via
    a removal listener.

    Mirrors: DataSourceClientProvider.java with Guava Cache

    Usage:
        provider = DataSourceClientProvider()

        # Get a pooled client (cached)
        client = provider.get_pooled_client(DbType.MYSQL, connection_param)
        conn = client.get_connection()

        # Get a pooled connection directly
        conn = provider.get_pooled_connection(DbType.MYSQL, connection_param)

        # Get an ad-hoc client (not cached)
        client = provider.get_adhoc_client(DbType.MYSQL, connection_param)

    Args:
        cache_max_size: Maximum number of cached pooled clients.
        cache_ttl_seconds: Time-to-live for cached entries in seconds.
    """

    def __init__(
        self,
        cache_max_size: int = _DEFAULT_CACHE_MAX_SIZE,
        cache_ttl_seconds: int = _DEFAULT_CACHE_TTL_SECONDS,
    ) -> None:
        self._cache = TTLCache[PooledDataSourceClient](
            max_size=cache_max_size,
            ttl_seconds=cache_ttl_seconds,
            on_removal=self._on_client_removed,
        )

    def get_pooled_client(
        self,
        db_type: DbType,
        connection_param: BaseConnectionParam,
        pool_size: int = 50,
    ) -> PooledDataSourceClient:
        """Get or create a cached pooled datasource client.

        If a client for this datasource configuration already exists in the
        cache, it is returned. Otherwise a new PooledDataSourceClient is
        created, cached, and returned.

        Args:
            db_type: Database type.
            connection_param: Resolved connection parameters.
            pool_size: Maximum pool size for new clients.

        Returns:
            Cached or newly created PooledDataSourceClient.

        Raises:
            RuntimeError: If no processor is registered for the database type.
        """
        unique_id = connection_param.get_unique_id(db_type)

        client = self._cache.get(unique_id)
        if client is not None:
            logger.debug("Cache hit for datasource: %s", unique_id[:50])
            return client

        logger.info("Cache miss for datasource %s, creating new pooled client", db_type.value)

        client = PooledDataSourceClient(
            connection_param=connection_param,
            db_type=db_type,
            pool_size=pool_size,
        )
        self._cache.put(unique_id, client)
        return client

    def get_pooled_connection(
        self, db_type: DbType, connection_param: BaseConnectionParam
    ) -> Any:
        """Get a connection directly from a pooled client.

        Convenience method that obtains the pooled client and returns
        a connection from its pool.

        Args:
            db_type: Database type.
            connection_param: Resolved connection parameters.

        Returns:
            A database connection from the pool.
        """
        client = self.get_pooled_client(db_type, connection_param)
        return client.get_connection()

    def get_adhoc_client(
        self, db_type: DbType, connection_param: BaseConnectionParam
    ) -> AdHocDataSourceClient:
        """Create a new ad-hoc (non-pooled) datasource client.

        Ad-hoc clients are NOT cached. Each call creates a new instance.
        Use for one-time operations like connectivity testing.

        Args:
            db_type: Database type.
            connection_param: Resolved connection parameters.

        Returns:
            New AdHocDataSourceClient instance.
        """
        logger.debug("Creating ad-hoc client for %s", db_type.value)
        return AdHocDataSourceClient(
            connection_param=connection_param,
            db_type=db_type,
        )

    def get_adhoc_connection(
        self, db_type: DbType, connection_param: BaseConnectionParam
    ) -> Any:
        """Get a direct connection without pooling.

        Convenience method that creates an ad-hoc client and returns
        a single connection.

        Args:
            db_type: Database type.
            connection_param: Resolved connection parameters.

        Returns:
            A direct database connection (caller must close).
        """
        client = self.get_adhoc_client(db_type, connection_param)
        return client.get_connection()

    def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with cache size and configuration.
        """
        return self._cache.get_stats()

    def close(self) -> None:
        """Close all cached clients and clear the cache.

        Should be called during application shutdown to release
        all pooled connections.
        """
        self._cache.clear()
        logger.info("DataSourceClientProvider closed, all cached clients released")

    @staticmethod
    def _on_client_removed(key: str, client: PooledDataSourceClient) -> None:
        """Callback invoked when a cached client is evicted or expired.

        Gracefully closes the pooled client to release database connections.

        Args:
            key: Cache key (datasource unique ID).
            client: The evicted PooledDataSourceClient.
        """
        try:
            client.close()
            logger.info("Evicted and closed pooled client: %s", key[:50])
        except Exception:
            logger.error(
                "Error closing evicted pooled client: %s", key[:50], exc_info=True
            )
