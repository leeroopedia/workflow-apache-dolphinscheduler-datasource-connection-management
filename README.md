# Apache DolphinScheduler: Datasource Connection Management

> A Python reference implementation of the datasource connection management lifecycle used in Apache DolphinScheduler, covering configuration, validation, pooling, caching, and monitoring of database connections across multiple database types.

## Overview

### What is this?

This project implements the complete lifecycle for managing database connections in a multi-datasource environment. It demonstrates how Apache DolphinScheduler handles 28+ database types through a unified plugin architecture, where each database type has its own processor for parameter validation, URL construction, and connection creation, while sharing common infrastructure for connection pooling and caching.

### Why use this?

Managing database connections across many database types involves repetitive and error-prone work: validating credentials, constructing connection URLs, blocking dangerous parameters, pooling connections efficiently, and cleaning up resources. This workflow provides a structured approach that:

- **Validates parameters against security rules** before any connection is made
- **Blocks known attack vectors** like MySQL's `autoDeserialize` and `allowLoadLocalInfile`
- **Pools connections** with configurable sizing using industry-standard pooling (HikariCP/SQLAlchemy)
- **Caches pooled clients** with TTL-based expiration to avoid pool proliferation
- **Manages the full lifecycle** from configuration through monitoring and cleanup

### When to use this?

Use this workflow when you need to:

- Support multiple database types through a single unified API
- Add connection pooling with automatic lifecycle management
- Validate datasource configurations before saving them
- Implement secure credential handling with encoding
- Understand how DolphinScheduler's datasource plugin system works internally

**Example use cases:**
- Building a data platform that connects to MySQL, PostgreSQL, ClickHouse, and other databases
- Implementing a task scheduler that needs pooled database connections for job execution
- Creating an admin tool for managing and testing database connections
- Learning the architecture patterns behind Apache DolphinScheduler's datasource system

---

## Quick Start

### Prerequisites

- Python 3.10+
- pip

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-apache-dolphinscheduler-datasource-connection-management.git
cd workflow-apache-dolphinscheduler-datasource-connection-management
pip install -r requirements.txt
```

### Run the Demo

The demo walks through all six workflow steps without requiring a real database:

```bash
python scripts/demo_workflow.py
```

### Basic Usage

```bash
# Show registered datasource processors
python scripts/manage_datasource.py info

# Configure and validate a MySQL datasource
python scripts/manage_datasource.py configure \
    --db-type MYSQL --host localhost --port 3306 \
    --database mydb --user root --password secret

# Test connectivity
python scripts/manage_datasource.py test \
    --db-type MYSQL --host localhost --port 3306 \
    --database mydb --user root --password secret

# Execute a query through a pooled connection
python scripts/manage_datasource.py query \
    --db-type MYSQL --host localhost --port 3306 \
    --database mydb --user root --password secret \
    --sql "SELECT 1"

# Load datasources from YAML config
python scripts/manage_datasource.py configure \
    --config config/datasource_config.yaml \
    --db-type MYSQL --host x --port 0 --database x --user x --password x
