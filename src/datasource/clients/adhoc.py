"""
Ad-hoc (non-pooled) datasource client.

Creates a direct database connection on demand, bypassing the connection pool.
Used for one-time operations like connectivity testing or single queries.

Mirrors: BaseAdHocDataSourceClient.java
"""

from __future__ import annotations

import logging
from typing import Any

from src.datasource.params.base import BaseConnectionParam, DbType
from src.datasource.processors.registry import get_default_manager

logger = logging.getLogger(__name__)


class AdHocDataSourceClient:
    """Client that creates direct, non-pooled database connections.

    Each call to get_connection() creates a new connection. No connection
    reuse or pooling is performed. The caller is responsible for closing
    the connection when done.

    Use cases:
        - Testing connectivity before saving datasource config
        - One-time queries or administrative operations
        - Operations that need isolation from the connection pool

    Args:
        connection_param: Resolved connection parameters.
        db_type: Database type for processor lookup.
    """

    def __init__(
        self, connection_param: BaseConnectionParam, db_type: DbType
    ) -> None:
        self._connection_param = connection_param
        self._db_type = db_type

    @property
    def connection_param(self) -> BaseConnectionParam:
        """Return the connection parameters."""
        return self._connection_param

    @property
    def db_type(self) -> DbType:
        """Return the database type."""
        return self._db_type

    def get_connection(self) -> Any:
        """Create a new direct database connection.

        Delegates to the appropriate DataSourceProcessor for the database type.

        Returns:
            A database connection object.

        Raises:
            ConnectionError: If connection cannot be established.
            RuntimeError: If no processor is registered for the database type.
        """
        manager = get_default_manager()
        processor = manager.get_processor(self._db_type)
        if processor is None:
            raise RuntimeError(
                f"No datasource processor registered for type: {self._db_type.value}"
            )

        logger.debug(
            "Creating ad-hoc connection for %s to %s",
            self._db_type.value,
            self._connection_param.jdbc_url,
        )
        return processor.get_connection(self._connection_param)

    def close(self) -> None:
        """No-op for ad-hoc clients (no persistent resources to release)."""
        pass
