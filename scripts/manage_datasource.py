#!/usr/bin/env python3
"""
Datasource Connection Management CLI.

End-to-end tool for configuring, validating, and managing database
connections following the DolphinScheduler datasource lifecycle:

  1. Configure datasource parameters
  2. Validate and transform parameters
  3. Test connectivity
  4. Establish connection pool
  5. Execute queries
  6. Monitor connection lifecycle

Usage:
    # Configure and test a MySQL datasource
    python scripts/manage_datasource.py configure \\
        --db-type MYSQL --host localhost --port 3306 \\
        --database mydb --user root --password secret

    # Test connectivity for a datasource
    python scripts/manage_datasource.py test \\
        --db-type MYSQL --host localhost --port 3306 \\
        --database mydb --user root --password secret

    # Execute a SQL query
    python scripts/manage_datasource.py query \\
        --db-type MYSQL --host localhost --port 3306 \\
        --database mydb --user root --password secret \\
        --sql "SELECT 1"

    # Load datasources from config file
    python scripts/manage_datasource.py configure --config config/datasource_config.yaml

    # Show help
    python scripts/manage_datasource.py --help
"""

import argparse
import json
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.datasource.client_provider import DataSourceClientProvider
from src.datasource.params.base import BaseConnectionParam, BaseDataSourceParamDTO, DbType
from src.datasource.processors.registry import get_default_manager
from src.utils.datasource_utils import DataSourceUtils

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def cmd_configure(args: argparse.Namespace) -> None:
    """Configure a datasource: validate parameters and build connection params."""
    if args.config:
        _configure_from_file(args.config)
        return

    param_dto = _build_param_dto(args)

    logger.info("Step 1: Configuring datasource parameters for %s", args.db_type)
    print(f"\nDatasource Configuration:")
    print(f"  Type:     {param_dto.db_type.value}")
    print(f"  Host:     {param_dto.host}")
    print(f"  Port:     {param_dto.port}")
    print(f"  Database: {param_dto.database}")
    print(f"  User:     {param_dto.user_name}")

    logger.info("Step 2: Validating and transforming parameters")
    DataSourceUtils.check_datasource_param(param_dto)
    connection_param = DataSourceUtils.build_connection_params(param_dto)

    print(f"\nConnection Parameters (validated):")
    print(f"  JDBC URL: {connection_param.jdbc_url}")
    print(f"  Driver:   {connection_param.driver_class_name}")
    print(f"  Query:    {connection_param.validation_query}")
    print(f"  UniqueID: {connection_param.get_unique_id(param_dto.db_type)[:60]}...")
    print(f"\nConfiguration successful.")


def cmd_test(args: argparse.Namespace) -> None:
    """Test connectivity to a datasource."""
    param_dto = _build_param_dto(args)

    logger.info("Step 1-2: Configuring and validating parameters")
    DataSourceUtils.check_datasource_param(param_dto)
    connection_param = DataSourceUtils.build_connection_params(param_dto)

    logger.info("Step 3: Testing connection (ad-hoc, non-pooled)")
    success = DataSourceUtils.check_connectivity(param_dto.db_type, connection_param)

    if success:
        print(f"\nConnectivity test PASSED for {param_dto.db_type.value}")
        print(f"  URL: {connection_param.jdbc_url}")
    else:
        print(f"\nConnectivity test FAILED for {param_dto.db_type.value}")
        print(f"  URL: {connection_param.jdbc_url}")
        print("  Check host, port, credentials, and network access.")
        sys.exit(1)


def cmd_query(args: argparse.Namespace) -> None:
    """Execute a SQL query through a pooled connection."""
    param_dto = _build_param_dto(args)

    logger.info("Steps 1-2: Configure and validate")
    DataSourceUtils.check_datasource_param(param_dto)
    connection_param = DataSourceUtils.build_connection_params(param_dto)

    logger.info("Step 4: Establishing connection pool")
    provider = DataSourceClientProvider()

    try:
        client = provider.get_pooled_client(param_dto.db_type, connection_param)
        print(f"\nPool Status: {json.dumps(client.get_pool_status(), indent=2)}")

        logger.info("Step 5: Executing query through pooled connection")
        # Parse SQL statements
        statements = DataSourceUtils.split_sql(args.sql, param_dto.db_type)
        print(f"\nParsed {len(statements)} statement(s)")

        for i, stmt in enumerate(statements):
            print(f"\n--- Statement {i + 1} ---")
            print(f"SQL: {stmt}")

            conn = client.get_connection()
            try:
                result = conn.execute(stmt)  # type: ignore[arg-type]
                if result.returns_rows:
                    rows = result.fetchall()
                    print(f"Rows returned: {len(rows)}")
                    for row in rows[:10]:
                        print(f"  {row}")
                    if len(rows) > 10:
                        print(f"  ... and {len(rows) - 10} more rows")
                else:
                    print(f"Rows affected: {result.rowcount}")
            finally:
                conn.close()

    finally:
        logger.info("Step 6: Cleaning up connection lifecycle")
        cache_stats = provider.get_cache_stats()
        print(f"\nCache Stats: {json.dumps(cache_stats, indent=2)}")
        provider.close()