```

---

## Project Structure

```
workflow-apache-dolphinscheduler-datasource-connection-management/
├── README.md
├── requirements.txt
├── config/
│   └── datasource_config.yaml       # Pool, cache, and datasource configuration
├── src/
│   ├── __init__.py
│   ├── datasource/
│   │   ├── __init__.py
│   │   ├── client_provider.py        # Central client factory with TTL cache
│   │   ├── processors/
│   │   │   ├── __init__.py
│   │   │   ├── base.py              # Abstract processor (validation, security)
│   │   │   ├── mysql.py             # MySQL-specific processor
│   │   │   ├── postgresql.py        # PostgreSQL-specific processor
│   │   │   └── registry.py          # Processor discovery and registration
│   │   ├── clients/
│   │   │   ├── __init__.py
│   │   │   ├── adhoc.py             # Non-pooled client for one-time use
│   │   │   └── pooled.py            # Pooled client with SQLAlchemy/HikariCP
│   │   └── params/
│   │       ├── __init__.py
│   │       └── base.py              # DTO and ConnectionParam models
│   ├── cache/
│   │   ├── __init__.py
│   │   └── ttl_cache.py             # TTL cache (Guava Cache equivalent)
│   └── utils/
│       ├── __init__.py
│       ├── password.py              # Password encoding/decoding
│       └── datasource_utils.py      # Facade utilities
├── scripts/
│   ├── manage_datasource.py         # CLI entry point for all operations
│   └── demo_workflow.py             # Interactive workflow demonstration
├── tests/
│   ├── __init__.py
│   ├── test_params.py               # Parameter model tests
│   ├── test_validation.py           # Security validation tests
│   ├── test_cache.py                # TTL cache tests
│   └── test_password.py             # Password encoding tests
└── .gitignore
```

**Why this structure?**

This is a **database infrastructure / connection management** system. The structure separates concerns into:

- **`processors/`** — Database-type-specific logic (one processor per DB type), matching DolphinScheduler's SPI plugin pattern
- **`clients/`** — Two connection strategies (ad-hoc vs. pooled), mirroring `BaseAdHocDataSourceClient` and `BasePooledDataSourceClient`
- **`params/`** — Data models for the configuration and connection lifecycle
- **`cache/`** — TTL-based caching that mirrors Guava Cache behavior
- **`utils/`** — Cross-cutting utilities (password encoding, facade methods)

---

## Configuration

### YAML Configuration

Edit `config/datasource_config.yaml` to customize pool, cache, and datasource settings:

```yaml
pool:
  min_idle: 5
  max_active: 50
  timeout_seconds: 30
  recycle_seconds: 3600

cache:
  max_size: 100
  ttl_seconds: 86400  # 24 hours

encryption:
  enabled: false
  salt: "!@#$%^&*"
```

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATASOURCE_ENCRYPTION_ENABLE` | Enable password obfuscation | `false` |
| `DATASOURCE_ENCRYPTION_SALT` | Salt for password encoding | `!@#$%^&*` |

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `pool.min_idle` | Minimum idle connections per pool | `5` |
| `pool.max_active` | Maximum connections per pool | `50` |
| `pool.recycle_seconds` | Connection recycle interval | `3600` |
| `cache.max_size` | Maximum cached pooled clients | `100` |
| `cache.ttl_seconds` | Cache entry time-to-live | `86400` (24h) |

---

## Detailed Usage

### Step-by-Step Guide

The workflow follows six sequential steps:

#### Step 1: Configure Datasource Parameters

Create a `BaseDataSourceParamDTO` with connection details. Each database type has specific defaults (ports, drivers, validation queries).

```python
from src.datasource.params.base import BaseDataSourceParamDTO, DbType

param_dto = BaseDataSourceParamDTO(
    name="My MySQL Database",
    host="db.example.com",
    port=3306,
    database="mydb",
    user_name="admin",
    password="secret",
    db_type=DbType.MYSQL,
    other={"useSSL": "false", "serverTimezone": "UTC"},
)
```

#### Step 2: Validate and Transform Parameters

The processor validates host format, database name, and blocks dangerous connection properties. Valid parameters are transformed into a `BaseConnectionParam` with encoded credentials.

```python
from src.utils.datasource_utils import DataSourceUtils

DataSourceUtils.check_datasource_param(param_dto)  # Raises ValueError on failure
connection_param = DataSourceUtils.build_connection_params(param_dto)
```

#### Step 3: Test Connection

Before saving, test connectivity with an ad-hoc (non-pooled) connection:

```python
success = DataSourceUtils.check_connectivity(DbType.MYSQL, connection_param)
```

#### Step 4: Establish Connection Pool

For production use, get a pooled client through the provider (automatically cached):

