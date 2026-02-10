"""Tests for parameter models and serialization."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.datasource.params.base import BaseConnectionParam, BaseDataSourceParamDTO, DbType


class TestBaseDataSourceParamDTO:
    """Tests for BaseDataSourceParamDTO."""

    def test_create_basic_dto(self):
        dto = BaseDataSourceParamDTO(
            name="test",
            host="localhost",
            port=3306,
            database="mydb",
            user_name="root",
            password="secret",
            db_type=DbType.MYSQL,
        )
        assert dto.name == "test"
        assert dto.host == "localhost"
        assert dto.port == 3306
        assert dto.db_type == DbType.MYSQL

    def test_to_dict(self):
        dto = BaseDataSourceParamDTO(
            name="test", host="localhost", port=3306,
            database="mydb", user_name="root", password="secret",
            db_type=DbType.MYSQL,
        )
        d = dto.to_dict()
        assert d["name"] == "test"
        assert d["dbType"] == "MYSQL"
        assert d["userName"] == "root"

    def test_from_dict(self):
        data = {
            "name": "test", "host": "localhost", "port": 3306,
            "database": "mydb", "userName": "root", "password": "secret",
            "dbType": "MYSQL",
        }
        dto = BaseDataSourceParamDTO.from_dict(data)
        assert dto.name == "test"
        assert dto.db_type == DbType.MYSQL

    def test_from_json(self):
        data = {
            "name": "test", "host": "localhost", "port": 5432,
            "database": "mydb", "userName": "pg", "password": "pass",
            "dbType": "POSTGRESQL",
        }
        dto = BaseDataSourceParamDTO.from_json(json.dumps(data))
        assert dto.db_type == DbType.POSTGRESQL
        assert dto.port == 5432

    def test_set_host_and_port_by_address(self):
        dto = BaseDataSourceParamDTO(
            name="test", host="", port=0,
            database="mydb", user_name="root", password="secret",
            db_type=DbType.MYSQL,
        )
        dto.set_host_and_port_by_address("jdbc:mysql://db.example.com:3307/mydb")
        assert dto.host == "db.example.com"
        assert dto.port == 3307

    def test_set_host_and_port_multi_host(self):
        dto = BaseDataSourceParamDTO(
            name="test", host="", port=0,
            database="mydb", user_name="root", password="secret",
            db_type=DbType.MYSQL,
        )
        dto.set_host_and_port_by_address("jdbc:mysql://host1:3306,host2:3307/mydb")
        assert "host1" in dto.host
        assert "host2" in dto.host
        assert dto.port == 3306


class TestBaseConnectionParam:
    """Tests for BaseConnectionParam."""

    def test_unique_id(self):
        param = BaseConnectionParam(
            user="root", password="enc_pass",
            address="jdbc:mysql://localhost:3306",
            database="mydb",
            jdbc_url="jdbc:mysql://localhost:3306/mydb",
            driver_class_name="com.mysql.cj.jdbc.Driver",
            validation_query="select 1",
        )
        uid = param.get_unique_id(DbType.MYSQL)
        assert uid == "MYSQL@root@enc_pass@jdbc:mysql://localhost:3306/mydb"

    def test_to_dict(self):
        param = BaseConnectionParam(
            user="root", password="enc",
            address="jdbc:mysql://localhost:3306",
            database="mydb",
            jdbc_url="jdbc:mysql://localhost:3306/mydb",
            driver_class_name="driver",
            validation_query="select 1",
        )
        d = param.to_dict()
        assert d["user"] == "root"
        assert d["jdbcUrl"] == "jdbc:mysql://localhost:3306/mydb"

    def test_from_dict(self):
        data = {
            "user": "root", "password": "enc",
            "address": "jdbc:mysql://localhost:3306",
            "database": "mydb",
            "jdbcUrl": "jdbc:mysql://localhost:3306/mydb",
            "driverClassName": "driver",
            "validationQuery": "select 1",
        }
        param = BaseConnectionParam.from_dict(data)
        assert param.user == "root"
        assert param.jdbc_url == "jdbc:mysql://localhost:3306/mydb"
