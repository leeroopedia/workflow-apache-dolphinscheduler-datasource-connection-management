"""Datasource management package."""

from src.datasource.processors.base import DataSourceProcessor
from src.datasource.processors.registry import DataSourceProcessorManager
from src.datasource.clients.adhoc import AdHocDataSourceClient
from src.datasource.clients.pooled import PooledDataSourceClient
from src.datasource.client_provider import DataSourceClientProvider

__all__ = [
    "DataSourceProcessor",
    "DataSourceProcessorManager",
    "AdHocDataSourceClient",
    "PooledDataSourceClient",
    "DataSourceClientProvider",
]
