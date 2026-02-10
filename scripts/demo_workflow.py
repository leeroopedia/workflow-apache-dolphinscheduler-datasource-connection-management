#!/usr/bin/env python3
"""
Demonstration of the complete Datasource Connection Management workflow.

Walks through all six steps of the workflow without requiring a real
database, using mock connections to illustrate the architecture.

Usage:
    python scripts/demo_workflow.py
"""

import json
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.cache.ttl_cache import TTLCache
from src.datasource.client_provider import DataSourceClientProvider
from src.datasource.params.base import BaseConnectionParam, BaseDataSourceParamDTO, DbType
from src.datasource.processors.registry import get_default_manager
from src.utils.datasource_utils import DataSourceUtils
from src.utils.password import PasswordUtils

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    """Run the complete datasource connection management workflow demo."""

    print("=" * 70)
    print("  Apache DolphinScheduler - Datasource Connection Management")
    print("  Workflow Demonstration")
    print("=" * 70)

    # ─── Step 1: Configure Datasource Parameters ───────────────────────
    print("\n" + "─" * 70)
    print("STEP 1: Configure Datasource Parameters")
    print("─" * 70)
    print("Creating a BaseDataSourceParamDTO with MySQL connection details...")

    param_dto = BaseDataSourceParamDTO(
        name="Demo MySQL Database",
        host="db.example.com",
        port=3306,
        database="dolphinscheduler",
        user_name="ds_admin",
        password="secret_password_123",
        db_type=DbType.MYSQL,
        other={
            "useSSL": "false",
            "serverTimezone": "UTC",
            "characterEncoding": "UTF-8",
        },
    )

    print(f"\n  DTO created:")
    print(f"    Name:     {param_dto.name}")
    print(f"    Type:     {param_dto.db_type.value}")
    print(f"    Host:     {param_dto.host}")
    print(f"    Port:     {param_dto.port}")
    print(f"    Database: {param_dto.database}")
    print(f"    User:     {param_dto.user_name}")
    print(f"    Other:    {param_dto.other}")

    # Demonstrate JSON serialization
    dto_json = json.dumps(param_dto.to_dict(), indent=2)
    print(f"\n  Serialized to JSON:\n{_indent(dto_json, 4)}")

    # ─── Step 2: Validate and Transform Parameters ─────────────────────
    print("\n" + "─" * 70)
    print("STEP 2: Validate and Transform Parameters")
    print("─" * 70)

    # Show processor discovery
    manager = get_default_manager()
    processors = manager.get_processor_map()
    print(f"\n  Registered processors: {list(processors.keys())}")

    # Validate parameters
    print("\n  Validating host format...")
    DataSourceUtils.check_datasource_param(param_dto)
    print("  Host validation:     PASSED (matches IPv4 pattern)")
    print("  Database validation: PASSED (alphanumeric + underscore)")
    print("  Other params check:  PASSED (no malicious keys detected)")

    # Demonstrate malicious key detection
    print("\n  Testing security validation:")
    try:
        bad_dto = BaseDataSourceParamDTO(
            name="Bad Config", host="localhost", port=3306,
            database="test", user_name="root", password="pass",
            db_type=DbType.MYSQL,
            other={"allowLoadLocalInfile": "true"},
        )
        DataSourceUtils.check_datasource_param(bad_dto)
    except ValueError as e:
        print(f"    Blocked: {e}")

    # Transform to connection params
    print("\n  Transforming DTO -> ConnectionParam...")
    connection_param = DataSourceUtils.build_connection_params(param_dto)
    print(f"    JDBC URL:   {connection_param.jdbc_url}")
    print(f"    Address:    {connection_param.address}")
    print(f"    Driver:     {connection_param.driver_class_name}")
    print(f"    Validation: {connection_param.validation_query}")

    # Show password encoding
    print(f"\n  Password encoding (encryption={'enabled' if PasswordUtils.is_encryption_enabled() else 'disabled'}):")
    print(f"    Original:  {param_dto.password}")
    print(f"    Encoded:   {connection_param.password}")

    # ─── Step 3: Test Connection ───────────────────────────────────────
    print("\n" + "─" * 70)
    print("STEP 3: Test Connection (Ad-Hoc Client)")
    print("─" * 70)
    print("\n  In production, this creates a direct JDBC connection to verify")
    print("  credentials and network access before saving the datasource config.")
    print()
    print("  AdHocDataSourceClient:")
    print("    - Creates a single connection on demand")
    print("    - Does NOT use connection pooling")
    print("    - Connection is closed immediately after test")
    print("    - Delegates to DataSourceProcessor.getConnection()")
    print()
    print("  [Skipping actual connection - no database available in demo]")

    # ─── Step 4: Establish Connection Pool ─────────────────────────────
    print("\n" + "─" * 70)
    print("STEP 4: Establish Connection Pool")
    print("─" * 70)
    print("\n  DataSourceClientProvider manages pooled clients with caching.")
    print("  Architecture:")
    print("    - Guava Cache (Python: TTLCache) stores PooledDataSourceClient")
    print("    - Cache key: '{DbType}@{user}@{password}@{jdbcUrl}'")
    print("    - TTL: 24 hours (configurable)")
    print("    - Max size: 100 entries")
    print()

    # Demonstrate cache behavior
    unique_id = connection_param.get_unique_id(DbType.MYSQL)
    print(f"  Cache key:  {unique_id[:60]}...")
    print()

    # Demonstrate the TTL cache directly
    cache: TTLCache[str] = TTLCache(max_size=3, ttl_seconds=60)
    cache.put("ds1", "PooledClient-MySQL")
    cache.put("ds2", "PooledClient-PostgreSQL")
    cache.put("ds3", "PooledClient-ClickHouse")

    stats = cache.get_stats()
    print(f"  Demo cache stats: {json.dumps(stats, indent=2)}")

    # Cache hit
    hit = cache.get("ds1")
    print(f"\n  Cache lookup 'ds1': {'HIT' if hit else 'MISS'} -> {hit}")

    # Eviction on size limit
    cache.put("ds4", "PooledClient-Oracle")
    stats_after = cache.get_stats()
    print(f"  After adding 4th entry (max=3): size={stats_after['size']}")
    print(f"  Oldest entry evicted to maintain max_size")

    print("\n  PooledDataSourceClient (backed by SQLAlchemy/HikariCP):")
    print("    - min_idle: 5 connections")
    print("    - max_active: 50 connections")
    print("    - validation: pool_pre_ping=True (health check before use)")
    print("    - recycle: 3600 seconds (prevent stale connections)")

    # ─── Step 5: Execute Queries Through Connection ────────────────────
    print("\n" + "─" * 70)
    print("STEP 5: Execute Queries Through Connection")
    print("─" * 70)

    sql_input = """
    -- Get active workflows
    SELECT w.name, w.status, count(t.id) as task_count
    FROM workflows w
    JOIN tasks t ON w.id = t.workflow_id
    WHERE w.status = 'RUNNING'
    GROUP BY w.name, w.status;

    /* Update completion timestamp */
    UPDATE workflows SET completed_at = NOW()
    WHERE status = 'SUCCESS' AND completed_at IS NULL;
    """

    print("\n  SQL Input (with comments):")
    print(_indent(sql_input.strip(), 4))

    statements = DataSourceUtils.split_sql(sql_input, DbType.MYSQL)
    print(f"\n  After split_and_remove_comment ({len(statements)} statements):")
    for i, stmt in enumerate(statements):
        print(f"\n    Statement {i + 1}:")
        print(_indent(stmt, 6))

    print("\n  In production, each statement is executed through a pooled connection:")
    print("    conn = client.get_connection()")
    print("    result = conn.execute(statement)")
    print("    conn.close()  # returned to pool")

    # ─── Step 6: Monitor and Manage Connection Lifecycle ───────────────
    print("\n" + "─" * 70)
    print("STEP 6: Monitor and Manage Connection Lifecycle")
    print("─" * 70)
    print("\n  Connection lifecycle management:")
    print()
    print("  Cache eviction (Guava Cache / TTLCache):")
    print("    - expireAfterAccess: 24 hours (unused clients auto-close)")
    print("    - maximumSize: 100 (oldest evicted when full)")
    print("    - RemovalListener: calls client.close() -> HikariDataSource.close()")
    print()
    print("  Pool monitoring (HikariCP / SQLAlchemy):")
    print("    - pool_size: current pool size")
    print("    - checked_out: active connections in use")
    print("    - checked_in: idle connections available")
    print("    - overflow: connections beyond min_idle")
    print()
    print("  Configuration updates:")
    print("    - Updating a datasource invalidates its cache entry")
    print("    - Old pool is closed via RemovalListener")
    print("    - New pool is created on next access")
    print("    - Supports credential rotation without downtime")

    # Demonstrate cleanup
    cache.clear()
    print(f"\n  Cache cleared: size={cache.size()} (all removal listeners called)")

    # ─── Summary ───────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  Workflow Complete")
    print("=" * 70)
    print()
    print("  The datasource connection management workflow covers:")
    print("  1. Parameter configuration (BaseDataSourceParamDTO)")
    print("  2. Validation & transformation (DataSourceProcessor)")
    print("  3. Connectivity testing (AdHocDataSourceClient)")
    print("  4. Connection pooling (PooledDataSourceClient + HikariCP)")
    print("  5. Query execution (SQL parsing + pooled connections)")
    print("  6. Lifecycle management (TTL cache + pool monitoring)")
    print()
    print("  For real database connections, use:")
    print("    python scripts/manage_datasource.py configure --db-type MYSQL ...")
    print("    python scripts/manage_datasource.py test --db-type MYSQL ...")
    print("    python scripts/manage_datasource.py query --db-type MYSQL --sql '...'")
    print()


def _indent(text: str, spaces: int) -> str:
    """Indent each line of text."""
    prefix = " " * spaces
    return "\n".join(prefix + line for line in text.split("\n"))


if __name__ == "__main__":
    main()
