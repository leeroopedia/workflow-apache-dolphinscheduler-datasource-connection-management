"""Datasource processor plugins."""

from src.datasource.processors.base import DataSourceProcessor
from src.datasource.processors.registry import DataSourceProcessorManager
from src.datasource.processors.mysql import MySQLDataSourceProcessor
from src.datasource.processors.postgresql import PostgreSQLDataSourceProcessor

__all__ = [
    "DataSourceProcessor",
    "DataSourceProcessorManager",
    "MySQLDataSourceProcessor",
    "PostgreSQLDataSourceProcessor",
]
