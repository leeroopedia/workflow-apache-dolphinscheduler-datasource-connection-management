"""
Datasource processor registration and discovery.

Manages the registry of available DataSourceProcessor implementations,
analogous to DolphinScheduler's DataSourceProcessorManager which uses
Java SPI (ServiceLoader) for plugin discovery.

In this Python implementation, processors are registered explicitly
rather than via SPI, but the registry pattern is the same.
"""

from __future__ import annotations

import logging
from typing import Optional

from src.datasource.params.base import DbType
from src.datasource.processors.base import DataSourceProcessor

logger = logging.getLogger(__name__)


class DataSourceProcessorManager:
    """Registry for datasource processors.

    Discovers and manages DataSourceProcessor instances. Each database type
    can have exactly one registered processor.

    Mirrors: DataSourceProcessorManager.java

    Usage:
        manager = DataSourceProcessorManager()
        manager.install_processors()
        processor = manager.get_processor(DbType.MYSQL)
    """

    def __init__(self) -> None:
        self._processors: dict[str, DataSourceProcessor] = {}
        self._installed = False

    def install_processors(self) -> None:
        """Discover and register all available datasource processors.

        Imports and instantiates all known processor classes. In DolphinScheduler
        this uses Java ServiceLoader; here we use explicit imports.

        This method is idempotent - calling it multiple times has no additional effect.
        """
        if self._installed:
            return

        from src.datasource.processors.mysql import MySQLDataSourceProcessor
        from src.datasource.processors.postgresql import PostgreSQLDataSourceProcessor

        processors = [
            MySQLDataSourceProcessor(),
            PostgreSQLDataSourceProcessor(),
        ]

        for processor in processors:
            db_type_name = processor.get_db_type().value
            if db_type_name in self._processors:
                logger.warning(
                    "Duplicate processor for type '%s', skipping", db_type_name
                )
                continue
            self._processors[db_type_name] = processor
            logger.info("Registered datasource processor: %s", db_type_name)

        self._installed = True
        logger.info(
            "Installed %d datasource processors: %s",
            len(self._processors),
            list(self._processors.keys()),
        )

    def get_processor(self, db_type: DbType) -> Optional[DataSourceProcessor]:
        """Retrieve the processor for a given database type.

        Args:
            db_type: Database type to look up.

        Returns:
            The registered processor, or None if not found.
        """
        if not self._installed:
            self.install_processors()
        return self._processors.get(db_type.value)

    def get_processor_map(self) -> dict[str, DataSourceProcessor]:
        """Return an immutable view of all registered processors.

        Returns:
            Dictionary mapping database type names to processor instances.
        """
        if not self._installed:
            self.install_processors()
        return dict(self._processors)

    def register_processor(self, processor: DataSourceProcessor) -> None:
        """Manually register a custom processor.

        Useful for extending the system with custom database types
        without modifying the install_processors method.

        Args:
            processor: Processor instance to register.

        Raises:
            ValueError: If a processor for this type is already registered.
        """
        db_type_name = processor.get_db_type().value
        if db_type_name in self._processors:
            raise ValueError(
                f"Processor already registered for type '{db_type_name}'"
            )
        self._processors[db_type_name] = processor
        logger.info("Registered custom datasource processor: %s", db_type_name)


# Module-level singleton for convenience
_default_manager: Optional[DataSourceProcessorManager] = None


def get_default_manager() -> DataSourceProcessorManager:
    """Get the default processor manager singleton.

    Returns:
        The module-level DataSourceProcessorManager instance.
    """
    global _default_manager
    if _default_manager is None:
        _default_manager = DataSourceProcessorManager()
        _default_manager.install_processors()
    return _default_manager
