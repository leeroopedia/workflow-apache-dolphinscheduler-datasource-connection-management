"""
Facade utilities for common datasource operations.

Provides a simplified API for parameter validation, connection creation,
and SQL processing. Delegates to the appropriate DataSourceProcessor
based on the database type.

Mirrors: DataSourceUtils.java
"""

from __future__ import annotations

import json
import logging
from typing import Any

from src.datasource.params.base import BaseConnectionParam, BaseDataSourceParamDTO, DbType
from src.datasource.processors.registry import get_default_manager

logger = logging.getLogger(__name__)


class DataSourceUtils:
    """Utility facade for datasource operations.

    Provides static methods that look up the correct DataSourceProcessor
    and delegate database-type-specific operations.

    Usage:
        # Validate parameters
        DataSourceUtils.check_datasource_param(param_dto)

        # Build connection params from DTO
        conn_param = DataSourceUtils.build_connection_params(param_dto)

        # Get a connection
        conn = DataSourceUtils.get_connection(DbType.MYSQL, conn_param)

        # Parse SQL
        statements = DataSourceUtils.split_sql("SELECT 1; SELECT 2;")
    """

    @staticmethod
    def check_datasource_param(param_dto: BaseDataSourceParamDTO) -> None:
        """Validate datasource parameters through the appropriate processor.

        Args:
            param_dto: Parameters to validate.

        Raises:
            ValueError: If validation fails.
            RuntimeError: If no processor exists for the database type.
        """
        processor = DataSourceUtils._get_processor(param_dto.db_type)
        processor.check_datasource_param(param_dto)
        logger.info("Parameter validation passed for %s", param_dto.db_type.value)

    @staticmethod
    def build_connection_params(
        param_dto: BaseDataSourceParamDTO,
    ) -> BaseConnectionParam:
        """Transform a parameter DTO into internal connection parameters.

        Encodes the password and constructs the JDBC URL.

        Args:
            param_dto: Validated datasource parameter DTO.

        Returns:
            BaseConnectionParam ready for connection creation.

        Raises:
            RuntimeError: If no processor exists for the database type.
        """
        processor = DataSourceUtils._get_processor(param_dto.db_type)
        return processor.create_connection_params(param_dto)

    @staticmethod
    def build_connection_params_from_json(
        db_type: DbType, json_str: str
    ) -> BaseConnectionParam:
        """Deserialize connection parameters from a JSON string.

        Args:
            db_type: Database type.
            json_str: JSON string with connection parameter data.

        Returns:
            BaseConnectionParam instance.
        """
        data = json.loads(json_str)
        return BaseConnectionParam.from_dict(data)

    @staticmethod
    def get_connection(db_type: DbType, connection_param: BaseConnectionParam) -> Any:
        """Get a direct database connection.

        Args:
            db_type: Database type.
            connection_param: Resolved connection parameters.

        Returns:
            A database connection object.

        Raises:
            RuntimeError: If connection fails or no processor exists.
        """
        processor = DataSourceUtils._get_processor(db_type)
        try:
            return processor.get_connection(connection_param)
        except Exception as e:
            raise RuntimeError(
                f"Failed to get connection for {db_type.value}: {e}"
            ) from e

    @staticmethod
    def check_connectivity(
        db_type: DbType, connection_param: BaseConnectionParam
    ) -> bool:
        """Test whether a connection can be established.

        Args:
            db_type: Database type.
            connection_param: Connection parameters to test.

        Returns:
            True if connection succeeds, False otherwise.
        """
        processor = DataSourceUtils._get_processor(db_type)
        return processor.check_connectivity(connection_param)

    @staticmethod
    def get_jdbc_url(db_type: DbType, connection_param: BaseConnectionParam) -> str:
        """Get the complete JDBC URL including query parameters.

        Args:
            db_type: Database type.
            connection_param: Connection parameters.

        Returns:
            Complete JDBC URL string.
        """
        processor = DataSourceUtils._get_processor(db_type)
        return processor.build_jdbc_url(connection_param)

    @staticmethod
    def get_driver(db_type: DbType) -> str:
        """Get the driver class/module name for a database type.

        Args:
            db_type: Database type.

        Returns:
            Driver class or module name string.
        """
        processor = DataSourceUtils._get_processor(db_type)
        return processor.get_driver_class()

    @staticmethod
    def get_datasource_unique_id(
        connection_param: BaseConnectionParam, db_type: DbType
    ) -> str:
        """Get the unique cache key for a datasource configuration.

        Args:
            connection_param: Connection parameters.
            db_type: Database type.

        Returns:
            Unique identifier string.
        """
        return connection_param.get_unique_id(db_type)

    @staticmethod
    def split_sql(sql: str, db_type: DbType = DbType.MYSQL) -> list[str]:
        """Remove comments and split SQL into individual statements.

        Args:
            sql: SQL string, possibly multi-statement with comments.
            db_type: Database type for type-specific parsing.

        Returns:
            List of individual SQL statements.
        """
        processor = DataSourceUtils._get_processor(db_type)
        return processor.split_and_remove_comment(sql)

    @staticmethod
    def build_datasource_param(param_json: str) -> BaseDataSourceParamDTO:
        """Parse a generic datasource parameter JSON string.

        Extracts the dbType field and creates the appropriate DTO.

        Args:
            param_json: JSON string with datasource parameters.

        Returns:
            Populated BaseDataSourceParamDTO instance.
        """
        data = json.loads(param_json)
        return BaseDataSourceParamDTO.from_dict(data)

    @staticmethod
    def _get_processor(db_type: DbType):
        """Look up the processor for a database type.

        Args:
            db_type: Database type.

        Returns:
            DataSourceProcessor instance.

        Raises:
            RuntimeError: If no processor is registered.
        """
        manager = get_default_manager()
        processor = manager.get_processor(db_type)
        if processor is None:
            raise RuntimeError(
                f"No datasource processor registered for type: {db_type.value}. "
                f"Available types: {list(manager.get_processor_map().keys())}"
            )
        return processor
