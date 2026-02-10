"""
Abstract base class for datasource processors.

Each database type (MySQL, PostgreSQL, etc.) has a concrete processor that
handles parameter validation, connection URL construction, and driver-specific
configuration. This mirrors DolphinScheduler's DataSourceProcessor interface
and AbstractDataSourceProcessor base class.
"""

from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from typing import Any, Optional

from src.datasource.params.base import BaseConnectionParam, BaseDataSourceParamDTO, DbType

logger = logging.getLogger(__name__)

# Validation patterns matching DolphinScheduler's AbstractDataSourceProcessor
_IPV4_HOST_PATTERN = re.compile(r"^[a-zA-Z0-9_\-.,]+$")
_IPV6_HOST_PATTERN = re.compile(r"^[a-zA-Z0-9_\-.:[\],]+$")
_DATABASE_PATTERN = re.compile(r"^[a-zA-Z0-9_\-.]+$")
_PARAM_KEY_PATTERN = re.compile(r"^[a-zA-Z0-9\-_/@.:]+$")

# Dangerous connection parameter keys that must be blocked.
# These can enable file reads, deserialization attacks, or other exploits.
MALICIOUS_PARAM_KEYS = frozenset({
    "allowLoadLocalInfile",
    "autoDeserialize",
    "allowLocalInfile",
    "allowUrlInLocalInfile",
})