```python
from src.datasource.client_provider import DataSourceClientProvider

provider = DataSourceClientProvider()
client = provider.get_pooled_client(DbType.MYSQL, connection_param)
```

#### Step 5: Execute Queries

Obtain connections from the pool and execute SQL:

```python
conn = client.get_connection()
try:
    result = conn.execute("SELECT * FROM users")
finally:
    conn.close()  # Returns to pool
```

#### Step 6: Monitor and Manage Lifecycle

Monitor pool statistics and manage cleanup:

```python
status = client.get_pool_status()
# {'pool_size': 5, 'checked_out': 1, 'overflow': 0, 'checked_in': 4}

provider.close()  # Cleanup on shutdown
```

### Security Features

The system blocks known dangerous MySQL connection parameters:

| Blocked Parameter | Attack Vector |
|-------------------|--------------|
| `autoDeserialize` | Java gadget chain deserialization attacks |
| `allowLoadLocalInfile` | Local file read via LOAD DATA |
| `allowLocalInfile` | Local file access |
| `allowUrlInLocalInfile` | Remote file access via URL |

Host and database names are validated against regex patterns to prevent injection.

---

## Development

### Running Tests

```bash
pytest tests/ -v
```

### Running Tests with Coverage

```bash
pytest tests/ -v --cov=src --cov-report=term-missing
```

### Adding a New Database Type

1. Create a new processor in `src/datasource/processors/`:

```python
from src.datasource.processors.base import DataSourceProcessor
from src.datasource.params.base import DbType

class ClickHouseDataSourceProcessor(DataSourceProcessor):
    def get_db_type(self) -> DbType:
        return DbType.CLICKHOUSE

    def get_driver_class(self) -> str:
        return "clickhouse_driver"

    def get_validation_query(self) -> str:
        return "SELECT 1"

    def get_default_port(self) -> int:
        return 8123

    # ... implement remaining abstract methods
```

2. Register it in `src/datasource/processors/registry.py`:

```python
from src.datasource.processors.clickhouse import ClickHouseDataSourceProcessor
processors.append(ClickHouseDataSourceProcessor())
```

---

## Architecture Mapping

| DolphinScheduler (Java) | This Project (Python) | Purpose |
|--------------------------|----------------------|---------|
| `DataSourceProcessor` | `DataSourceProcessor` (base.py) | Abstract processor interface |
| `AbstractDataSourceProcessor` | `DataSourceProcessor` (base.py) | Validation and common logic |
| `MySQLDataSourceProcessor` | `MySQLDataSourceProcessor` | MySQL-specific handling |
| `BaseDataSourceParamDTO` | `BaseDataSourceParamDTO` | User input parameters |
| `BaseConnectionParam` | `BaseConnectionParam` | Internal connection config |
| `BaseAdHocDataSourceClient` | `AdHocDataSourceClient` | Non-pooled connections |
| `BasePooledDataSourceClient` | `PooledDataSourceClient` | Pooled connections (HikariCP) |
| `DataSourceClientProvider` | `DataSourceClientProvider` | Client factory with cache |
| `DataSourceProcessorManager` | `DataSourceProcessorManager` | Processor registry (SPI) |
| `DataSourcePluginManager` | (merged into registry) | Plugin discovery |
| Guava `Cache` | `TTLCache` | TTL-based client caching |
| `PasswordUtils` | `PasswordUtils` | Credential encoding |
| `DataSourceUtils` | `DataSourceUtils` | Facade utilities |

---

## References

- [Apache DolphinScheduler Repository](https://github.com/apache/dolphinscheduler)
- [DolphinScheduler Documentation](https://dolphinscheduler.apache.org/en-us/docs)
- [HikariCP Connection Pool](https://github.com/brettwooldridge/HikariCP)
- [SQLAlchemy Connection Pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html)
- [Guava Cache](https://github.com/google/guava/wiki/CachesExplained)

---

## License

This project is for educational and reference purposes, demonstrating architectural patterns from Apache DolphinScheduler (Apache License 2.0).
