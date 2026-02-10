"""
Pooled datasource client using SQLAlchemy connection pooling.

Manages a pool of reusable database connections with configurable sizing,
idle timeout, and health validation. This mirrors DolphinScheduler's
BasePooledDataSourceClient which uses HikariCP for connection pooling.

In this Python implementation, SQLAlchemy's QueuePool replaces HikariCP.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from src.datasource.params.base import BaseConnectionParam, DbType
from src.utils.password import PasswordUtils

logger = logging.getLogger(__name__)

# Pool configuration defaults (mirrors DolphinScheduler's DataSourceConstants)
DEFAULT_POOL_MIN_IDLE = 5
DEFAULT_POOL_MAX_ACTIVE = 50
DEFAULT_POOL_TIMEOUT_SECONDS = 30
DEFAULT_POOL_RECYCLE_SECONDS = 3600


class PooledDataSourceClient:
    """Client that manages a pool of reusable database connections.

    Uses SQLAlchemy's engine and connection pool for high-performance
    connection management. Connections are reused across requests,
    validated periodically, and automatically recycled.

    Mirrors: BasePooledDataSourceClient.java (backed by HikariCP)

    Args:
        connection_param: Resolved connection parameters.
        db_type: Database type.
        pool_size: Maximum number of connections in the pool.
        min_idle: Minimum number of idle connections to maintain.
        pool_timeout: Seconds to wait for a connection from the pool.
        pool_recycle: Seconds before a connection is recycled.
    """

    def __init__(
        self,
        connection_param: BaseConnectionParam,
        db_type: DbType,
        pool_size: int = DEFAULT_POOL_MAX_ACTIVE,
        min_idle: int = DEFAULT_POOL_MIN_IDLE,
        pool_timeout: int = DEFAULT_POOL_TIMEOUT_SECONDS,
        pool_recycle: int = DEFAULT_POOL_RECYCLE_SECONDS,
    ) -> None:
        if connection_param is None:
            raise ValueError("connection_param cannot be None")
        if db_type is None:
            raise ValueError("db_type cannot be None")

        self._connection_param = connection_param
        self._db_type = db_type
        self._pool_size = pool_size
        self._min_idle = min_idle
        self._pool_timeout = pool_timeout
        self._pool_recycle = pool_recycle
        self._engine: Optional[Any] = None

        self._create_pool()

    @property
    def connection_param(self) -> BaseConnectionParam:
        """Return the connection parameters."""
        return self._connection_param

    @property
    def db_type(self) -> DbType:
        """Return the database type."""
        return self._db_type

    def _create_pool(self) -> None:
        """Create the SQLAlchemy engine with connection pooling.

        Translates DolphinScheduler's HikariCP configuration to
        SQLAlchemy's QueuePool parameters.
        """
        try:
            from sqlalchemy import create_engine

            url = self._build_sqlalchemy_url()
            decoded_password = PasswordUtils.decode_password(
                self._connection_param.password
            )

            self._engine = create_engine(
                url,
                pool_size=self._min_idle,
                max_overflow=self._pool_size - self._min_idle,
                pool_timeout=self._pool_timeout,
                pool_recycle=self._pool_recycle,
                pool_pre_ping=True,  # Validates connections before use
                connect_args=self._get_connect_args(decoded_password),
            )

            logger.info(
                "Connection pool created for %s (size=%d, max=%d, recycle=%ds)",
                self._connection_param.jdbc_url,
                self._min_idle,
                self._pool_size,
                self._pool_recycle,
            )

        except ImportError:
            raise RuntimeError(
                "SQLAlchemy is required for connection pooling. "
                "Install it with: pip install sqlalchemy"
            )
        except Exception as e:
            raise RuntimeError(
                f"Failed to create connection pool for "
                f"{self._connection_param.jdbc_url}: {e}"
            ) from e

    def _build_sqlalchemy_url(self) -> str:
        """Build a SQLAlchemy connection URL from connection parameters.

        Translates JDBC-style URLs to SQLAlchemy dialect URLs.

        Returns:
            SQLAlchemy-compatible connection URL.
        """
        param = self._connection_param
        db_type = self._db_type

        # Extract host and port from address
        address = param.address
        for prefix in ("jdbc:mysql://", "jdbc:postgresql://"):
            address = address.replace(prefix, "")

        if db_type == DbType.MYSQL:
            return f"mysql+mysqlconnector://{param.user}@{address}/{param.database}"
        elif db_type == DbType.POSTGRESQL:
            return f"postgresql+psycopg2://{param.user}@{address}/{param.database}"
        else:
            # Generic fallback
            dialect = db_type.value.lower()
            return f"{dialect}://{param.user}@{address}/{param.database}"

    def _get_connect_args(self, decoded_password: str) -> dict[str, Any]:
        """Build driver-specific connection arguments.

        Args:
            decoded_password: Decoded database password.

        Returns:
            Dictionary of connection arguments for the driver.
        """
        args: dict[str, Any] = {"password": decoded_password}

        if self._db_type == DbType.MYSQL:
            args["allow_local_infile"] = False

        return args

    def get_connection(self) -> Any:
        """Obtain a connection from the pool.

        Returns:
            A database connection from the pool.

        Raises:
            RuntimeError: If the pool has not been initialized.
        """
        if self._engine is None:
            raise RuntimeError("Connection pool is not initialized")
        return self._engine.connect()

    def get_pool_status(self) -> dict[str, Any]:
        """Get current connection pool statistics.

        Returns:
            Dictionary with pool size, checked-out connections,
            overflow count, and checked-in connections.
        """
        if self._engine is None:
            return {"status": "not_initialized"}

        pool = self._engine.pool
        return {
            "pool_size": pool.size(),
            "checked_out": pool.checkedout(),
            "overflow": pool.overflow(),
            "checked_in": pool.checkedin(),
            "status": "active",
        }

    def close(self) -> None:
        """Shut down the connection pool and release all connections.

        Disposes the SQLAlchemy engine, which closes all pooled connections.
        Mirrors BasePooledDataSourceClient.close() -> HikariDataSource.close()
        """
        if self._engine is not None:
            self._engine.dispose()
            logger.info(
                "Connection pool closed for %s",
                self._connection_param.jdbc_url,
            )
            self._engine = None
