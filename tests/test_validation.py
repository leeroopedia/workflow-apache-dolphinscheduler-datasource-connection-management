"""Tests for parameter validation and security checks."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.datasource.params.base import BaseDataSourceParamDTO, DbType
from src.datasource.processors.mysql import MySQLDataSourceProcessor
from src.datasource.processors.postgresql import PostgreSQLDataSourceProcessor


class TestHostValidation:
    """Tests for host format validation."""

    def setup_method(self):
        self.processor = MySQLDataSourceProcessor()

    def _make_dto(self, host: str) -> BaseDataSourceParamDTO:
        return BaseDataSourceParamDTO(
            name="test", host=host, port=3306,
            database="mydb", user_name="root", password="pass",
            db_type=DbType.MYSQL,
        )

    def test_valid_hostname(self):
        self.processor.check_datasource_param(self._make_dto("db.example.com"))

    def test_valid_ip(self):
        self.processor.check_datasource_param(self._make_dto("192.168.1.1"))

    def test_valid_multi_host(self):
        self.processor.check_datasource_param(self._make_dto("host1,host2,host3"))

    def test_empty_host_raises(self):
        with pytest.raises(ValueError, match="cannot be empty"):
            self.processor.check_datasource_param(self._make_dto(""))

    def test_invalid_host_chars(self):
        with pytest.raises(ValueError, match="Invalid host"):
            self.processor.check_datasource_param(self._make_dto("host; DROP TABLE"))


class TestDatabaseValidation:
    """Tests for database name validation."""

    def setup_method(self):
        self.processor = MySQLDataSourceProcessor()

    def _make_dto(self, database: str) -> BaseDataSourceParamDTO:
        return BaseDataSourceParamDTO(
            name="test", host="localhost", port=3306,
            database=database, user_name="root", password="pass",
            db_type=DbType.MYSQL,
        )

    def test_valid_database(self):
        self.processor.check_datasource_param(self._make_dto("my_database"))

    def test_valid_database_with_dots(self):
        self.processor.check_datasource_param(self._make_dto("schema.database"))

    def test_empty_database_raises(self):
        with pytest.raises(ValueError, match="cannot be empty"):
            self.processor.check_datasource_param(self._make_dto(""))

    def test_invalid_database_chars(self):
        with pytest.raises(ValueError, match="Invalid database"):
            self.processor.check_datasource_param(self._make_dto("db; DROP"))


class TestOtherParamsValidation:
    """Tests for additional connection parameter security checks."""

    def setup_method(self):
        self.processor = MySQLDataSourceProcessor()

    def _make_dto(self, other: dict) -> BaseDataSourceParamDTO:
        return BaseDataSourceParamDTO(
            name="test", host="localhost", port=3306,
            database="mydb", user_name="root", password="pass",
            db_type=DbType.MYSQL, other=other,
        )

    def test_valid_other_params(self):
        self.processor.check_datasource_param(
            self._make_dto({"useSSL": "false", "serverTimezone": "UTC"})
        )

    def test_blocks_allow_load_local_infile(self):
        with pytest.raises(ValueError, match="Dangerous"):
            self.processor.check_datasource_param(
                self._make_dto({"allowLoadLocalInfile": "true"})
            )

    def test_blocks_auto_deserialize(self):
        with pytest.raises(ValueError, match="Dangerous"):
            self.processor.check_datasource_param(
                self._make_dto({"autoDeserialize": "true"})
            )

    def test_blocks_allow_local_infile(self):
        with pytest.raises(ValueError, match="Dangerous"):
            self.processor.check_datasource_param(
                self._make_dto({"allowLocalInfile": "true"})
            )

    def test_blocks_allow_url_in_local_infile(self):
        with pytest.raises(ValueError, match="Dangerous"):
            self.processor.check_datasource_param(
                self._make_dto({"allowUrlInLocalInfile": "true"})
            )


class TestSQLParsing:
    """Tests for SQL comment removal and statement splitting."""

    def setup_method(self):
        self.processor = MySQLDataSourceProcessor()

    def test_single_statement(self):
        result = self.processor.split_and_remove_comment("SELECT 1")
        assert result == ["SELECT 1"]

    def test_multiple_statements(self):
        result = self.processor.split_and_remove_comment("SELECT 1; SELECT 2;")
        assert len(result) == 2

    def test_removes_single_line_comments(self):
        sql = "SELECT 1 -- this is a comment\n; SELECT 2;"
        result = self.processor.split_and_remove_comment(sql)
        assert len(result) == 2
        assert "--" not in result[0]

    def test_removes_multi_line_comments(self):
        sql = "/* comment */ SELECT 1; /* another\ncomment */ SELECT 2;"
        result = self.processor.split_and_remove_comment(sql)
        assert len(result) == 2
        assert "/*" not in result[0]
        assert "/*" not in result[1]

    def test_empty_sql(self):
        result = self.processor.split_and_remove_comment("")
        assert result == []


class TestProcessorMetadata:
    """Tests for processor metadata."""

    def test_mysql_processor(self):
        proc = MySQLDataSourceProcessor()
        assert proc.get_db_type() == DbType.MYSQL
        assert proc.get_default_port() == 3306
        assert proc.get_validation_query() == "SELECT 1"
        assert "mysql" in proc.get_driver_class()

    def test_postgresql_processor(self):
        proc = PostgreSQLDataSourceProcessor()
        assert proc.get_db_type() == DbType.POSTGRESQL
        assert proc.get_default_port() == 5432
        assert "version" in proc.get_validation_query()
        assert "psycopg2" in proc.get_driver_class()

    def test_mysql_build_address(self):
        proc = MySQLDataSourceProcessor()
        addr = proc.build_address("localhost", 3306)
        assert addr == "jdbc:mysql://localhost:3306"

    def test_postgresql_build_address(self):
        proc = PostgreSQLDataSourceProcessor()
        addr = proc.build_address("localhost", 5432)
        assert addr == "jdbc:postgresql://localhost:5432"
