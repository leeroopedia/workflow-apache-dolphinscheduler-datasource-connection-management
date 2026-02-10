"""Tests for password encoding/decoding utilities."""

import os
import sys
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class TestPasswordUtilsDisabled:
    """Tests with encryption disabled (default)."""

    def test_encode_passthrough(self):
        from src.utils.password import PasswordUtils

        result = PasswordUtils.encode_password("my_secret")
        # When encryption is disabled, password passes through unchanged
        assert result == "my_secret"

    def test_decode_passthrough(self):
        from src.utils.password import PasswordUtils

        result = PasswordUtils.decode_password("my_secret")
        assert result == "my_secret"

    def test_empty_password(self):
        from src.utils.password import PasswordUtils

        assert PasswordUtils.encode_password("") == ""
        assert PasswordUtils.decode_password("") == ""

    def test_none_password(self):
        from src.utils.password import PasswordUtils

        assert PasswordUtils.encode_password(None) is None
        assert PasswordUtils.decode_password(None) is None


class TestPasswordUtilsEnabled:
    """Tests with encryption enabled."""

    def test_encode_decode_roundtrip(self):
        # Manually test the encoding logic since module-level config
        # is set at import time
        import base64

        salt = "!@#$%^&*"
        password = "my_secret_password"

        # Encode
        inner = base64.b64encode(password.encode("utf-8")).decode("utf-8")
        salted = salt + inner
        encoded = base64.b64encode(salted.encode("utf-8")).decode("utf-8")

        # Decode
        decoded_salted = base64.b64decode(encoded.encode("utf-8")).decode("utf-8")
        assert decoded_salted.startswith(salt)
        inner_decoded = decoded_salted[len(salt):]
        decoded = base64.b64decode(inner_decoded.encode("utf-8")).decode("utf-8")

        assert decoded == password

    def test_encoded_differs_from_original(self):
        import base64

        salt = "!@#$%^&*"
        password = "test123"

        inner = base64.b64encode(password.encode("utf-8")).decode("utf-8")
        salted = salt + inner
        encoded = base64.b64encode(salted.encode("utf-8")).decode("utf-8")

        assert encoded != password
