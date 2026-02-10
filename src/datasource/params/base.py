"""
Base parameter models for datasource configuration.

Mirrors DolphinScheduler's BaseDataSourceParamDTO and BaseConnectionParam,
providing typed containers for connection metadata that flow through
the configuration -> validation -> connection lifecycle.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class DbType(str, Enum):
    """Supported database types.

    Each type maps to a specific processor, driver, JDBC URL format,
    and validation query. Matches DolphinScheduler's DbType enum.
    """

    MYSQL = "MYSQL"
    POSTGRESQL = "POSTGRESQL"
    HIVE = "HIVE"
    SPARK = "SPARK"
    CLICKHOUSE = "CLICKHOUSE"
    ORACLE = "ORACLE"
    SQLSERVER = "SQLSERVER"
    DB2 = "DB2"
    PRESTO = "PRESTO"
    TRINO = "TRINO"
    REDSHIFT = "REDSHIFT"
    DATABEND = "DATABEND"
    SNOWFLAKE = "SNOWFLAKE"
    VERTICA = "VERTICA"
    HANA = "HANA"
    DAMENG = "DAMENG"
    OCEANBASE = "OCEANBASE"
    STARROCKS = "STARROCKS"
    DORIS = "DORIS"


@dataclass
class BaseDataSourceParamDTO:
    """User-submitted datasource parameters from the API layer.

    This DTO carries plaintext credentials and user-provided configuration.
    Passwords are encoded during the transformation to ConnectionParam.

    Mirrors: dolphinscheduler-datasource-api BaseDataSourceParamDTO.java

    Args:
        name: Human-readable datasource name.
        host: Database host (comma-separated for multi-host setups).
        port: Database port number.
        database: Database/schema name.
        user_name: Database username.
        password: Database password (plaintext at this layer).
        db_type: Database type enum value.
        other: Additional connection properties as key-value pairs.
        note: Optional description or notes.
        id: Optional datasource record ID (set after persistence).
    """

    name: str
    host: str
    port: int
    database: str
    user_name: str
    password: str
    db_type: DbType
    other: dict[str, str] = field(default_factory=dict)
    note: str = ""
    id: Optional[int] = None

    def set_host_and_port_by_address(self, address: str) -> None:
        """Extract host and port from a JDBC-style address string.

        Handles multiple comma-separated hosts. Sets self.host to all hosts
        and self.port to the port from the first host entry.

        Args:
            address: Address in format "jdbc:type://host1:port1,host2:port2"

        Raises:
            ValueError: If address format is invalid.
        """
        match = re.search(r"//(.+?)(?:/|$)", address)
        if not match:
            raise ValueError(f"Cannot parse host from address: {address}")

        host_port_str = match.group(1)
        hosts = []
        port = None

        for part in host_port_str.split(","):
            part = part.strip()
            if ":" in part:
                h, p = part.rsplit(":", 1)
                hosts.append(h)
                if port is None:
                    try:
                        port = int(p)
                    except ValueError:
                        hosts[-1] = part
            else:
                hosts.append(part)

        self.host = ",".join(hosts)
        if port is not None:
            self.port = port

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON transport."""
        return {
            "id": self.id,
            "name": self.name,
            "host": self.host,
            "port": self.port,
            "database": self.database,
            "userName": self.user_name,
            "password": self.password,
            "dbType": self.db_type.value,
            "other": self.other,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BaseDataSourceParamDTO:
        """Deserialize from dictionary."""
        return cls(
            id=data.get("id"),
            name=data.get("name", ""),
            host=data.get("host", ""),
            port=data.get("port", 0),
            database=data.get("database", ""),
            user_name=data.get("userName", ""),
            password=data.get("password", ""),
            db_type=DbType(data.get("dbType", "MYSQL")),
            other=data.get("other", {}),
            note=data.get("note", ""),
        )

    @classmethod
    def from_json(cls, json_str: str) -> BaseDataSourceParamDTO:
        """Deserialize from JSON string."""
        return cls.from_dict(json.loads(json_str))


@dataclass
class BaseConnectionParam:
    """Internal connection parameters after validation and transformation.

    Contains the resolved JDBC URL, encoded credentials, and driver
    information needed to establish a database connection. Passwords
    are encoded at this layer.

    Mirrors: dolphinscheduler-spi BaseConnectionParam.java

    Args:
        user: Database username.
        password: Encoded database password.
        address: JDBC address without database (e.g., "jdbc:mysql://host:port").
        database: Database/schema name.
        jdbc_url: Complete JDBC URL.
        driver_class_name: Fully qualified JDBC driver class.
        validation_query: SQL query for connection health checks.
        other: Additional connection properties.
    """

    user: str
    password: str
    address: str
    database: str
    jdbc_url: str
    driver_class_name: str
    validation_query: str
    other: dict[str, str] = field(default_factory=dict)

    def get_unique_id(self, db_type: DbType) -> str:
        """Generate a unique identifier for cache keying.

        Format matches DolphinScheduler's: "{DbType}@{user}@{password}@{jdbcUrl}"

        Args:
            db_type: Database type for this connection.

        Returns:
            Unique string identifier for this connection configuration.
        """
        return f"{db_type.value}@{self.user}@{self.password}@{self.jdbc_url}"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "user": self.user,
            "password": self.password,
            "address": self.address,
            "database": self.database,
            "jdbcUrl": self.jdbc_url,
            "driverClassName": self.driver_class_name,
            "validationQuery": self.validation_query,
            "other": self.other,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BaseConnectionParam:
        """Deserialize from dictionary."""
        return cls(
            user=data.get("user", ""),
            password=data.get("password", ""),
            address=data.get("address", ""),
            database=data.get("database", ""),
            jdbc_url=data.get("jdbcUrl", ""),
            driver_class_name=data.get("driverClassName", ""),
            validation_query=data.get("validationQuery", ""),
            other=data.get("other", {}),
        )
