"""
PostgreSQL datasource processor.

Handles PostgreSQL-specific parameter handling, connection URL construction,
and connection creation using psycopg2.

Mirrors the pattern of MySQLDataSourceProcessor.java adapted for PostgreSQL.
"""

from __future__ import annotations

import logging
from typing import Any

from src.datasource.params.base import BaseConnectionParam, DbType
from src.datasource.processors.base import DataSourceProcessor

logger = logging.getLogger(__name__)


class PostgreSQLDataSourceProcessor(DataSourceProcessor):
    """Processor for PostgreSQL datasource connections.

    Supports PostgreSQL 10+ with the psycopg2 driver.
    """

    def get_db_type(self) -> DbType:
        return DbType.POSTGRESQL

    def get_driver_class(self) -> str:
        return "psycopg2"

    def get_validation_query(self) -> str:
        return "SELECT version()"

    def get_default_port(self) -> int:
        return 5432

    def build_address(self, host: str, port: int) -> str:
        """Build PostgreSQL address component.

        Args:
            host: PostgreSQL host.
            port: PostgreSQL port.

        Returns:
            Address like "jdbc:postgresql://host:port".
        """
        return f"jdbc:postgresql://{host}:{port}"

    def build_jdbc_url(self, connection_param: BaseConnectionParam) -> str:
        """Build PostgreSQL JDBC URL with optional query parameters.

        Args:
            connection_param: Resolved connection parameters.

        Returns:
            Complete PostgreSQL connection URL.
        """
        url = connection_param.jdbc_url
        if connection_param.other:
            params = "&".join(
                f"{k}={v}" for k, v in connection_param.other.items()
            )
            url = f"{url}?{params}"
        return url

    def get_connection(self, connection_param: BaseConnectionParam) -> Any:
        """Create a direct PostgreSQL connection.

        Args:
            connection_param: Connection parameters.

        Returns:
            psycopg2 connection object.

        Raises:
            ConnectionError: If connection fails.
        """
        try:
            import psycopg2

            from src.utils.password import PasswordUtils

            decoded_password = PasswordUtils.decode_password(connection_param.password)

            hosts = connection_param.address.replace("jdbc:postgresql://", "")
            host_part = hosts.split(",")[0]
            if ":" in host_part:
                host, port_str = host_part.rsplit(":", 1)
                port = int(port_str)
            else:
                host = host_part
                port = self.get_default_port()

            conn = psycopg2.connect(
                host=host,
                port=port,
                user=connection_param.user,
                password=decoded_password,
                dbname=connection_param.database,
                connect_timeout=30,
            )
            logger.info("PostgreSQL connection established to %s:%d", host, port)
            return conn

        except ImportError:
            raise ConnectionError(
                "psycopg2 is required for PostgreSQL connections. "
                "Install it with: pip install psycopg2-binary"
            )
        except Exception as e:
            raise ConnectionError(f"Failed to connect to PostgreSQL: {e}") from e