class DataSourceProcessor(ABC):
    """Interface for database-type-specific datasource processors.

    Processors handle the full lifecycle of datasource parameter management:
    - Deserializing user input into typed DTOs
    - Validating parameters against security rules
    - Constructing connection parameters with JDBC URLs
    - Creating direct database connections
    - Testing connectivity

    Mirrors: DataSourceProcessor.java and AbstractDataSourceProcessor.java
    """

    @abstractmethod
    def get_db_type(self) -> DbType:
        """Return the database type this processor handles."""

    @abstractmethod
    def get_driver_class(self) -> str:
        """Return the fully qualified JDBC/DBAPI driver class or module name."""

    @abstractmethod
    def get_validation_query(self) -> str:
        """Return the SQL query used for connection health checks."""

    @abstractmethod
    def get_default_port(self) -> int:
        """Return the default port for this database type."""

    @abstractmethod
    def build_jdbc_url(self, connection_param: BaseConnectionParam) -> str:
        """Build the complete connection URL from connection parameters.

        Args:
            connection_param: Resolved connection parameters.

        Returns:
            Complete JDBC/connection URL string.
        """

    @abstractmethod
    def build_address(self, host: str, port: int) -> str:
        """Build the address component (without database name).

        Args:
            host: Database host (may be comma-separated for multi-host).
            port: Database port.

        Returns:
            Address string (e.g., "jdbc:mysql://host:port").
        """

    @abstractmethod
    def get_connection(self, connection_param: BaseConnectionParam) -> Any:
        """Create a direct database connection.

        Args:
            connection_param: Resolved connection parameters.

        Returns:
            A database connection object.

        Raises:
            ConnectionError: If connection cannot be established.
        """

    def cast_datasource_param_dto(self, param_json: str) -> BaseDataSourceParamDTO:
        """Deserialize JSON parameters into a typed DTO.

        Args:
            param_json: JSON string with datasource parameters.

        Returns:
            Populated BaseDataSourceParamDTO instance.
        """
        return BaseDataSourceParamDTO.from_json(param_json)

    def create_connection_params(
        self, param_dto: BaseDataSourceParamDTO
    ) -> BaseConnectionParam:
        """Transform a validated DTO into internal connection parameters.

        Encodes the password and constructs the JDBC URL.

        Args:
            param_dto: Validated datasource parameter DTO.

        Returns:
            BaseConnectionParam with encoded credentials and resolved URL.
        """
        from src.utils.password import PasswordUtils

        address = self.build_address(param_dto.host, param_dto.port)
        jdbc_url = f"{address}/{param_dto.database}"

        return BaseConnectionParam(
            user=param_dto.user_name,
            password=PasswordUtils.encode_password(param_dto.password),
            address=address,
            database=param_dto.database,
            jdbc_url=jdbc_url,
            driver_class_name=self.get_driver_class(),
            validation_query=self.get_validation_query(),
            other=param_dto.other.copy() if param_dto.other else {},
        )

    def check_datasource_param(self, param_dto: BaseDataSourceParamDTO) -> None:
        """Validate datasource parameters against security and format rules.

        Checks host format, database name format, and filters dangerous
        connection properties. Mirrors AbstractDataSourceProcessor.checkDatasourceParam.

        Args:
            param_dto: Parameters to validate.

        Raises:
            ValueError: If any parameter fails validation.
        """
        self._check_host(param_dto.host)
        self._check_database(param_dto.database)
        if param_dto.other:
            self._check_other(param_dto.other)

    def check_connectivity(self, connection_param: BaseConnectionParam) -> bool:
        """Test whether a connection can be established.

        Creates a connection and immediately closes it. Used for
        pre-save validation of datasource configurations.

        Args:
            connection_param: Connection parameters to test.

        Returns:
            True if connection succeeds, False otherwise.
        """
        try:
            conn = self.get_connection(connection_param)
            if hasattr(conn, "close"):
                conn.close()
            logger.info(
                "Connectivity check passed for %s", connection_param.jdbc_url
            )
            return True
        except Exception:
            logger.error(
                "Connectivity check failed for %s",
                connection_param.jdbc_url,
                exc_info=True,
            )
            return False

    def get_datasource_unique_id(
        self, connection_param: BaseConnectionParam, db_type: DbType
    ) -> str:
        """Generate a unique cache key for this datasource configuration.

        Format: "{DbType}@{user}@{encodedPassword}@{jdbcUrl}"

        Args:
            connection_param: Connection parameters.
            db_type: Database type.

        Returns:
            Unique string identifier.
        """
        return connection_param.get_unique_id(db_type)

    def split_and_remove_comment(self, sql: str) -> list[str]:
        """Remove SQL comments and split into individual statements.

        Uses simple regex-based parsing. In DolphinScheduler, this delegates
        to Druid's SQLParserUtils for database-aware parsing.

        Args:
            sql: SQL string, possibly containing multiple statements and comments.

        Returns:
            List of individual SQL statements with comments removed.
        """
        # Remove single-line comments
        cleaned = re.sub(r"--[^\n]*", "", sql)
        # Remove multi-line comments
        cleaned = re.sub(r"/\*.*?\*/", "", cleaned, flags=re.DOTALL)
        # Split on semicolons and filter empty statements
        statements = [s.strip() for s in cleaned.split(";") if s.strip()]
        return statements

    @staticmethod
    def _check_host(host: str) -> None:
        """Validate hostname/IP format.

        Args:
            host: Hostname or IP address string.

        Raises:
            ValueError: If host format is invalid.
        """
        if not host:
            raise ValueError("Host cannot be empty")
        if not (_IPV4_HOST_PATTERN.match(host) or _IPV6_HOST_PATTERN.match(host)):
            raise ValueError(
                f"Invalid host format: '{host}'. "
                "Only alphanumeric characters, hyphens, underscores, "
                "dots, colons (IPv6), and brackets are allowed."
            )

    @staticmethod
    def _check_database(database: str) -> None:
        """Validate database name format.

        Args:
            database: Database/schema name.

        Raises:
            ValueError: If database name format is invalid.
        """
        if not database:
            raise ValueError("Database name cannot be empty")
        if not _DATABASE_PATTERN.match(database):
            raise ValueError(
                f"Invalid database name: '{database}'. "
                "Only alphanumeric characters, underscores, hyphens, "
                "and dots are allowed."
            )

    @staticmethod
    def _check_other(other: dict[str, str]) -> None:
        """Validate additional connection parameters.

        Blocks known dangerous parameter keys and validates key format.

        Args:
            other: Additional connection properties.

        Raises:
            ValueError: If any parameter key is malicious or invalid.
        """
        for key in other:
            lower_key = key.lower()
            for malicious_key in MALICIOUS_PARAM_KEYS:
                if malicious_key.lower() in lower_key:
                    raise ValueError(
                        f"Dangerous connection parameter detected: '{key}'. "
                        f"Parameters containing '{malicious_key}' are blocked "
                        "for security reasons."
                    )
            if not _PARAM_KEY_PATTERN.match(key):
                raise ValueError(
                    f"Invalid parameter key format: '{key}'. "
                    "Only alphanumeric characters, hyphens, underscores, "
                    "slashes, @, dots, and colons are allowed."
                )
