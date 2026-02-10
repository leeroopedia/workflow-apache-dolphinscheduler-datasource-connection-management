"""
MySQL datasource processor.

Handles MySQL-specific parameter validation, JDBC URL construction,
and connection creation with security hardening against known MySQL
attack vectors (e.g., autoDeserialize gadget chains, local file reads).

Mirrors: MySQLDataSourceProcessor.java
"""

from __future__ import annotations

import logging
from typing import Any

from src.datasource.params.base import BaseConnectionParam, DbType
from src.datasource.processors.base import DataSourceProcessor

logger = logging.getLogger(__name__)

# MySQL-specific dangerous properties that are force-disabled.
_MYSQL_BLOCKED_PROPERTIES = {
    "autoDeserialize": "false",
    "allowLoadLocalInfile": "false",
    "allowLocalInfile": "false",
    "allowUrlInLocalInfile": "false",
}


class MySQLDataSourceProcessor(DataSourceProcessor):
    """Processor for MySQL datasource connections.

    Supports MySQL 5.7+ and MySQL 8.x with the mysql-connector-python driver.
    Applies security hardening to block known MySQL exploit vectors.
    """

    def get_db_type(self) -> DbType:
        return DbType.MYSQL

    def get_driver_class(self) -> str:
        return "mysql.connector"

    def get_validation_query(self) -> str:
        return "SELECT 1"

    def get_default_port(self) -> int:
        return 3306

    def build_address(self, host: str, port: int) -> str:
        """Build MySQL address component.

        Args:
            host: MySQL host (comma-separated for multi-host).
            port: MySQL port.

        Returns:
            Address like "jdbc:mysql://host:port".
        """
        return f"jdbc:mysql://{host}:{port}"

    def build_jdbc_url(self, connection_param: BaseConnectionParam) -> str:
        """Build MySQL JDBC URL with optional query parameters.

        Args:
            connection_param: Resolved connection parameters.

        Returns:
            Complete MySQL connection URL.
        """
        url = connection_param.jdbc_url
        safe_other = self._get_safe_properties(connection_param.other)
        if safe_other:
            params = "&".join(f"{k}={v}" for k, v in safe_other.items())
            url = f"{url}?{params}"
        return url

    def get_connection(self, connection_param: BaseConnectionParam) -> Any:
        """Create a direct MySQL connection with security hardening.

        Force-disables dangerous MySQL connection properties regardless
        of user configuration.

        Args:
            connection_param: Connection parameters.

        Returns:
            mysql.connector connection object.

        Raises:
            ConnectionError: If connection fails.
        """
        try:
            import mysql.connector

            from src.utils.password import PasswordUtils

            decoded_password = PasswordUtils.decode_password(connection_param.password)

            # Sanitize credentials against MySQL gadget chains
            user = connection_param.user.replace("autoDeserialize", "")
            password = decoded_password.replace("autoDeserialize", "")

            hosts = connection_param.address.replace("jdbc:mysql://", "")
            host_part = hosts.split(",")[0]
            if ":" in host_part:
                host, port_str = host_part.rsplit(":", 1)
                port = int(port_str)
            else:
                host = host_part
                port = self.get_default_port()

            config = {
                "host": host,
                "port": port,
                "user": user,
                "password": password,
                "database": connection_param.database,
                "connect_timeout": 30,
                # Security: force-disable dangerous options
                "allow_local_infile": False,
            }

            # Apply safe user-provided properties
            safe_props = self._get_safe_properties(connection_param.other)
            for key, value in safe_props.items():
                if key not in config:
                    config[key] = value

            conn = mysql.connector.connect(**config)
            logger.info("MySQL connection established to %s:%d", host, port)
            return conn

        except ImportError:
            raise ConnectionError(
                "mysql-connector-python is required for MySQL connections. "
                "Install it with: pip install mysql-connector-python"
            )
        except Exception as e:
            raise ConnectionError(f"Failed to connect to MySQL: {e}") from e

    @staticmethod
    def _get_safe_properties(other: dict[str, str]) -> dict[str, str]:
        """Filter connection properties, removing dangerous keys.

        Args:
            other: User-provided connection properties.

        Returns:
            Filtered properties with dangerous keys removed and
            security-critical keys force-set.
        """
        safe = {}
        if other:
            for key, value in other.items():
                key_lower = key.lower()
                is_blocked = any(
                    blocked.lower() in key_lower
                    for blocked in _MYSQL_BLOCKED_PROPERTIES
                )
                if not is_blocked:
                    safe[key] = value

        # Force-set security properties
        safe.update(_MYSQL_BLOCKED_PROPERTIES)
        return safe