def cmd_info(args: argparse.Namespace) -> None:
    """Show information about registered datasource processors."""
    manager = get_default_manager()
    processors = manager.get_processor_map()

    print(f"\nRegistered Datasource Processors ({len(processors)}):")
    print("-" * 60)
    for name, proc in sorted(processors.items()):
        print(f"\n  {name}:")
        print(f"    Driver:           {proc.get_driver_class()}")
        print(f"    Default Port:     {proc.get_default_port()}")
        print(f"    Validation Query: {proc.get_validation_query()}")


def _build_param_dto(args: argparse.Namespace) -> BaseDataSourceParamDTO:
    """Build a parameter DTO from CLI arguments."""
    db_type = DbType(args.db_type.upper())
    return BaseDataSourceParamDTO(
        name=getattr(args, "name", f"{db_type.value} datasource"),
        host=args.host,
        port=args.port,
        database=args.database,
        user_name=args.user,
        password=args.password,
        db_type=db_type,
        other=_parse_other(getattr(args, "other", None)),
    )


def _parse_other(other_str: str | None) -> dict[str, str]:
    """Parse --other argument as JSON or key=value pairs."""
    if not other_str:
        return {}
    try:
        return json.loads(other_str)
    except json.JSONDecodeError:
        result = {}
        for pair in other_str.split(","):
            if "=" in pair:
                k, v = pair.split("=", 1)
                result[k.strip()] = v.strip()
        return result


def _configure_from_file(config_path: str) -> None:
    """Load datasource configurations from YAML file."""
    try:
        import yaml
    except ImportError:
        print("PyYAML is required for config file support: pip install pyyaml")
        sys.exit(1)

    path = Path(config_path)
    if not path.exists():
        print(f"Config file not found: {config_path}")
        sys.exit(1)

    with open(path) as f:
        config = yaml.safe_load(f)

    datasources = config.get("datasources", {})
    if not datasources:
        print("No datasources found in config file")
        return

    for name, ds_config in datasources.items():
        print(f"\n{'='*60}")
        print(f"Configuring datasource: {name}")
        print(f"{'='*60}")

        param_dto = BaseDataSourceParamDTO(
            name=ds_config.get("name", name),
            host=ds_config["host"],
            port=ds_config["port"],
            database=ds_config["database"],
            user_name=ds_config["user_name"],
            password=ds_config["password"],
            db_type=DbType(ds_config["db_type"]),
            other=ds_config.get("other", {}),
        )

        try:
            DataSourceUtils.check_datasource_param(param_dto)
            connection_param = DataSourceUtils.build_connection_params(param_dto)
            print(f"  Status:   VALID")
            print(f"  JDBC URL: {connection_param.jdbc_url}")
        except ValueError as e:
            print(f"  Status:   INVALID - {e}")


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Shared connection arguments
    conn_args = argparse.ArgumentParser(add_help=False)
    conn_args.add_argument("--db-type", required=True, help="Database type (MYSQL, POSTGRESQL, etc.)")
    conn_args.add_argument("--host", required=True, help="Database host")
    conn_args.add_argument("--port", type=int, required=True, help="Database port")
    conn_args.add_argument("--database", required=True, help="Database name")
    conn_args.add_argument("--user", required=True, help="Database username")
    conn_args.add_argument("--password", required=True, help="Database password")
    conn_args.add_argument("--other", default=None, help="Additional params (JSON or key=value,key=value)")

    # Configure command
    configure_parser = subparsers.add_parser(
        "configure", parents=[conn_args],
        help="Configure and validate a datasource",
    )
    configure_parser.add_argument("--config", help="Path to YAML config file")
    configure_parser.add_argument("--name", help="Datasource name")

    # Test command
    subparsers.add_parser("test", parents=[conn_args], help="Test datasource connectivity")

    # Query command
    query_parser = subparsers.add_parser("query", parents=[conn_args], help="Execute a SQL query")
    query_parser.add_argument("--sql", required=True, help="SQL query to execute")

    # Info command
    subparsers.add_parser("info", help="Show registered datasource processors")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    commands = {
        "configure": cmd_configure,
        "test": cmd_test,
        "query": cmd_query,
        "info": cmd_info,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()
